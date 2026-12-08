"""页面 3: 报告导出 (FR-10): 单公司 MD 分析报告 + 关联图表 HTML."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import streamlit as st

from bizlens.charts import build_figure
from bizlens.report import build_markdown_report
from bizlens.ui.common import (
    RANGE_OPTIONS,
    company_has_data,
    company_options,
    get_repo,
    resolve_ui_range,
)


def render() -> None:
    st.title("📄 报告导出")
    repo = get_repo()
    opts = company_options(repo)
    if not opts:
        st.info("关注清单为空 → 先到「数据管理」添加公司并同步")
        return

    c1, c2, c3 = st.columns([2, 1, 1])
    code = c1.selectbox("公司", list(opts), format_func=lambda c: opts[c], key="rp_code")
    range_label = c2.selectbox("范围", list(RANGE_OPTIONS), key="rp_range")
    custom_start = custom_end = None
    if range_label == "自定义":
        custom_start = c3.date_input("起", key="rp_start")
        custom_end = c3.date_input("止", key="rp_end")
    start, end = resolve_ui_range(range_label, custom_start, custom_end)

    presets = [p["name"] for p in repo.preset_list(type_="chart")]
    chosen = st.multiselect("关联图表 (导出交互 HTML 并在报告中引用)", presets, key="rp_presets")

    if not company_has_data(repo, code):
        st.warning(f"{opts[code]} 暂无数据 → 到「数据管理」页一键同步")
        return

    if st.button("生成报告", type="primary"):
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        out_dir = Path("output") / f"report_{code}_{stamp}"
        out_dir.mkdir(parents=True, exist_ok=True)
        chart_links: dict[str, str] = {}
        for name in chosen:
            preset = repo.preset_get(name)
            try:
                fig = build_figure(repo, code, preset["config"], start, end)
                safe = name.replace("/", "_").replace(" ", "_")
                path = out_dir / f"{safe}.html"
                fig.write_html(path)
                chart_links[name] = str(path)
            except ValueError as exc:
                st.warning(f"图表「{name}」渲染失败: {exc}")

        md = build_markdown_report(repo, code, start, end, chosen, chart_links)
        md_path = out_dir / f"{code}_分析报告.md"
        md_path.write_text(md, encoding="utf-8")
        st.session_state.rp_result = (md, md_path, out_dir)

    if "rp_result" in st.session_state:
        md, md_path, out_dir = st.session_state.rp_result
        st.success(f"已生成: {md_path} (关联图表在 {out_dir}/)")
        st.download_button("⬇️ 下载 Markdown 报告", md, file_name=md_path.name, mime="text/markdown")
        with st.expander("报告预览", expanded=True):
            st.markdown(md)