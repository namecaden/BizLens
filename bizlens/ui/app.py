"""BizLens UI 主入口: streamlit run bizlens/ui/app.py (或 bizlens ui).

左侧导航 + 右侧主区域; 侧边栏底部常驻库状态灯.
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="BizLens", page_icon="🔍", layout="wide")

from bizlens.ui.common import db_ready, sidebar_status  # noqa: E402

st.sidebar.title("BizLens 🔍")
page = st.sidebar.radio(
    "导航",
    ["📦 数据管理", "📈 分析工作台", "📄 报告导出", "📚 估值备忘录"],
    label_visibility="collapsed",
)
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
elif page == "📚 估值备忘录":
    from bizlens.ui.page_valuation_guide import render

    render()
else:
    from bizlens.ui.page_report import render

    render()