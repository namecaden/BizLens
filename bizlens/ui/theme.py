"""CSS 注入层 (DESIGN.md 附录 1 层③): 仅渐进增强, 不改 DOM 结构.

核心观感靠 .streamlit/config.toml (层①) 与 plotly template (层②);
本层只补官方 API 够不到的部分: 柠檬绿配给 (主 CTA/导航指示条)、
metric 卡石色底、分位徽章、品牌区 eyebrow. 选择器最小化, 跨版本失效时页面仍可用.
"""

from __future__ import annotations

import streamlit as st

_CSS = """
<style>
/* 字体栈: 商业字体不可得, 系统栈替代, 不依赖外网 CDN (DESIGN.md 附录 3) */
html, body, .stApp, [data-testid="stSidebar"] {
  font-family: "Segoe UI", "Microsoft YaHei", "PingFang SC", -apple-system, sans-serif;
}
/* Ramp: 全站字重 400, 层级靠字号 + ink/muted 两色 */
h1, h2, h3, h4, h5, h6 { font-weight: 400; }

/* 品牌区 eyebrow / 导航分组标题 */
.bl-eyebrow { font-size: 10px; letter-spacing: .5px; text-transform: uppercase;
              color: #6d6c6b; margin-bottom: 2px; }
.bl-nav-group { font-size: 10px; letter-spacing: .5px; color: #6d6c6b;
                padding: 10px 12px 2px; text-transform: uppercase; }
.bl-muted { color: #6d6c6b; font-weight: 400; }

/* 侧边栏导航选中行: 白底 + 卡片边框 + 3px 柠檬绿指示条 (ex-app-shell-row) */
section[data-testid="stSidebar"] button[kind="primary"],
section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {
  background: #ffffff; color: #0c0a08; border: 1px solid #dfdddb;
  border-left: 3px solid #e4f222; font-weight: 400;
}
section[data-testid="stSidebar"] button[kind="primary"]:hover,
section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]:hover {
  background: #ffffff; color: #0c0a08; border-color: #d2cecb; border-left-color: #e4f222;
}
section[data-testid="stSidebar"] button[kind="secondary"],
section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"] {
  color: #6d6c6b; border-color: transparent; background: transparent; font-weight: 400;
}
section[data-testid="stSidebar"] button[kind="secondary"]:hover,
section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]:hover {
  background: #eceae7; color: #0c0a08;
}

/* 主区主 CTA: 柠檬绿填充 + 炭黑字 (严格配给: 仅同步类主动作) */
section[data-testid="stMain"] button[kind="primary"],
section[data-testid="stMain"] button[data-testid="stBaseButton-primary"] {
  background: #e4f222; color: #0c0a08; border: 1px solid transparent;
}
section[data-testid="stMain"] button[kind="primary"]:hover,
section[data-testid="stMain"] button[data-testid="stBaseButton-primary"]:hover {
  background: #d8e61e; color: #0c0a08;
}

/* metric 卡: 石色底 + 发丝线 + 12px 圆角, 零阴影 */
[data-testid="stMetric"] {
  background: #f4f2f0; border: 1px solid #dfdddb; border-radius: 12px; padding: 12px 16px;
}
[data-testid="stMetricLabel"] { color: #6d6c6b; }

/* 图表卡/带边框容器: 发丝线 + 8px */
[data-testid="stVerticalBlockBorderWrapper"] { border-color: #d2cecb; border-radius: 8px; }

/* 估值分位徽章: 低=炭黑实心 (便宜信号), 高=石色描边, 中=浅石 (色彩配给, 不用红绿) */
.bl-badge { display: inline-block; font-size: 12px; line-height: 16px;
           padding: 3px 10px; border-radius: 12px; margin: 4px 0; }
.bl-badge-low { background: #1a1919; color: #ffffff; }
.bl-badge-high { background: #ffffff; color: #0c0a08; border: 1px solid #d2cecb; }
.bl-badge-mid { background: #f4f2f0; color: #6d6c6b; border: 1px solid #dfdddb; }
.bl-badge-na { background: #f4f2f0; color: #6d6c6b; }
</style>
"""


def inject_css() -> None:
    """幂等注入 (每次脚本运行一次, Streamlit 自动去重渲染)."""
    st.markdown(_CSS, unsafe_allow_html=True)