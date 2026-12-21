"""📑 财报原件页: 关注公司的财报公告清单 (巨潮资讯) + 内嵌 PDF 预览 + 本地缓存.

清单由 bizlens sync / 数据管理页一键同步抓取 (元数据随 .db 迁移);
PDF 原件按需下载缓存到 data/reports/{code}/, 之后离线可看.
OPEN-5: 支持标题/报告期搜索 + 批量获取原件 (进度条/跳过已缓存/失败明细可重试).
v1.12.2: PDF 默认高度 1000; 右上「⛶ 全屏」隐藏侧边栏/顶栏放大预览;
PDF 下方附该报告期财务三表原始科目速览 (tab 页, 与原件同源数据).
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from bizlens.config import load_settings
from bizlens.filings import REPORT_TYPE_LABELS, cache_path, download_pdf
from bizlens.series.grouping import STATEMENTS, STATEMENT_LABELS, item_label
from bizlens.ui.common import company_options, get_repo

# 全屏模式: 隐藏侧边栏/顶栏, 主区铺满 (渐进增强, 选择器失效时大 PDF 仍可用)
_FULL_CSS = """
<style>
section[data-testid="stSidebar"] { display: none; }
header[data-testid="stHeader"] { display: none; }
[data-testid="stMainBlockContainer"] { max-width: 100%; padding: 0.5rem 1rem; }
</style>
"""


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
        dest.relative_to(settings.data_dir).as_posix(), size,
    )


def _batch_fetch(repo, picks: list[dict]) -> None:
    """批量下载: 跳过已缓存, 逐份进度, 失败不中断 (明细存 session 供重试)."""
    todo = [f for f in picks if not f.get("local_path")]
    skipped = len(picks) - len(todo)
    ok = 0
    failures: list[tuple[str, str]] = []
    if todo:
        prog = st.progress(0.0, text="批量下载原件…")
        for i, f in enumerate(todo, 1):
            try:
                _fetch_and_cache(repo, f)
                ok += 1
            except Exception as exc:  # noqa: BLE001 - 单份失败不中断批量
                failures.append((f["title"], str(exc)[:120]))
            prog.progress(i / len(todo), text=f"批量下载 {i}/{len(todo)}")
    st.session_state["fr_batch_result"] = {"ok": ok, "skipped": skipped, "failures": failures}
    st.rerun()


def _pick_label(shown: list[dict], i: int) -> str:
    f = shown[i]
    return f"{f['period']} {REPORT_TYPE_LABELS.get(f['report_type'], '')} · {f['title']}"


def _apply_filters(filings: list[dict]) -> list[dict]:
    """按 session 中的类型/年份/搜索过滤 (全屏模式复用, 不重渲染筛选 widget)."""
    sel_type = st.session_state.get("fr_type", "all")
    sel_year = st.session_state.get("fr_year", "全部年份")
    search = (st.session_state.get("fr_search") or "").strip().lower()
    return [
        f for f in filings
        if (sel_type == "all" or f["report_type"] == sel_type)
        and (sel_year == "全部年份" or f["period"].startswith(sel_year))
        and (not search or search in f["title"].lower() or search in f["period"])
    ]


def _statements_quick_view(repo, code: str, period: str) -> None:
    """PDF 原件下方: 该报告期财务三表原始科目速览 (tab 页, 与原件同源数据)."""
    rows = repo.financial_items_for_period(code, period)
    st.markdown(f"**财务三表原始数据速览 · {period}**")
    if not rows:
        st.caption(f"库内无 {period} 三表数据 → 运行 `bizlens sync` 后此处可直接对照原件")
        return
    tabs = st.tabs([STATEMENT_LABELS[s] for s in STATEMENTS])
    for tab, stmt in zip(tabs, STATEMENTS):
        items = [r for r in rows if r["statement_type"] == stmt]
        with tab:
            if not items:
                st.caption("该表无数据")
            else:
                df = pd.DataFrame([
                    {"科目": item_label(r["item_name"]),
                     "原始代码": r["item_name"],
                     "金额(元)": r["value"]}
                    for r in items
                ])
                st.dataframe(df, hide_index=True, width="stretch", height=420)
    st.caption("数据来源: akshare 同步的官方报表科目 (与财报原件同源); 金额单位元。")


def _render_fullscreen(repo, opts: dict) -> None:
    """全屏预览: 仅退出按钮 + 大 PDF; 筛选/选择沿用 session 值."""
    code = st.session_state.get("fr_code") or next(iter(opts))
    shown = _apply_filters(repo.filings_list(code))
    top_l, top_r = st.columns([5, 1])
    with top_r:
        if st.button("✕ 退出全屏", key="fr_full_exit", width="stretch"):
            st.session_state["fr_full"] = False
            st.rerun()
    if not shown:
        with top_l:
            st.caption("当前筛选下无公告 → 退出全屏调整筛选")
        return
    pick = min(max(st.session_state.get("fr_pick", 0), 0), len(shown) - 1)
    filing = shown[pick]
    with top_l:
        st.caption(f"{filing['title']} · 披露日 {filing['announce_date']} · 全屏预览")
    data = _cached_bytes(filing)
    if data is None:
        st.info("未缓存 → 退出全屏点「获取原件」下载后即可全屏预览")
        return
    st.markdown(_FULL_CSS, unsafe_allow_html=True)
    st.pdf(data, height=1500, key="fr_pdf_full")


def render() -> None:
    st.title("📑 财报原件")
    repo = get_repo()
    opts = company_options(repo)
    if not opts:
        st.info("关注清单为空 → 先到「数据管理」添加公司并同步")
        st.stop()

    if st.session_state.get("fr_full"):
        _render_fullscreen(repo, opts)
        return

    c1, c2, c3, c4 = st.columns([2, 1, 1, 2])
    code = c1.selectbox("公司", list(opts), format_func=lambda c: opts[c], key="fr_code")
    filings = repo.filings_list(code)
    if not filings:
        st.info("暂无财报清单 → 运行 `bizlens sync` (或「数据管理」页一键同步) 抓取巨潮资讯公告")
        st.stop()

    res = st.session_state.get("fr_batch_result")
    if res:
        if res["failures"]:
            st.warning(
                f"批量下载: 新下载 {res['ok']} · 已缓存跳过 {res['skipped']} · "
                f"失败 {len(res['failures'])} (下方重新勾选失败项即可重试)"
            )
            for title, err in res["failures"]:
                st.caption(f"❌ {title}: {err}")
        else:
            st.success(f"批量下载完成: 新下载 {res['ok']} · 已缓存跳过 {res['skipped']}")

    types = [t for t in REPORT_TYPE_LABELS if any(f["report_type"] == t for f in filings)]
    type_labels = {"all": "全部类型"} | {t: REPORT_TYPE_LABELS[t] for t in types}
    sel_type = c2.selectbox("类型", list(type_labels), format_func=lambda t: type_labels[t], key="fr_type")
    years = sorted({f["period"][:4] for f in filings}, reverse=True)
    year_opts = ["全部年份"] + years
    sel_year = c3.selectbox("年份", year_opts, key="fr_year")
    search = c4.text_input("搜索 (标题/报告期)", key="fr_search", placeholder="如 2023 / 年度报告").strip().lower()

    shown = _apply_filters(filings)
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
    st.dataframe(df, width="stretch", hide_index=True)

    with st.expander("📦 批量获取原件 (下载并缓存, 已缓存自动跳过)"):
        batch_idx = st.multiselect(
            "选择报告 (可多选)", list(range(len(shown))),
            format_func=lambda i: _pick_label(shown, i), key="fr_batch",
        )
        if st.button("📥 批量获取选中", key="fr_batch_btn", width="stretch") and batch_idx:
            _batch_fetch(repo, [shown[i] for i in batch_idx])

    pick_label = st.selectbox(
        "选择报告 (预览/下载)", list(range(len(shown))),
        format_func=lambda i: _pick_label(shown, i), key="fr_pick",
    )
    filing = shown[pick_label]
    data = _cached_bytes(filing)

    c1, c2, c3, c4 = st.columns([1, 1, 1.6, 0.9])
    if data is None:
        if c1.button("📥 获取原件 (下载并缓存)", key="fr_fetch", width="stretch"):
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
            mime="application/pdf", key="fr_dl", width="stretch",
        )
        if c2.button("🗑 清除缓存", key="fr_uncache", width="stretch"):
            path = load_settings().data_dir / filing["local_path"]
            path.unlink(missing_ok=True)
            repo.filing_mark_downloaded(filing["code"], filing["announcement_id"], None, None)
            st.rerun()
        if c4.button("⛶ 全屏", key="fr_full_btn", width="stretch", help="隐藏侧边栏/顶栏, 放大预览"):
            st.session_state["fr_full"] = True
            st.rerun()
    c3.link_button("🔗 巨潮原文页", filing["detail_url"], width="stretch")

    if data is not None:
        st.caption(f"{filing['title']} · 披露日 {filing['announce_date']} · 本地缓存离线可看")
        # st.pdf (streamlit-pdf, 要求 streamlit>=1.51): 组件内 PDF.js 渲染.
        # 旧 data: iframe 方案在 Chrome sandboxed iframe 中被禁, 已移除 (OPEN-4).
        # v1.12.2: 默认高度 800→1000; 右上「⛶ 全屏」进全屏模式 (height=1500).
        st.pdf(data, height=1000, key="fr_pdf")
        _statements_quick_view(repo, code, filing["period"])
    else:
        st.caption("未缓存: 点「获取原件」下载后即可内嵌预览; 或直接打开巨潮原文页在线查看")