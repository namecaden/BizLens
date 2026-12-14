"""MD 报告生成测试 (FR-10)."""

from __future__ import annotations

from bizlens.report import build_markdown_report


def test_report_full(stocked_repo):
    md = build_markdown_report(
        stocked_repo, "600900",
        start="2024-01-01", end="2024-12-31",
        preset_names=["价格vs营收(近8年)"],
        chart_links={"价格vs营收(近8年)": "output/chart1.html"},
    )
    assert md.startswith("# 长江电力 (600900) 分析报告")
    assert "## 1. 数据覆盖" in md
    assert "## 2. 关键财务指标" in md
    assert "自由现金流(TTM,元)" in md
    assert "## 3. 估值统计" in md
    assert "PE(TTM)" in md
    assert "## 4. 主营构成" in md
    assert "水电" in md
    assert "[价格vs营收(近8年)](output/chart1.html)" in md


def test_report_empty_company(repo):
    repo.stock_upsert("999999", name="空公司")
    md = build_markdown_report(repo, "999999")
    assert "# 空公司 (999999) 分析报告" in md
    # 无数据 → 指标行显示 '-' 而非报错
    assert "| 营业收入(TTM,元) | - | - |" in md


def test_report_no_presets(stocked_repo):
    md = build_markdown_report(stocked_repo, "600900")
    assert "## 5. 关联图表" not in md