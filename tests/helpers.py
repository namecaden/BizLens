"""测试导航 helper (v1.12): 分组按钮导航替代旧 radio."""

from __future__ import annotations

from bizlens.ui.navigation import NAV_KEYS


def goto_page(at, label: str):
    """点击侧边栏导航按钮切页 (等价旧 at.sidebar.radio[0].set_value(label).run())."""
    at.sidebar.button(key=NAV_KEYS[label]).click()
    return at.run()