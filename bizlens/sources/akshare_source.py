"""akshare 数据源适配器 (FR-01, 唯一数据源).

接口变动时只需修改本文件 (NFR-05).
已验证 akshare 1.18.88:
- 财报: stock_{balance_sheet,profit_sheet,cash_flow_sheet}_by_report_em (东财, 宽表)
- 估值: stock_value_em (东财, 含收盘价/PE静/PE TTM/PB/总市值)
- 量价: stock_zh_a_hist / stock_zh_a_hist_em (东财日线, 新旧名兼容 ENV-3, M4 补齐)
- 分红: stock_fhps_detail_em (东财分红明细, 自算 TTM 股息率, M4 补齐)
- 主营构成: stock_zygc_em (东财)
- 个股信息: stock_individual_info_em (东财, 偶发连接重置, 依赖重试)

量价/分红为补充数据: 抓取失败不阻塞估值主数据, 失败原因记入 pop_notes() → 同步日志.
"""

from __future__ import annotations

import math
import time
from typing import Any, Callable

import akshare as ak
import pandas as pd

from bizlens.sources.base import StockInfo

Row = dict[str, Any]

_STATEMENTS: tuple[tuple[str, str], ...] = (
    ("balance", "stock_balance_sheet_by_report_em"),
    ("income", "stock_profit_sheet_by_report_em"),
    ("cashflow", "stock_cash_flow_sheet_by_report_em"),
)


def market_prefix(code: str) -> str:
    """A 股市场前缀: 6→SH, 0/3→SZ, 4/8→BJ."""
    if code.startswith("6"):
        return "SH"
    if code.startswith(("0", "3")):
        return "SZ"
    if code.startswith(("4", "8")):
        return "BJ"
    raise ValueError(f"无法识别的 A 股代码: {code}")


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _parse_ratio(value: Any) -> float | None:
    """比例字段: 兼容 0.77 小数与 '77.0%' 字符串, 统一为 0~1 小数."""
    if isinstance(value, str) and value.strip().endswith("%"):
        f = _to_float(value.strip().rstrip("%"))
        return None if f is None else f / 100.0
    return _to_float(value)


def melt_financial(df: pd.DataFrame, statement_type: str) -> list[Row]:
    """财报宽表 → 窄表行. 仅取数值列, 跳过 NaN, 科目名保留东财字段名."""
    if "REPORT_DATE" not in df.columns:
        raise ValueError(f"财报数据缺少 REPORT_DATE 列: {list(df.columns)[:10]}")
    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    rows: list[Row] = []
    for record in df.to_dict("records"):
        period = str(record["REPORT_DATE"])[:10]
        for col in numeric_cols:
            value = _to_float(record[col])
            if value is None:
                continue
            rows.append(
                {
                    "period": period,
                    "statement_type": statement_type,
                    "item_name": col,
                    "value": value,
                }
            )
    return rows


def dividend_events(df: pd.DataFrame) -> list[tuple[pd.Timestamp, float]]:
    """分红明细 → [(除权除息日, 每股现金分红元含税)], 仅取已实施分配.

    东财 '现金分红-现金分红比例' 为每 10 股派息额, 除 10 得每股.
    未实施 (预案/董事会通过) 的分红不计入股息率.
    """
    events: list[tuple[pd.Timestamp, float]] = []
    for record in df.to_dict("records"):
        ex = record.get("除权除息日")
        ratio = _to_float(record.get("现金分红-现金分红比例"))
        progress = str(record.get("方案进度") or "")
        if ex is None or pd.isna(ex) or ratio is None or ratio <= 0:
            continue
        if "实施" not in progress:
            continue
        events.append((pd.Timestamp(str(ex)[:10]), ratio / 10.0))
    return sorted(events)


def dv_ttm_series(closes: pd.Series, events: list[tuple[pd.Timestamp, float]]) -> pd.Series:
    """股息率 TTM (%) = 近 365 天除息的每股分红之和 / 当日收盘价 × 100.

    滚动窗口 (date-365, date], 与主流行情软件 dv_ttm 口径一致;
    一年多次分红 (中期+年度) 自动累加; 无分红公司为 0.
    """
    if closes.empty:
        return pd.Series(dtype=float)
    closes = closes.sort_index()
    start = closes.index.min() - pd.Timedelta(days=365)
    daily = pd.Series(0.0, index=pd.date_range(start, closes.index.max(), freq="D"))
    for ex, per_share in events:
        if daily.index.min() <= ex <= daily.index.max():
            daily.loc[ex] += per_share
    ttm = daily.rolling("365D").sum()
    return (ttm.reindex(closes.index) / closes * 100.0).astype(float)


def _hist_func() -> Callable:
    """东财日线接口新旧名兼容 (ENV-3): akshare 1.20+ 改名 stock_zh_a_hist_em."""
    func = getattr(ak, "stock_zh_a_hist", None) or getattr(ak, "stock_zh_a_hist_em", None)
    if func is None:
        raise AttributeError("akshare 缺少 stock_zh_a_hist / stock_zh_a_hist_em 接口, 请检查 akshare 版本")
    return func


class AkshareSource:
    name = "akshare"

    def __init__(self, interval: float = 0.5, retries: int = 2):
        self.interval = interval
        self.retries = retries
        self._name_hints: dict[str, str] = {}
        self._notes: list[str] = []

    def pop_notes(self) -> list[str]:
        """取出并清空补充数据抓取警告 (管线写入同步日志)."""
        notes, self._notes = self._notes, []
        return notes

    def stock_name_hint(self, code: str) -> str | None:
        """财报中附带的公司简称 (个股信息接口不可用时的名称兜底)."""
        return self._name_hints.get(code)

    def _call(self, func: Callable, retries: int | None = None, **kwargs: Any) -> pd.DataFrame:
        """限速 + 重试 (补充数据接口可加重试次数)."""
        attempts = (self.retries if retries is None else retries) + 1
        last_exc: Exception | None = None
        for attempt in range(attempts):
            time.sleep(self.interval)
            try:
                return func(**kwargs)
            except Exception as exc:  # noqa: BLE001 - 网络异常类型繁杂, 统一重试
                last_exc = exc
                time.sleep(self.interval * (attempt + 1))
        assert last_exc is not None
        raise last_exc

    # ------------------------------------------------------------------
    def stock_info(self, code: str) -> StockInfo:
        df = self._call(ak.stock_individual_info_em, symbol=code)
        info = dict(zip(df["item"], df["value"]))
        return StockInfo(
            code=code,
            name=str(info.get("股票简称", "")),
            industry=str(info.get("行业", "")),
        )

    def financial(self, code: str) -> list[Row]:
        symbol = market_prefix(code) + code
        rows: list[Row] = []
        for statement_type, func_name in _STATEMENTS:
            df = self._call(getattr(ak, func_name), symbol=symbol)
            if "SECURITY_NAME_ABBR" in df.columns and len(df) > 0:
                self._name_hints[code] = str(df["SECURITY_NAME_ABBR"].iloc[0])
            rows.extend(melt_financial(df, statement_type))
        return rows

    def quotes(self, code: str) -> list[Row]:
        """估值主数据 (stock_value_em) + 量价/股息率补充 (失败不阻塞)."""
        df = self._call(ak.stock_value_em, symbol=code)
        rows: list[Row] = []
        for record in df.to_dict("records"):
            rows.append(
                {
                    "trade_date": str(record["数据日期"])[:10],
                    "close": _to_float(record.get("当日收盘价")),
                    "pe": _to_float(record.get("PE(静)")),
                    "pe_ttm": _to_float(record.get("PE(TTM)")),
                    "pb": _to_float(record.get("市净率")),
                    "dv_ratio": None,
                    "total_mv": _to_float(record.get("总市值")),
                    "open": None, "high": None, "low": None,
                    "volume": None, "amount": None, "turnover_rate": None,
                }
            )
        if not rows:
            return rows
        self._supplement_volume(code, rows)
        self._supplement_dividend(code, rows)
        return rows

    def _supplement_volume(self, code: str, rows: list[Row]) -> None:
        """东财日线补 OHLC/成交量(手)/成交额(元)/换手率(%), 与主数据同窗口."""
        try:
            start = min(r["trade_date"] for r in rows).replace("-", "")
            end = pd.Timestamp.today().strftime("%Y%m%d")
            hist = self._call(
                _hist_func(), retries=self.retries + 2, symbol=code, period="daily",
                start_date=start, end_date=end, adjust="",
            )
            by_date = {
                str(rec["日期"])[:10]: {
                    "open": _to_float(rec.get("开盘")),
                    "high": _to_float(rec.get("最高")),
                    "low": _to_float(rec.get("最低")),
                    "volume": _to_float(rec.get("成交量")),
                    "amount": _to_float(rec.get("成交额")),
                    "turnover_rate": _to_float(rec.get("换手率")),
                }
                for rec in hist.to_dict("records")
            }
            for r in rows:
                extra = by_date.get(r["trade_date"])
                if extra:
                    r.update(extra)
        except Exception as exc:  # noqa: BLE001 - 补充数据失败不阻塞主数据
            self._notes.append(f"量价补充失败: {str(exc)[:80]}")

    def _supplement_dividend(self, code: str, rows: list[Row]) -> None:
        """分红明细自算 TTM 股息率 (%), 填充 dv_ratio."""
        try:
            fhps = self._call(ak.stock_fhps_detail_em, retries=self.retries + 1, symbol=code)
            events = dividend_events(fhps)
            closes = pd.Series(
                {pd.Timestamp(r["trade_date"]): r["close"] for r in rows}, dtype=float
            )
            dv = dv_ttm_series(closes, events)
            for r in rows:
                r["dv_ratio"] = _to_float(dv.get(pd.Timestamp(r["trade_date"])))
        except Exception as exc:  # noqa: BLE001
            self._notes.append(f"股息率补充失败: {str(exc)[:80]}")

    def segments(self, code: str) -> list[Row]:
        symbol = market_prefix(code) + code
        df = self._call(ak.stock_zygc_em, symbol=symbol)
        rows: list[Row] = []
        for record in df.to_dict("records"):
            rows.append(
                {
                    "period": str(record["报告日期"])[:10],
                    "classify_type": str(record["分类类型"]),
                    "segment_name": str(record["主营构成"]),
                    "revenue": _to_float(record.get("主营收入")),
                    "revenue_ratio": _parse_ratio(record.get("收入比例")),
                }
            )
        return rows

    def filings(self, code: str, start: str | None = None, end: str | None = None) -> list[Row]:
        """巨潮资讯财报公告清单 (年报/半年报/一季报/三季报).

        best-effort: 单类失败记 note 继续; 全部失败记 note 返回空 (不阻塞其他数据).
        过滤摘要/英文版/已取消, 只留完整原件; PDF 直链由详情链接推导.
        """
        from bizlens.filings import REPORT_TYPES, is_full_report, parse_filing_period, pdf_url_from_detail

        today = pd.Timestamp.today().normalize()
        end = end or today.strftime("%Y%m%d")
        start = start or (today - pd.DateOffset(years=8)).strftime("%Y%m%d")
        rows: list[Row] = []
        ok_categories = 0
        for report_type, category in REPORT_TYPES.items():
            try:
                df = self._call(
                    ak.stock_zh_a_disclosure_report_cninfo,
                    symbol=code, market="沪深京", category=category,
                    start_date=start, end_date=end,
                )
            except Exception as exc:  # noqa: BLE001
                self._notes.append(f"财报清单{category}抓取失败: {str(exc)[:80]}")
                continue
            ok_categories += 1
            for record in df.to_dict("records"):
                title = str(record["公告标题"])
                if not is_full_report(title):
                    continue
                period = parse_filing_period(title, report_type)
                if period is None:
                    continue
                detail_url = str(record["公告链接"])
                try:
                    aid, pdf_url = pdf_url_from_detail(detail_url)
                except (KeyError, IndexError):
                    continue
                rows.append(
                    {
                        "announcement_id": aid,
                        "report_type": report_type,
                        "period": period,
                        "title": title,
                        "announce_date": str(record["公告时间"])[:10],
                        "detail_url": detail_url,
                        "pdf_url": pdf_url,
                    }
                )
        if ok_categories == 0:
            self._notes.append("财报清单抓取失败(全部分类), 不阻塞其他数据")
        return rows