"""页面 0: 总览 (v1.12, DESIGN.md 附录 5): 关注清单全局态势.

公司指标卡 (PE/PB/股息率 + 全历史分位徽章) + 深链跳工作台 + 一键同步全部.
分位口径与「估值备忘录 · 关注清单速览」一致: 全历史交易日, 剔除负值.
徽章用石色/炭黑深浅表达高低 (色彩配给制, 不用红绿轰炸).
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from bizlens.series.access import get_series
from bizlens.ui.common import get_repo
from bizlens.ui.navigation import request_nav

_CARDS_PER_ROW = 3  # md 三列网格


def _valuation_snapshot(repo, code: str) -> dict:
    """当前 PE/PB/股息率 + 全历史分位 (负 PE/PB 无估值意义 → None)."""
    out: dict = {}
    for key, name in (("pe", "pe_ttm"), ("pb", "pb")):
        s = get_series(repo, code, "quotes", name, freq="D").dropna()
        s = s[s > 0]
        if s.empty:
            out[key] = (None, None)
        else:
            cur = float(s.iloc[-1])
            out[key] = (cur, float((s < cur).mean() * 100.0))
    dv = get_series(repo, code, "quotes", "dv_ratio", freq="D").dropna()
    out["dv"] = float(dv.iloc[-1]) if not dv.empty else None
    return out


def _badge_html(pct: float | None) -> str:
    """估值分位徽章: 低分位=炭黑实心 (便宜信号), 高分位=石色描边, 中间=浅石."""
    if pct is None:
        return '<span class="bl-badge bl-badge-na">PE 分位 —</span>'
    if pct < 25:
        cls, word = "bl-badge-low", "低位"
    elif pct > 75:
        cls, word = "bl-badge-high", "高位"
    else:
        cls, word = "bl-badge-mid", "中位"
    return f'<span class="bl-badge {cls}">PE 全历史分位 {pct:.0f}% · {word}</span>'


def _fmt(v: float | None, suffix: str = "") -> str:
    return f"{v:.2f}{suffix}" if v is not None else "—"


def _company_card(repo, code: str, snap: dict) -> None:
    stock = repo.stock_get(code)
    name = stock.name if stock and stock.name else code
    with st.container(border=True):
        st.markdown(
            f"**{name}** <span class='bl-muted'>{code}</span>",
            unsafe_allow_html=True,
        )
        c1, c2, c3 = st.columns(3)
        c1.metric("PE(TTM)", _fmt(snap["pe"][0]))
        c2.metric("PB", _fmt(snap["pb"][0]))
        c3.metric("股息率TTM", _fmt(snap["dv"], "%"))
        st.markdown(_badge_html(snap["pe"][1]), unsafe_allow_html=True)
        pb_pct = snap["pb"][1]
        if pb_pct is not None:
            st.caption(f"PB 全历史分位 {pb_pct:.0f}%")
        if st.button("去分析 →", key=f"ov_goto_{code}", width="stretch"):
            st.session_state["ws_code"] = code  # 深链: 工作台公司预选
            request_nav("📈 分析工作台")


def _signal_table(snaps: dict[str, dict], names: dict[str, str]) -> None:
    rows = []
    for code, snap in snaps.items():
        rows.append({
            "公司": f"{code} {names.get(code, '')}".strip(),
            "PE(TTM)": _fmt(snap["pe"][0]),
            "PE分位": f"{snap['pe'][1]:.0f}%" if snap["pe"][1] is not None else "—",
            "PB": _fmt(snap["pb"][0]),
            "PB分位": f"{snap['pb'][1]:.0f}%" if snap["pb"][1] is not None else "—",
            "股息率TTM": _fmt(snap["dv"], "%"),
            "_sort": snap["pe"][1] if snap["pe"][1] is not None else 101.0,
        })
    df = pd.DataFrame(rows).sort_values("_sort").drop(columns="_sort")
    st.dataframe(df, hide_index=True, width="stretch")
    st.caption(
        "按 PE 全历史分位升序 (越低越便宜); 分位 = 历史交易日中低于当前值的比例, 剔除负值。"
        "低分位 ≠ 买入信号, 详见「估值备忘录」。"
    )


def _recent_sync_log(repo) -> None:
    logs = repo.fetch_log_recent(10)
    if not logs:
        st.caption("暂无同步记录")
        return
    df = pd.DataFrame([
        {
            "时间": f"{log.created_at:%Y-%m-%d %H:%M}",
            "公司": log.code,
            "类型": log.data_type,
            "状态": "✅" if log.status == "success" else "❌",
            "新增": log.rows_added,
            "更新": log.rows_updated,
        }
        for log in logs
    ])
    st.dataframe(df, hide_index=True, width="stretch")


def render() -> None:
    repo = get_repo()
    codes = repo.watchlist_list()

    head_l, head_r = st.columns([4, 1])
    with head_l:
        st.title("🏠 总览")
    with head_r:
        sync_all = st.button("🔄 同步全部", type="primary", key="ov_sync_all", width="stretch")

    if not codes:
        st.info("关注清单为空 → 先到「数据管理」添加公司并同步")
        if st.button("📦 去数据管理", key="ov_goto_data"):
            request_nav("📦 数据管理")
        return

    summary = repo.summary()
    cov_map = {c["code"]: c for c in summary["companies"]}
    latest = max(
        (cov_map[c]["quotes_coverage"][1] for c in codes
         if cov_map.get(c) and cov_map[c]["quotes_coverage"][1]),
        default=None,
    )
    st.caption(
        f"关注清单 {len(codes)} 家 · 行情数据至 {latest or '—'} · "
        "点公司卡「去分析」直达工作台"
    )

    if sync_all:
        from bizlens.ui.page_data import _run_sync

        _run_sync(repo, codes)

    names = {c: (repo.stock_get(c).name if repo.stock_get(c) else "") for c in codes}
    snaps = {c: _valuation_snapshot(repo, c) for c in codes}

    for row_start in range(0, len(codes), _CARDS_PER_ROW):
        cols = st.columns(_CARDS_PER_ROW)
        for col, code in zip(cols, codes[row_start:row_start + _CARDS_PER_ROW]):
            with col:
                _company_card(repo, code, snaps[code])

    st.subheader("估值信号")
    _signal_table(snaps, names)
    with st.expander("最近同步日志"):
        _recent_sync_log(repo)