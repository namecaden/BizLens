"""BizLens UI 主入口: streamlit run bizlens/ui/app.py (或 bizlens ui).

左侧导航 + 右侧主区域; 侧边栏底部常驻库状态灯.
UI-8: 页面切换时清理上一页专属 widget 状态, 避免残留/串页.
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="BizLens", page_icon="🔍", layout="wide")

from bizlens.ui.common import db_ready, sidebar_status  # noqa: E402

# 各页面专属 widget key 前缀 (切页时清理); 布局/结果类状态跨页保留
_PAGE_KEY_PREFIXES: dict[str, tuple[str, ...]] = {
    "📦 数据管理": ("add_", "imp_", "map_"),
    "📈 分析工作台": ("ws_", "ge_", "tpl_"),
    "📑 财报原件": ("fr_",),
    "📄 报告导出": ("rp_",),
    "📚 估值备忘录": (),
}
_PRESERVED_KEYS = {
    "ws_slots", "ws_epochs", "ws_code", "ws_range", "ws_start", "ws_end",
    "rp_result", "_page",
}


def _cleanup_page_state(prev_page: str | None) -> None:
    for prefix in _PAGE_KEY_PREFIXES.get(prev_page or "", ()):
        for key in list(st.session_state.keys()):
            if key.startswith(prefix) and key not in _PRESERVED_KEYS:
                del st.session_state[key]


st.sidebar.title("BizLens 🔍")
page = st.sidebar.radio(
    "导航",
    ["📦 数据管理", "📈 分析工作台", "📑 财报原件", "📄 报告导出", "📚 估值备忘录"],
    label_visibility="collapsed",
)
prev_page = st.session_state.get("_page")
if prev_page != page:
    _cleanup_page_state(prev_page)
    st.session_state["_page"] = page

with st.sidebar:
    sidebar_status()

if not db_ready():
    st.info("数据库尚未初始化。点击左侧「去初始化」，或命令行运行 `bizlens init`。")
    st.stop()

if page == "📦 数据管理":
    from bizlens.ui.page_data import render

    render()
elif page == "📈 分析工作台":
    from bizlens.ui.page_workspace import render

    render()
elif page == "📑 财报原件":
    from bizlens.ui.page_filings import render

    render()
elif page == "📚 估值备忘录":
    from bizlens.ui.page_valuation_guide import render

    render()
else:
    from bizlens.ui.page_report import render

    render()