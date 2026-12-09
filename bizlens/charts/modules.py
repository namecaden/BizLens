"""特殊图表模块 (无法用纯序列配置表达的内置预设)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from sqlalchemy import select

from bizlens.series.access import apply_exclude, get_series
from bizlens.storage.models import BusinessSegment
from bizlens.storage.repository import Repository


def _pe_hline(fig: go.Figure, level: float, color: str, dash: str, label: str) -> None:
    """在右轴 (PE 轴, y2) 上画水平参考线 + 标注.

    注意: add_hline 不支持 secondary_y, 必须用 add_shape 显式指定 yref="y2",
    否则线会画到左轴 (收盘价) 上.
    """
    fig.add_shape(
        type="line", xref="paper", x0=0, x1=1, yref="y2", y0=level, y1=level,
        line=dict(color=color, width=1, dash=dash), opacity=0.6,
    )
    fig.add_annotation(
        xref="paper", x=1, xanchor="right", yref="y2", y=level,
        text=label, showarrow=False, font=dict(size=10, color=color),
        bgcolor="rgba(255,255,255,0.7)",
    )


def pe_valuation(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """PE 估值分析: 收盘价(左) + PE静/PE TTM(右) + 可配置估值参考线.

    config 选项:
    - bands: "quantile" (25/50/75 分位) / "sigma" (均值 ±1σ) / "both" (默认)
    - window: "all" (默认) / "5y" / "3y" — 参考线统计窗口 (消除估值时代混合)
    """
    from plotly.subplots import make_subplots

    close = get_series(repo, code, "quotes", "close", start, end, "D")
    pe_ttm = get_series(repo, code, "quotes", "pe_ttm", start, end, "D")
    pe = get_series(repo, code, "quotes", "pe", start, end, "D")
    excludes = config.get("exclude")
    close = apply_exclude(close, excludes)
    pe_ttm = apply_exclude(pe_ttm, excludes)
    pe = apply_exclude(pe, excludes)

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(x=close.index, y=close.values, name="收盘价", mode="lines"), secondary_y=False)
    fig.add_trace(go.Scatter(x=pe_ttm.index, y=pe_ttm.values, name="PE(TTM)", mode="lines"), secondary_y=True)
    fig.add_trace(
        go.Scatter(x=pe.index, y=pe.values, name="PE(静)", mode="lines", line=dict(dash="dot")),
        secondary_y=True,
    )

    # 统计窗口: 参考线只用近 N 年数据计算 (图中曲线仍按显示范围)
    window = config.get("window", "all")
    valid = pe_ttm.dropna()
    if window in ("3y", "5y") and not valid.empty:
        cutoff = valid.index.max() - pd.DateOffset(years=int(window[0]))
        valid = valid[valid.index >= cutoff]

    bands = config.get("bands", "both")
    if not valid.empty:
        if bands in ("quantile", "both"):
            for q, color in [(0.25, "green"), (0.5, "orange"), (0.75, "red")]:
                level = float(valid.quantile(q))
                _pe_hline(fig, level, color, "dash", f"{int(q * 100)}分位 {level:.1f}")
        if bands in ("sigma", "both"):
            mu, sd = float(valid.mean()), float(valid.std())
            _pe_hline(fig, mu, "gray", "dot", f"均值 {mu:.1f}")
            _pe_hline(fig, mu + sd, "red", "dashdot", f"+1σ {mu + sd:.1f} (高估)")
            _pe_hline(fig, mu - sd, "green", "dashdot", f"-1σ {mu - sd:.1f} (低估)")

    window_label = {"all": "全历史", "3y": "近3年", "5y": "近5年"}.get(window, "全历史")
    bands_label = {"quantile": "分位带", "sigma": "均值±1σ", "both": "分位带+均值±1σ"}.get(bands, "分位带+均值±1σ")
    fig.update_layout(
        title=config.get("title") or f"{code} PE估值分析 · {bands_label} · 统计窗口: {window_label}",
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
    for r in config.get("exclude") or []:
        lo = pd.Timestamp(r["start"]) if r.get("start") else pd.Timestamp.min
        hi = pd.Timestamp(r["end"]) if r.get("end") else pd.Timestamp.max
        df = df[~((df.period >= lo) & (df.period <= hi))]
    if df.empty:
        raise ValueError(f"{code} 屏蔽后无主营构成数据 ({classify})")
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
        s = apply_exclude(s, config.get("exclude"))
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