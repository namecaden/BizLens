"""模板引擎 (FR-14/16): JSON 配置 → plotly Figure.

config 结构:
{
  "range": "8y" | "all",          # 可选滚动窗口 (缺省 all); 显式 start/end 优先, UI 顶栏范围为全局权威
  "normalize": false,              # 归一化起点=100
  "title": "可选标题",
  "series": [
    {"category": "quotes|financial|metric|segment",
     "name": "close" | "income.OPERATE_INCOME" | "fcf" | "按产品分类:水电",
     "freq": "D|W-FRI|M|Q", "axis": "left|right", "style": "line|bar|area",
     "label": "可选图例名"}
  ]
}
特殊图表走模块: {"module": "pe_valuation|ps_valuation|segments_composition|multi_compare", ...}
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from bizlens.charts.theme import CANVAS, TEMPLATE_NAME
from bizlens.series.access import apply_exclude, get_series, resolve_range
from bizlens.storage.repository import Repository

_STYLE_LABEL = {"line": "线", "bar": "柱", "area": "面积"}
# UI-9: 绘制分层 — 柱最先/面积其次/折线最后 (plotly 后添加的 trace 在上层, 保证折线可观测)
_STYLE_ORDER = {"bar": 0, "area": 1, "line": 2}


def _normalize(s: pd.Series) -> pd.Series:
    s = s.dropna()
    if s.empty:
        return s
    base = s.iloc[0]
    if base == 0:
        return s
    return s / base * 100.0


def _trace(spec: dict, s: pd.Series) -> go.BaseTraceType:
    label = spec.get("label") or spec["name"]
    style = spec.get("style", "line")
    # UI-9 fix: plotly 按图层类型排序 (bar 层在 scatter 层之上), fig.data 顺序控制不了遮挡;
    # 用 trace.zorder 让折线/面积永远画在柱之上 (bar=0 < area=1 < line=2).
    zorder = _STYLE_ORDER.get(style, 2)
    if style == "bar":
        # v1.12.3: 柱段白色发丝描边, 避免同色系块糊在一起
        return go.Bar(
            x=s.index, y=s.values, name=label, zorder=zorder,
            marker=dict(line=dict(color=CANVAS, width=0.5)),
        )
    if style == "area":
        return go.Scatter(x=s.index, y=s.values, name=label, fill="tozeroy", mode="lines", zorder=zorder)
    return go.Scatter(x=s.index, y=s.values, name=label, mode="lines", zorder=zorder)


def build_figure(
    repo: Repository,
    code: str,
    config: dict,
    start: str | pd.Timestamp | None = None,
    end: str | pd.Timestamp | None = None,
    codes: list[str] | None = None,
) -> go.Figure:
    """按配置渲染一张图. codes 仅多公司对比模块使用."""
    from bizlens.charts.modules import MODULE_BUILDERS

    start_ts, end_ts = resolve_range(config.get("range", "all"), start, end)

    if "module" in config:
        builder = MODULE_BUILDERS.get(config["module"])
        if builder is None:
            raise ValueError(f"未知图表模块: {config['module']}")
        return builder(repo, code, config, start_ts, end_ts, codes)

    specs = config.get("series", [])
    if not specs:
        raise ValueError("配置缺少 series")

    normalize = bool(config.get("normalize", False))
    excludes = config.get("exclude")
    secondary = any(sp.get("axis") == "right" for sp in specs)
    fig = make_subplots(specs=[[{"secondary_y": secondary}]])

    left_labels: list[str] = []
    right_labels: list[str] = []
    # UI-9: 按样式分层添加 (bar→area→line); 实际遮挡由 trace.zorder 决定,
    # legendrank 用配置原始序号, 保证图例顺序与配置一致
    ordered = sorted(
        enumerate(specs),
        key=lambda t: (_STYLE_ORDER.get(t[1].get("style", "line"), 2), t[0]),
    )
    for orig_idx, spec in ordered:
        # FEAT-1: 序列级公司 (缺省=全局公司) 与变换链 (缺省=自动默认口径)
        target = spec.get("code") or code
        s = get_series(
            repo, target, spec["category"], spec["name"],
            start_ts, end_ts, spec.get("freq", "D"),
            transforms=spec.get("transforms"),
        )
        s = apply_exclude(s, excludes)
        if s.dropna().empty:
            continue  # 无数据序列跳过, 不报错 (FR 交互规则 3)
        if normalize:
            s = _normalize(s)
        label = spec.get("label") or spec["name"]
        if target != code:
            stock = repo.stock_get(target)
            label = f"{target} {stock.name if stock and stock.name else ''} {label}".strip()
        is_right = spec.get("axis") == "right"
        trace = _trace(spec, s)
        trace.name = label
        trace.legendrank = orig_idx
        fig.add_trace(trace, row=1, col=1, secondary_y=is_right)
        (right_labels if is_right else left_labels).append(label)

    # v1.12.3: 柱序列过多时 unified 悬浮框膨胀盖住图表 → 退化为 closest
    bar_count = sum(1 for t in fig.data if t.type == "bar")
    fig.update_layout(
        title=config.get("title") or f"{code} 组合分析",
        template=TEMPLATE_NAME,
        hovermode="closest" if bar_count > 4 else "x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        height=420,
        margin=dict(l=50, r=50, t=60, b=40),
        barmode="group",
    )
    if normalize:
        fig.update_yaxes(title_text="归一化 (起点=100)")
    else:
        if left_labels:
            fig.update_yaxes(title_text="/".join(left_labels[:2]), secondary_y=False)
        if right_labels:
            fig.update_yaxes(title_text="/".join(right_labels[:2]), secondary_y=True)
    return fig