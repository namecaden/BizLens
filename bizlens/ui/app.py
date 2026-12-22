"""BizLens UI 主入口: streamlit run bizlens/ui/app.py (或 bizlens ui).

左侧分组导航 (v1.12) + 右侧主区域; 侧边栏底部常驻库状态灯.
UI-8: 页面切换时清理上一页专属 widget 状态, 避免残留/串页.
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="BizLens", page_icon="🔍", layout="wide")

from bizlens.ui.common import db_ready, get_repo, sidebar_status  # noqa: E402
from bizlens.ui.navigation import DEFAULT_PAGE, NAV_GROUPS, NAV_KEYS  # noqa: E402
from bizlens.ui.theme import inject_css  # noqa: E402

inject_css()

# 各页面专属 widget key 前缀 (切页时清理); 布局/结果类状态跨页保留
_PAGE_KEY_PREFIXES: dict[str, tuple[str, ...]] = {
    "🏠 总览": ("ov_",),
    "📦 数据管理": ("add_", "imp_", "map_"),
    "📈 分析工作台": ("ws_", "ge_", "tpl_"),
    "📑 财报原件": ("fr_",),
    "📄 报告导出": ("rp_",),
    "📚 估值备忘录": (),
}
_PRESERVED_KEYS = {
    "ws_slots", "ws_epochs", "ws_code", "ws_range", "ws_start", "ws_end",
    "ws_exclude",  # v1.14.0 全局数据屏蔽: 与布局同为工作台会话态, 切页不丢
    "rp_result", "_page",
}


def _cleanup_page_state(prev_page: str | None) -> None:
    for prefix in _PAGE_KEY_PREFIXES.get(prev_page or "", ()):
        for key in list(st.session_state.keys()):
            if key.startswith(prefix) and key not in _PRESERVED_KEYS:
                del st.session_state[key]


def _switch_to(page: str) -> None:
    prev = st.session_state.get("_page")
    if prev != page:
        _cleanup_page_state(prev)
        st.session_state["_page"] = page


# 深链跳转 (总览页公司卡 → 工作台): 先处理 pending, 再渲染导航
_pending = st.session_state.pop("_nav_pending", None)
if _pending in NAV_KEYS:
    _switch_to(_pending)
    st.rerun()

page = st.session_state.get("_page") or DEFAULT_PAGE
if page not in NAV_KEYS:  # 旧会话残留值兜底
    page = DEFAULT_PAGE
    st.session_state["_page"] = page

# 品牌区 (Ramp: eyebrow + 字标, 字重 400)
st.sidebar.markdown(
    '<div class="bl-eyebrow">A股财报 · 业务分析</div>', unsafe_allow_html=True
)
st.sidebar.title("BizLens 🔍")

for group, items in NAV_GROUPS:
    if group:
        st.sidebar.markdown(
            f'<div class="bl-nav-group">{group}</div>', unsafe_allow_html=True
        )
    for label, key in items:
        if st.sidebar.button(
            label, key=key, width="stretch",
            type="primary" if label == page else "secondary",
        ):
            _switch_to(label)
            st.rerun()

with st.sidebar:
    sidebar_status()

if not db_ready():
    st.info("数据库尚未初始化。点击左侧「去初始化」，或命令行运行 `bizlens init`。")
    st.stop()

# 行内深链 (?goto=code, 总览信号主表「去分析 →」): 校验后预选公司跳工作台.
# 先清参数再 rerun, 避免刷新/回退重复触发; ws_code 属保留 key, 切页清理不丢.
_goto = st.query_params.get("goto")
if _goto:
    del st.query_params["goto"]
    if _goto in get_repo().watchlist_list():
        st.session_state["ws_code"] = _goto
        _switch_to("📈 分析工作台")
        st.rerun()

if page == "🏠 总览":
    from bizlens.ui.page_overview import render

    render()
elif page == "📦 数据管理":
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