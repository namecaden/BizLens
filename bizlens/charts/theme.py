"""BizLens 图表设计语言: plotly template (Ramp DESIGN.md tokens, 见根目录 DESIGN.md 附录).

导入本模块即幂等注册 "bizlens" template; 所有图表骨架统一 template=TEMPLATE_NAME.
金融语义色 (分位绿/橙/红, σ 红/绿, 红涨绿跌) 由各模块显式指定, 不被 template 覆盖.
"""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

TEMPLATE_NAME = "bizlens"

# Ramp tokens
FONT_FAMILY = '"Segoe UI", "Microsoft YaHei", "PingFang SC", -apple-system, sans-serif'
INK = "#0c0a08"
INK_MUTED = "#6d6c6b"
CANVAS = "#ffffff"
CANVAS_SOFT = "#f4f2f0"
HAIRLINE = "#d2cecb"
HAIRLINE_SOFT = "#e5e7eb"
# 数据序列低饱和多色相色板 (chrome 单色原则对数据可视化例外, DESIGN.md 附录 4)
# v1.12.3 修复: 旧 6 色全为中性灰 (色相差为零), 叠图/堆叠柱无法分辨;
# 现 10 色 = 炭黑主序列 + 7 个低饱和色相 + 2 中性兜底, 覆盖主营构成 top8+其他 9 段不复用
COLORWAY = [
    "#1a1919",  # 炭黑: 主序列 (Ramp token)
    "#4e6e9e",  # 黛蓝
    "#b07048",  # 陶土
    "#4a8a84",  # 松石
    "#8f6b9e",  # 黛紫
    "#7a8c4a",  # 橄榄
    "#b09a5a",  # 赭金
    "#b07a8a",  # 玫瑰灰
    "#5b6770",  # 青灰 (中性过渡)
    "#a89f91",  # 暖灰 (中性兜底)
]


def _axis_tokens() -> dict:
    return dict(
        gridcolor=HAIRLINE_SOFT,
        zerolinecolor=HAIRLINE,
        linecolor=HAIRLINE,
        linewidth=1,
        tickfont=dict(family=FONT_FAMILY, size=11, color=INK_MUTED),
        title=dict(font=dict(family=FONT_FAMILY, size=12, color=INK_MUTED)),
    )


def register_template() -> None:
    """幂等注册 bizlens plotly template."""
    if TEMPLATE_NAME in pio.templates:
        return
    layout = go.Layout(
        paper_bgcolor=CANVAS,
        plot_bgcolor=CANVAS,
        font=dict(family=FONT_FAMILY, size=12, color=INK),
        colorway=COLORWAY,
        title=dict(font=dict(family=FONT_FAMILY, size=16, color=INK), x=0.0, xanchor="left"),
        xaxis=_axis_tokens(),
        yaxis=_axis_tokens(),
        hoverlabel=dict(
            bgcolor=CANVAS_SOFT, bordercolor=HAIRLINE,
            font=dict(family=FONT_FAMILY, size=12, color=INK),
        ),
        legend=dict(font=dict(family=FONT_FAMILY, size=11, color=INK_MUTED)),
    )
    pio.templates[TEMPLATE_NAME] = go.layout.Template(layout=layout)


register_template()