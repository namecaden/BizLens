"""get_series: 预定义图表/自由叠图/模板引擎/统计卡片共用的取数接口 (FR-14).

频率语义:
- D:    日频 (行情原生)
- W-FRI: 周频, 取该周最后一个交易日 (周五逢节假日自动顺延处理)
- M/ME: 月频, 取该月最后交易日
- Q/QE: 季频 (财报原生)
- 季频 → 日/周/月: 按报告期阶梯展开 (ffill), 便于与日频行情叠图
- 重采样后去除 NaN (整周休市无数据点属正常)
"""

from __future__ import annotations

import pandas as pd
from sqlalchemy import select

from bizlens.storage.models import BusinessSegment, FinancialItem, MarketQuote
from bizlens.storage.repository import Repository

QUOTE_FIELDS = (
    "close", "pe", "pe_ttm", "pb", "dv_ratio", "total_mv",
    "open", "high", "low", "volume", "amount", "turnover_rate",
)

_FREQ_ALIASES = {"D": "D", "W": "W-FRI", "W-FRI": "W-FRI", "M": "ME", "ME": "ME", "Q": "QE", "QE": "QE"}
_RESAMPLE_RULE = {"W-FRI": "W-FRI", "ME": "ME", "QE": "QE"}


def resolve_range(
    range_str: str = "all",
    start: str | pd.Timestamp | None = None,
    end: str | pd.Timestamp | None = None,
) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    """显式 start/end 优先; 否则解析 '1y'/'5y'/'8y'/'3y'/'all' 等滚动窗口."""
    if start is not None or end is not None:
        return (
            pd.Timestamp(start) if start is not None else None,
            pd.Timestamp(end) if end is not None else None,
        )
    if range_str in ("all", "", None):
        return (None, None)
    if range_str.endswith("y") and range_str[:-1].isdigit():
        end_ts = pd.Timestamp.today().normalize()
        return (end_ts - pd.DateOffset(years=int(range_str[:-1])), end_ts)
    raise ValueError(f"无法识别的范围: {range_str}")


def financial_series(repo: Repository, code: str, statement: str, item: str) -> pd.Series:
    """财报单科目季频序列 (metrics/图表共用)."""
    with repo._session_factory() as s:
        rows = s.execute(
            select(FinancialItem.period, FinancialItem.value)
            .where(
                FinancialItem.code == code,
                FinancialItem.statement_type == statement,
                FinancialItem.item_name == item,
            )
            .order_by(FinancialItem.period)
        ).all()
    if not rows:
        return pd.Series(dtype=float, name=f"{statement}.{item}")
    idx = pd.to_datetime([r[0] for r in rows])
    return pd.Series([r[1] for r in rows], index=idx, name=f"{statement}.{item}", dtype=float)


def _quotes_series(repo: Repository, code: str, field: str) -> pd.Series:
    if field not in QUOTE_FIELDS:
        raise ValueError(f"未知行情字段: {field}, 可选: {QUOTE_FIELDS}")
    with repo._session_factory() as s:
        rows = s.execute(
            select(MarketQuote.trade_date, getattr(MarketQuote, field))
            .where(MarketQuote.code == code)
            .order_by(MarketQuote.trade_date)
        ).all()
    idx = pd.to_datetime([r[0] for r in rows])
    return pd.Series([r[1] for r in rows], index=idx, name=field, dtype=float)


def _financial_series_by_name(repo: Repository, code: str, name: str) -> pd.Series:
    """name 支持 'income.OPERATE_INCOME' 或裸科目名 (跨表唯一时)."""
    if "." in name:
        statement, item = name.split(".", 1)
        return financial_series(repo, code, statement, item)
    with repo._session_factory() as s:
        statements = list(
            s.scalars(
                select(FinancialItem.statement_type)
                .where(FinancialItem.code == code, FinancialItem.item_name == name)
                .distinct()
            )
        )
    if not statements:
        raise ValueError(f"科目不存在: {name}")
    if len(statements) > 1:
        raise ValueError(f"科目 '{name}' 存在于多张报表 {statements}, 请用 '报表.科目' 格式")
    return financial_series(repo, code, statements[0], name)


def _segment_series(repo: Repository, code: str, name: str) -> pd.Series:
    """name 格式 '分类类型:构成名', 如 '按产品分类:水电'; 返回营收季频序列."""
    if ":" not in name:
        raise ValueError(f"主营构成序列需 '分类类型:构成名' 格式: {name}")
    classify, segment = name.split(":", 1)
    with repo._session_factory() as s:
        rows = s.execute(
            select(BusinessSegment.period, BusinessSegment.revenue)
            .where(
                BusinessSegment.code == code,
                BusinessSegment.classify_type == classify,
                BusinessSegment.segment_name == segment,
            )
            .order_by(BusinessSegment.period)
        ).all()
    idx = pd.to_datetime([r[0] for r in rows])
    return pd.Series([r[1] for r in rows], index=idx, name=name, dtype=float)


def _resample(s: pd.Series, native: str, freq: str) -> pd.Series:
    target = _FREQ_ALIASES.get(freq)
    if target is None:
        raise ValueError(f"未知频率: {freq}, 可选: {list(_FREQ_ALIASES)}")
    if s.empty:
        return s
    s = s.sort_index()
    if native == "D":
        if target == "D":
            return s.dropna()
        return s.resample(_RESAMPLE_RULE[target]).last().dropna()
    # native == "Q": 季频
    if target == "QE":
        return s.dropna()
    daily = s.resample("D").ffill()  # 阶梯展开
    if target == "D":
        return daily.dropna()
    return daily.resample(_RESAMPLE_RULE[target]).last().dropna()


def apply_exclude(s: pd.Series, excludes: list[dict] | None) -> pd.Series:
    """按时间段屏蔽数据 (FR-17): excludes = [{"start": "2015-01-01", "end": "2015-12-31"}, ...].

    start/end 可缺省 (开区间); 屏蔽在重采样与窗口过滤之后执行,
    曲线/归一化基准/统计/参考线均基于屏蔽后数据.
    """
    if not excludes or s.empty:
        return s
    keep = pd.Series(True, index=s.index)
    for r in excludes:
        lo = pd.Timestamp(r["start"]) if r.get("start") else pd.Timestamp.min
        hi = pd.Timestamp(r["end"]) if r.get("end") else pd.Timestamp.max
        keep &= ~((s.index >= lo) & (s.index <= hi))
    return s[keep]


def _financial_statement(repo: Repository, code: str, name: str) -> str:
    """科目所属报表 (默认口径判定用): 'income.X' 直接取前缀, 裸名查库."""
    if "." in name:
        return name.split(".", 1)[0]
    with repo._session_factory() as s:
        statements = list(
            s.scalars(
                select(FinancialItem.statement_type)
                .where(FinancialItem.code == code, FinancialItem.item_name == name)
                .distinct()
            )
        )
    return statements[0] if len(statements) == 1 else ""


def default_transforms_for(repo: Repository, code: str, category: str, name: str) -> list[str]:
    """序列默认口径 (UI 面板回显与 get_series 共用): 流量类 → TTM, 其余原值."""
    from bizlens.series.transforms import default_transforms

    if category == "financial":
        return default_transforms(statement=_financial_statement(repo, code, name))
    if category == "metric":
        return default_transforms(metric=name)
    if category == "group":
        mapping = repo.mapping_get(name.split(":", 1)[0])
        return default_transforms(statement=mapping["statement_type"] if mapping else None)
    return []


def get_series(
    repo: Repository,
    code: str,
    category: str,
    name: str,
    start: str | pd.Timestamp | None = None,
    end: str | pd.Timestamp | None = None,
    freq: str = "D",
    transforms: list[str] | None = None,
) -> pd.Series:
    """统一取数: category = quotes / financial / metric / segment / group.

    transforms (UI-5/6, FEAT-1):
    - None: 自动默认口径 — 利润表/现金流量表流量科目与 fcf 默认 TTM, 存量保持原值;
    - []:   强制原始口径 (累计);
    - 显式列表: 按序应用变换链 (见 series/transforms.py).
    口径类变换 (ttm/single_q/yoy/qoq) 在季频原生序列上、重采样展开之前应用.
    """
    from bizlens.series.transforms import QUARTERLY_ONLY, apply_transforms, parse_token

    if category == "quotes":
        s, native = _quotes_series(repo, code, name), "D"
    elif category == "financial":
        s, native = _financial_series_by_name(repo, code, name), "Q"
    elif category == "metric":
        from bizlens.metrics import compute_series  # 延迟导入避免循环

        s, native = compute_series(repo, code, name), "Q"
    elif category == "segment":
        s, native = _segment_series(repo, code, name), "Q"
    elif category == "group":
        from bizlens.series.grouping import group_series

        s, native = group_series(repo, code, name), "Q"
    else:
        raise ValueError(f"未知数据类别: {category}")

    if transforms is None:
        transforms = default_transforms_for(repo, code, category, name)
    tokens = list(transforms)
    for t in tokens:
        parse_token(t)  # 提前校验, 未知变换明确报错
    pre = [t for t in tokens if parse_token(t)[0] in QUARTERLY_ONLY]
    post = [t for t in tokens if parse_token(t)[0] not in QUARTERLY_ONLY]
    if pre:
        if native != "Q":
            raise ValueError("TTM/单季/同比/环比口径仅支持季频财务类序列 (financial/metric/segment/group)")
        s = apply_transforms(s, pre)

    s = _resample(s, native, freq)
    if post:
        s = apply_transforms(s, post)
    if s.empty:
        return s
    target = _FREQ_ALIASES.get(freq)
    if native == "Q" and target == "QE" and not s.empty:
        # 季频点过滤: 报告期代表整个季度, 与窗口相交即保留
        # (窗口止于季中时, 该季营收柱不应消失)
        period_starts = s.index - pd.DateOffset(months=3) + pd.Timedelta(days=1)
        mask = pd.Series(True, index=s.index)
        if start is not None:
            mask &= s.index >= pd.Timestamp(start)
        if end is not None:
            mask &= period_starts <= pd.Timestamp(end)
        return s[mask]
    if start is not None:
        s = s[s.index >= pd.Timestamp(start)]
    if end is not None:
        s = s[s.index <= pd.Timestamp(end)]
    return s


def list_series(repo: Repository, code: str) -> dict[str, list[str]]:
    """序列目录 (UI 选择器用): 类别 → 可选序列名."""
    from bizlens.metrics import list_metrics

    with repo._session_factory() as s:
        fin = [
            f"{r[0]}.{r[1]}"
            for r in s.execute(
                select(FinancialItem.statement_type, FinancialItem.item_name)
                .where(FinancialItem.code == code)
                .distinct()
                .order_by(FinancialItem.statement_type, FinancialItem.item_name)
            ).all()
        ]
        seg = [
            f"{r[0]}:{r[1]}"
            for r in s.execute(
                select(BusinessSegment.classify_type, BusinessSegment.segment_name)
                .where(BusinessSegment.code == code)
                .distinct()
            ).all()
        ]
    groups = [
        f"{m['name']}:{g['name']}"
        for m in repo.mapping_list()
        for g in m["config"]["groups"]
    ]
    return {
        "quotes": list(QUOTE_FIELDS),
        "financial": fin,
        "metric": [m.name for m in list_metrics()],
        "segment": seg,
        "group": groups,
    }