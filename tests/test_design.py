"""设计语言测试 (v1.12, Ramp DESIGN.md): 主题 tokens / plotly template / 语义色保留."""

from __future__ import annotations

from pathlib import Path

try:
    import tomllib
except ImportError:  # Python 3.10
    import tomli as tomllib

ROOT = Path(__file__).resolve().parent.parent


def _theme_config() -> dict:
    with (ROOT / ".streamlit" / "config.toml").open("rb") as f:
        return tomllib.load(f)


def test_theme_tokens_match_design_md():
    """config.toml tokens 与 DESIGN.md 附录映射表一致."""
    theme = _theme_config()["theme"]
    assert theme["base"] == "light"
    assert theme["primaryColor"] == "#1a1919"  # 炭黑 (柠檬绿仅 CSS 层配给)
    assert theme["backgroundColor"] == "#ffffff"
    assert theme["secondaryBackgroundColor"] == "#f4f2f0"
    assert theme["textColor"] == "#0c0a08"
    assert theme["borderColor"] == "#d2cecb"
    assert theme["buttonRadius"] == "6px"
    assert theme["baseRadius"] == "8px"
    assert theme["baseFontWeight"] == 400
    assert theme["headingFontWeights"] == [400] * 6
    assert theme["metricValueFontWeight"] == 400
    sidebar = _theme_config()["theme"]["sidebar"]
    assert sidebar["backgroundColor"] == "#f4f2f0"
    assert sidebar["secondaryBackgroundColor"] == "#ffffff"


def test_theme_keys_are_valid_streamlit_options():
    """所有主题键均为当前 streamlit 版本合法选项 (防拼写错误静默失效)."""
    from streamlit import config

    opts = config.get_config_options()
    data = _theme_config()
    for k, v in data["theme"].items():
        if isinstance(v, dict):
            for k2 in v:
                assert f"theme.{k}.{k2}" in opts, f"未知选项 theme.{k}.{k2}"
        else:
            assert f"theme.{k}" in opts, f"未知选项 theme.{k}"


def test_plotly_template_registered():
    import plotly.io as pio

    from bizlens.charts.theme import COLORWAY, TEMPLATE_NAME, register_template

    register_template()  # 幂等
    assert TEMPLATE_NAME in pio.templates
    layout = pio.templates[TEMPLATE_NAME].layout
    assert layout.paper_bgcolor == "#ffffff"
    assert layout.plot_bgcolor == "#ffffff"
    assert layout.colorway[0] == COLORWAY[0] == "#1a1919"
    assert "Segoe UI" in layout.font.family
    assert layout.xaxis.gridcolor == "#e5e7eb"  # hairline-soft 发丝网格
    assert layout.hoverlabel.bgcolor == "#f4f2f0"


def test_build_figure_uses_bizlens_template(stocked_repo):
    import plotly.io as pio

    from bizlens.charts import build_figure, seed_builtin_presets
    from bizlens.charts.theme import TEMPLATE_NAME

    seed_builtin_presets(stocked_repo)
    for name in ("价格vs营收", "PE估值分析", "主营构成"):
        preset = stocked_repo.preset_get(name)
        fig = build_figure(stocked_repo, "600900", preset["config"])
        assert fig.layout.template == pio.templates[TEMPLATE_NAME], (
            f"{name} 未使用 bizlens template"
        )


def test_semantic_band_colors_preserved(stocked_repo):
    """金融语义色不被设计 tokens 覆盖: 分位绿/橙/红, σ 红/绿."""
    from bizlens.charts import build_figure, seed_builtin_presets

    seed_builtin_presets(stocked_repo)
    preset = stocked_repo.preset_get("PE估值分析")
    fig = build_figure(stocked_repo, "600900", preset["config"])
    line_colors = {s.line.color for s in fig.layout.shapes}
    assert {"green", "orange", "red", "gray"} <= line_colors


def test_colorway_is_multi_hue():
    """v1.12.3: 色板必须真多色相 (旧 6 色全中性灰, 叠图无分辨力); ≥9 色覆盖主营构成 8+其他."""
    from bizlens.charts.theme import COLORWAY

    assert len(COLORWAY) >= 9
    assert len(set(COLORWAY)) == len(COLORWAY)  # 无重复
    assert COLORWAY[0] == "#1a1919"  # 炭黑主序列不变 (Ramp token)

    def chroma(hex_color: str) -> int:
        r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
        return max(r, g, b) - min(r, g, b)

    # 至少 6 个明确彩色 (RGB 色度 ≥40), 杜绝"全灰黑"色板回潮
    assert sum(chroma(c) >= 40 for c in COLORWAY) >= 6


def test_bar_traces_have_white_separators(stocked_repo):
    """v1.12.3: 柱状 trace 白色发丝描边 (堆叠柱段间/分组柱间可分辨)."""
    from bizlens.charts import build_figure, seed_builtin_presets

    seed_builtin_presets(stocked_repo)
    for name in ("主营构成", "价格vs营收"):
        preset = stocked_repo.preset_get(name)
        fig = build_figure(stocked_repo, "600900", preset["config"])
        bars = [t for t in fig.data if t.type == "bar"]
        assert bars, f"{name} 应含柱状 trace"
        for t in bars:
            assert t.marker.line.color == "#ffffff"
            assert t.marker.line.width > 0


def test_stacked_bar_hover_closest(stocked_repo):
    """v1.12.3: 堆叠柱 hover 降噪 — unified 会罗列全部段标签盖住图表, closest 只显悬停段."""
    from bizlens.charts import build_figure, seed_builtin_presets

    seed_builtin_presets(stocked_repo)
    fig = build_figure(stocked_repo, "600900", stocked_repo.preset_get("主营构成")["config"])
    assert fig.layout.hovermode == "closest"

    fig2 = build_figure(stocked_repo, "600900", {
        "module": "structure_bar", "statement": "balance",
        "groups": [{"name": "有息负债", "items": ["SHORT_LOAN", "LONG_LOAN"]}],
    })
    assert fig2.layout.hovermode == "closest"
    # hover 仍显示成员科目 (customdata 保留)
    assert "SHORT_LOAN" in fig2.data[0].customdata[0]


def test_hover_guard_by_trace_count(stocked_repo):
    """v1.12.3: 少序列折线叠图保留 unified 对照; 柱序列 >4 的自由叠图退化 closest."""
    from bizlens.charts import build_figure, seed_builtin_presets

    seed_builtin_presets(stocked_repo)
    fig = build_figure(stocked_repo, "600900", stocked_repo.preset_get("营收现金流趋势")["config"])
    assert fig.layout.hovermode == "x unified"

    bars = [
        {"category": "financial", "name": f"balance.{item}", "freq": "Q", "style": "bar"}
        for item in ("MONETARYFUNDS", "INVENTORY", "SHORT_LOAN", "LONG_LOAN", "ACCOUNTS_PAYABLE")
    ]
    fig2 = build_figure(stocked_repo, "600900", {"series": bars})
    assert len(fig2.data) == 5
    assert fig2.layout.hovermode == "closest"


def test_css_injection_smoke(ui_env):
    """CSS 注入层不破坏 AppTest; 关键选择器存在 (柠檬绿配给/导航指示条/metric 卡)."""
    from streamlit.testing.v1 import AppTest

    from bizlens.ui.common import init_db

    init_db()
    app = str(ROOT / "bizlens" / "ui" / "app.py")
    at = AppTest.from_file(app, default_timeout=30).run()
    assert not at.exception
    css = "\n".join(m.value for m in at.markdown if "<style>" in m.value)
    assert "#e4f222" in css  # 柠檬绿仅 CSS 层配给
    assert 'section[data-testid="stSidebar"] button[kind="primary"]' in css
    assert '[data-testid="stMetric"]' in css
    assert "Segoe UI" in css  # 系统字体栈, 无外网 CDN
    assert "fonts.googleapis.com" not in css