"""特殊图表模块 (无法用纯序列配置表达的内置预设)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from sqlalchemy import select

from bizlens.series.access import get_series
from bizlens.storage.models import BusinessSegment
from bizlens.storage.repository import Repository


def pe_valuation(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """PE 估值分析: 收盘价(左) + PE静/PE TTM(右) + PE TTM 历史分位带."""
    from plotly.subplots import make_subplots

    close = get_series(repo, code, "quotes", "close", start, end, "D")
    pe_ttm = get_series(repo, code, "quotes", "pe_ttm", start, end, "D")
    pe = get_series(repo, code, "quotes", "pe", start, end, "D")

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(x=close.index, y=close.values, name="收盘价", mode="lines"), secondary_y=False)
    fig.add_trace(go.Scatter(x=pe_ttm.index, y=pe_ttm.values, name="PE(TTM)", mode="lines"), secondary_y=True)
    fig.add_trace(
        go.Scatter(x=pe.index, y=pe.values, name="PE(静)", mode="lines", line=dict(dash="dot")),
        secondary_y=True,
    )
    valid = pe_ttm.dropna()
    if not valid.empty:
        for q, color in [(0.25, "green"), (0.5, "orange"), (0.75, "red")]:
            level = float(valid.quantile(q))
            fig.add_hline(
                y=level, line_dash="dash", line_color=color, opacity=0.5,
                annotation_text=f"{int(q * 100)}分位 {level:.1f}",
                annotation_position="right",
                row=1, col=1,
            )
    fig.update_layout(
        title=config.get("title") or f"{code} PE估值分析",
        template="plotly_white", hovermode="x unified", height=420,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    fig.update_yaxes(title_text="收盘价", secondary_y=False)
    fig.update_yaxes(title_text="PE", secondary_y=True)
    return fig


def segments_composition(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """主营构成: 分产品/行业营收占比堆叠柱 (top N + 其他)."""
    classify = config.get("classify_type", "按产品分类")
    top_n = int(config.get("top_n", 8))
    with repo._session_factory() as s:
        rows = s.execute(
            select(
                BusinessSegment.period,
                BusinessSegment.segment_name,
                BusinessSegment.revenue_ratio,
            ).where(
                BusinessSegment.code == code,
                BusinessSegment.classify_type == classify,
            )
        ).all()
    if not rows:
        raise ValueError(f"{code} 无主营构成数据 ({classify})")
    df = pd.DataFrame(rows, columns=["period", "segment", "ratio"])
    df["period"] = pd.to_datetime(df["period"])
    if start is not None:
        df = df[df.period >= start]
    if end is not None:
        df = df[df.period <= end]
    pivot = df.pivot_table(index="period", columns="segment", values="ratio", aggfunc="sum").fillna(0.0)
    pivot = pivot.sort_index()
    top = pivot.mean().sort_values(ascending=False).head(top_n).index.tolist()
    rest = [c for c in pivot.columns if c not in top]
    if rest:
        pivot["其他"] = pivot[rest].sum(axis=1)
        pivot = pivot[top + ["其他"]]
    else:
        pivot = pivot[top]

    fig = go.Figure()
    for seg in pivot.columns:
        fig.add_trace(go.Bar(x=pivot.index, y=pivot[seg].values * 100.0, name=seg))
    fig.update_layout(
        title=config.get("title") or f"{code} 主营构成 ({classify})",
        barmode="stack", template="plotly_white", height=420,
        yaxis_title="营收占比 %", hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


def multi_compare(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """多公司对比: 同一序列跨公司归一化 (起点=100)."""
    specs = config.get("series", [])
    if not specs:
        raise ValueError("多公司对比配置缺少 series")
    spec = specs[0]
    targets = codes if codes else repo.watchlist_list()
    if not targets:
        raise ValueError("关注清单为空, 无法对比")

    fig = go.Figure()
    for c in targets:
        s = get_series(repo, c, spec["category"], spec["name"], start, end, spec.get("freq", "D"))
        s = s.dropna()
        if s.empty or s.iloc[0] == 0:
            continue
        norm = s / s.iloc[0] * 100.0
        stock = repo.stock_get(c)
        label = f"{c} {stock.name}" if stock and stock.name else c
        fig.add_trace(go.Scatter(x=norm.index, y=norm.values, name=label, mode="lines"))
    fig.update_layout(
        title=config.get("title") or f"{spec['name']} 多公司对比",
        template="plotly_white", hovermode="x unified", height=420,
        yaxis_title="归一化 (起点=100)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


MODULE_BUILDERS = {
    "pe_valuation": pe_valuation,
    "segments_composition": segments_composition,
    "multi_compare": multi_compare,
}