"""侧边栏分组导航 (v1.12, DESIGN.md 附录 5): 页面注册表 / 按钮 key / 跳转请求.

导航为分组按钮行 (Ramp ex-app-shell-row): 选中行白底+卡片边框+3px 柠檬绿指示条 (CSS 层).
页面专属 widget 状态清理规则 (UI-8) 仍由 app.py 的 _PAGE_KEY_PREFIXES 负责.
"""

from __future__ import annotations

import streamlit as st

# (分组标题, [(页面标签, 按钮 key)]); None = 不分组 (首页)
NAV_GROUPS: list[tuple[str | None, list[tuple[str, str]]]] = [
    (None, [("🏠 总览", "nav_overview")]),
    ("分析", [("📈 分析工作台", "nav_workspace"), ("📚 估值备忘录", "nav_guide")]),
    ("数据", [("📦 数据管理", "nav_data"), ("📑 财报原件", "nav_filings")]),
    ("输出", [("📄 报告导出", "nav_report")]),
]
NAV_KEYS: dict[str, str] = {label: key for _, items in NAV_GROUPS for label, key in items}
DEFAULT_PAGE = "🏠 总览"


def request_nav(page: str) -> None:
    """跨页跳转 (深链): 设置待跳转页并 rerun, 由 app.py 统一执行切页清理."""
    if page not in NAV_KEYS:
        raise ValueError(f"未知页面: {page}")
    st.session_state["_nav_pending"] = page
    st.rerun()