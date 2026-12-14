"""📑 财报原件页: 关注公司的财报公告清单 (巨潮资讯) + 内嵌 PDF 预览 + 本地缓存.

清单由 bizlens sync / 数据管理页一键同步抓取 (元数据随 .db 迁移);
PDF 原件按需下载缓存到 data/reports/{code}/, 之后离线可看.
"""

from __future__ import annotations

import base64

import pandas as pd
import streamlit as st

from bizlens.config import load_settings
from bizlens.filings import REPORT_TYPE_LABELS, cache_path, download_pdf
from bizlens.ui.common import company_options, get_repo


def _cached_bytes(filing: dict) -> bytes | None:
    """已缓存且文件存在 → 读取字节; 缓存记录在但文件丢失 → 视为未缓存."""
    if not filing.get("local_path"):
        return None
    path = load_settings().data_dir / filing["local_path"]
    if not path.exists():
        return None
    return path.read_bytes()


def _fetch_and_cache(repo, filing: dict) -> None:
    settings = load_settings()
    dest = cache_path(settings.data_dir, filing["code"], filing["period"], filing["report_type"])
    with st.spinner(f"下载原件中 ({filing['title']})…"):
        size = download_pdf(filing["pdf_url"], dest)
    repo.filing_mark_downloaded(
        filing["code"], filing["announcement_id"],
        str(dest.relative_to(settings.data_dir)), size,
    )


def render() -> None:
    st.title("📑 财报原件")
    repo = get_repo()
    opts = company_options(repo)
    if not opts:
        st.info("关注清单为空 → 先到「数据管理」添加公司并同步")
        st.stop()

    c1, c2, c3 = st.columns([2, 1, 1])
    code = c1.selectbox("公司", list(opts), format_func=lambda c: opts[c], key="fr_code")
    filings = repo.filings_list(code)
    if not filings:
        st.info("暂无财报清单 → 运行 `bizlens sync` (或「数据管理」页一键同步) 抓取巨潮资讯公告")
        st.stop()

    types = [t for t in REPORT_TYPE_LABELS if any(f["report_type"] == t for f in filings)]
    type_labels = {"all": "全部类型"} | {t: REPORT_TYPE_LABELS[t] for t in types}
    sel_type = c2.selectbox("类型", list(type_labels), format_func=lambda t: type_labels[t], key="fr_type")
    years = sorted({f["period"][:4] for f in filings}, reverse=True)
    year_opts = ["全部年份"] + years
    sel_year = c3.selectbox("年份", year_opts, key="fr_year")

    shown = [
        f for f in filings
        if (sel_type == "all" or f["report_type"] == sel_type)
        and (sel_year == "全部年份" or f["period"].startswith(sel_year))
    ]
    if not shown:
        st.caption("当前筛选下无公告")
        st.stop()

    df = pd.DataFrame([
        {
            "报告期": f["period"],
            "类型": REPORT_TYPE_LABELS.get(f["report_type"], f["report_type"]),
            "标题": f["title"],
            "披露日": f["announce_date"],
            "缓存": "✅ 已缓存" if f.get("local_path") else "未下载",
        }
        for f in shown
    ])
    st.dataframe(df, use_container_width=True, hide_index=True)

    pick_label = st.selectbox(
        "选择报告 (预览/下载)", list(range(len(shown))),
        format_func=lambda i: f"{shown[i]['period']} {REPORT_TYPE_LABELS.get(shown[i]['report_type'], '')} · {shown[i]['title']}",
        key="fr_pick",
    )
    filing = shown[pick_label]
    data = _cached_bytes(filing)

    c1, c2, c3 = st.columns([1, 1, 2])
    if data is None:
        if c1.button("📥 获取原件 (下载并缓存)", key="fr_fetch", use_container_width=True):
            try:
                _fetch_and_cache(repo, filing)
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(f"下载失败: {str(exc)[:150]}")
                st.caption("可点「巨潮原文页」在线查看, 或稍后重试")
    else:
        size_mb = (filing.get("size_bytes") or len(data)) / 1e6
        c1.download_button(
            f"⬇️ 下载 PDF ({size_mb:.1f}MB)", data=data,
            file_name=f"{filing['period']}_{REPORT_TYPE_LABELS.get(filing['report_type'], '')}_{code}.pdf",
            mime="application/pdf", key="fr_dl", use_container_width=True,
        )
        if c2.button("🗑 清除缓存", key="fr_uncache", use_container_width=True):
            path = load_settings().data_dir / filing["local_path"]
            path.unlink(missing_ok=True)
            repo.filing_mark_downloaded(filing["code"], filing["announcement_id"], None, None)
            st.rerun()
    c3.link_button("🔗 巨潮原文页", filing["detail_url"], use_container_width=True)

    if data is not None:
        st.caption(f"{filing['title']} · 披露日 {filing['announce_date']} · 本地缓存离线可看")
        if hasattr(st, "pdf"):
            # st.pdf (streamlit-pdf): 组件内用 PDF.js 渲染. 旧的 data: iframe 方案
            # 在 Chrome 的 sandboxed iframe 里被禁止显示 PDF, 且大文件受 data: URL 大小限制
            st.pdf(data, height=800)
        else:  # 旧版 Streamlit 无 st.pdf 时回退
            b64 = base64.b64encode(data).decode()
            st.components.v1.html(
                f'<iframe src="data:application/pdf;base64,{b64}" '
                f'width="100%" height="800" style="border:none;"></iframe>',
                height=820, scrolling=False,
            )
    else:
        st.caption("未缓存: 点「获取原件」下载后即可内嵌预览; 或直接打开巨潮原文页在线查看")