"""MD 分析报告生成 (FR-10, M3).

结构: 公司概况/数据覆盖 → 关键指标 → 估值统计 → 主营构成 → 图表引用.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
from sqlalchemy import select

from bizlens.core.statistics import describe
from bizlens.metrics import compute_series
from bizlens.series.access import get_series
from bizlens.storage.models import BusinessSegment
from bizlens.storage.repository import Repository

_METRIC_ROWS = [
    ("营业收入(TTM,元)", "financial", "income.OPERATE_INCOME"),
    ("净利润(TTM,元)", "financial", "income.NETPROFIT"),
    ("经营现金流净额(TTM,元)", "financial", "cashflow.NETCASH_OPERATE"),
    ("自由现金流(TTM,元)", "metric", "fcf"),
    ("营收增速(同比%)", "metric", "revenue_growth"),
    ("净利润增速(同比%)", "metric", "profit_growth"),
    ("毛利率(%)", "metric", "gross_margin"),
    ("净利率(%)", "metric", "net_margin"),
    ("ROE(%)", "metric", "roe"),
    ("资产负债率(%)", "metric", "debt_ratio"),
    ("现金含量", "metric", "cash_quality"),
]


def _fmt(v: float | None) -> str:
    if v is None or pd.isna(v):
        return "-"
    if abs(v) >= 1e8:
        return f"{v / 1e8:.2f}亿"
    if abs(v) >= 1e4:
        return f"{v / 1e4:.2f}万"
    return f"{v:.2f}"


def build_markdown_report(
    repo: Repository,
    code: str,
    start: str | pd.Timestamp | None = None,
    end: str | pd.Timestamp | None = None,
    preset_names: list[str] | None = None,
    chart_links: dict[str, str] | None = None,
) -> str:
    stock = repo.stock_get(code)
    name = stock.name if stock and stock.name else code
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines: list[str] = [
        f"# {name} ({code}) 分析报告",
        "",
        f"> 生成时间: {now} · 工具: BizLens · 数据来源: akshare/手动导入",
        "",
    ]

    # 数据覆盖
    summary = repo.summary()
    cov = next((c for c in summary["companies"] if c["code"] == code), None)
    if cov:
        fin, q = cov["financial_coverage"], cov["quotes_coverage"]
        lines += [
            "## 1. 数据覆盖",
            "",
            f"- 财报: {fin[0] or '-'} ~ {fin[1] or '-'}",
            f"- 行情估值: {q[0] or '-'} ~ {q[1] or '-'}",
            "",
        ]

    # 关键指标 (最新一期)
    lines += ["## 2. 关键财务指标 (最新报告期)", "", "| 指标 | 最新值 | 报告期 |", "|------|--------|--------|"]
    for label, category, sname in _METRIC_ROWS:
        try:
            s = get_series(repo, code, category, sname, start, end, "Q").dropna()
            if s.empty:
                lines.append(f"| {label} | - | - |")
            else:
                lines.append(f"| {label} | {_fmt(s.iloc[-1])} | {s.index[-1].date()} |")
        except ValueError:
            lines.append(f"| {label} | - | - |")
    lines.append("")

    # 估值统计
    lines += [
        "## 3. 估值统计 (区间内)",
        "",
        "| 序列 | 最大(日期) | 最小(日期) | 均值 | 当前 | 历史分位 |",
        "|------|-----------|-----------|------|------|----------|",
    ]
    for field, label in [("close", "收盘价"), ("pe_ttm", "PE(TTM)"), ("pe", "PE(静)"), ("pb", "PB")]:
        s = get_series(repo, code, "quotes", field, start, end, "D")
        if s.dropna().empty:
            lines.append(f"| {label} | - | - | - | - | - |")
            continue
        st = describe(s)
        lines.append(
            f"| {label} | {st.max:.2f} ({st.max_date.date()}) | {st.min:.2f} ({st.min_date.date()}) "
            f"| {st.mean:.2f} | {st.current:.2f} | {st.percentile:.1f}% |"
        )
    lines.append("")

    # 主营构成 (最新期)
    with repo._session_factory() as s:
        seg_rows = s.execute(
            select(
                BusinessSegment.period, BusinessSegment.classify_type,
                BusinessSegment.segment_name, BusinessSegment.revenue,
                BusinessSegment.revenue_ratio,
            ).where(BusinessSegment.code == code)
        ).all()
    if seg_rows:
        df = pd.DataFrame(seg_rows, columns=["period", "classify", "segment", "revenue", "ratio"])
        latest = df.period.max()
        df = df[df.period == latest]
        lines += [f"## 4. 主营构成 ({latest})", ""]
        for classify, group in df.groupby("classify"):
            lines += [f"**{classify}**", "", "| 构成 | 收入 | 占比 |", "|------|------|------|"]
            for r in group.sort_values("ratio", ascending=False).itertuples():
                ratio = f"{r.ratio * 100:.1f}%" if r.ratio is not None and not pd.isna(r.ratio) else "-"
                lines.append(f"| {r.segment} | {_fmt(r.revenue)} | {ratio} |")
            lines.append("")

    # 图表引用
    if preset_names:
        lines += ["## 5. 关联图表", ""]
        for pname in preset_names:
            link = (chart_links or {}).get(pname)
            lines.append(f"- [{pname}]({link})" if link else f"- {pname}")
        lines.append("")

    lines += ["---", "", "*本报告由 BizLens 自动生成, 数据仅供个人研究参考.*", ""]
    return "\n".join(lines)