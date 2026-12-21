"""页面 0: 总览 (v1.12.1 信号主表): 关注清单全局态势.

KPI strip + 可排序/可搜索的估值信号主表 + 行内「去分析」深链 (?goto=code).
v1.12.1 移除公司卡片网格: 长标签在窄列被截断 (省略号), 且卡片墙不随公司数扩展.
分位口径与「估值备忘录 · 关注清单速览」一致: 全历史交易日, 剔除负值.
信号列用文字 低位/中位/高位 (色彩配给制, 不用红绿轰炸).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from bizlens.series.access import get_series
from bizlens.ui.common import get_repo

_LOW_PCT = 25.0
_HIGH_PCT = 75.0
_FAIL_WINDOW_DAYS = 7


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


def _signal_word(pct: float | None) -> str:
    if pct is None:
        return "—"
    if pct < _LOW_PCT:
        return "低位"
    if pct > _HIGH_PCT:
        return "高位"
    return "中位"


def _signal_frame(snaps: dict[str, dict], names: dict[str, str],
                  asof: dict[str, str]) -> pd.DataFrame:
    """信号主表: 默认 PE 分位升序 (越低越便宜), 无分位者排最后."""
    rows = []
    for code, snap in snaps.items():
        rows.append({
            "公司": f"{code} {names.get(code, '')}".strip(),
            "PE(TTM)": snap["pe"][0],
            "PE分位": snap["pe"][1],
            "信号": _signal_word(snap["pe"][1]),
            "PB": snap["pb"][0],
            "PB分位": snap["pb"][1],
            "股息率TTM": snap["dv"],
            "行情至": asof.get(code) or "—",
            "操作": f"?goto={code}",
            "_sort": snap["pe"][1] if snap["pe"][1] is not None else 101.0,
        })
    return pd.DataFrame(rows).sort_values("_sort").drop(columns="_sort")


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
            from bizlens.ui.navigation import request_nav

            request_nav("📦 数据管理")
        return

    summary = repo.summary()
    cov_map = {c["code"]: c for c in summary["companies"]}
    asof = {
        c: (cov_map[c]["quotes_coverage"][1] if cov_map.get(c) else None)
        for c in codes
    }
    latest = max((d for d in asof.values() if d), default=None)
    st.caption(
        f"关注清单 {len(codes)} 家 · 行情数据至 {latest or '—'} · "
        "点表内「去分析 →」直达工作台"
    )

    if sync_all:
        from bizlens.ui.page_data import _run_sync

        _run_sync(repo, codes)

    names = {c: (repo.stock_get(c).name if repo.stock_get(c) else "") for c in codes}
    snaps = {c: _valuation_snapshot(repo, c) for c in codes}

    # KPI strip: 全宽四列短标签, 一眼全局 (低/高位阈值与信号列一致)
    pe_pcts = [s["pe"][1] for s in snaps.values()]
    n_low = sum(p is not None and p < _LOW_PCT for p in pe_pcts)
    n_high = sum(p is not None and p > _HIGH_PCT for p in pe_pcts)
    cutoff = datetime.now() - timedelta(days=_FAIL_WINDOW_DAYS)
    n_fail = sum(
        log.status == "failed" and log.created_at >= cutoff
        for log in repo.fetch_log_recent(200)
    )
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("关注公司", len(codes))
    k2.metric("低位信号", n_low, help=f"PE 全历史分位 < {_LOW_PCT:.0f}%")
    k3.metric("高位信号", n_high, help=f"PE 全历史分位 > {_HIGH_PCT:.0f}%")
    k4.metric("同步失败(7天)", n_fail, help="近 7 天 fetch_log 中 failed 条数")

    query = st.text_input(
        "搜索公司/代码", key="ov_search", placeholder="输入代码或名称过滤主表",
        label_visibility="collapsed",
    )
    if query:
        q = query.strip().casefold()
        codes = [c for c in codes if q in c.casefold() or q in names[c].casefold()]

    if query and not codes:
        st.info("无匹配公司 → 清空搜索框显示全部")
    else:
        df = _signal_frame({c: snaps[c] for c in codes}, names, asof)
        st.dataframe(
            df, hide_index=True, width="stretch",
            column_config={
                "PE(TTM)": st.column_config.NumberColumn(format="%.2f"),
                "PB": st.column_config.NumberColumn(format="%.2f"),
                "PE分位": st.column_config.NumberColumn(format="%.0f%%"),
                "PB分位": st.column_config.NumberColumn(format="%.0f%%"),
                "股息率TTM": st.column_config.NumberColumn(format="%.2f%%"),
                "操作": st.column_config.LinkColumn(
                    "操作", display_text="去分析 →",
                    help="跳转分析工作台并预选该公司",
                ),
            },
        )
        st.caption(
            "默认按 PE 全历史分位升序 (越低越便宜), 表头可点击重排; "
            "分位 = 历史交易日中低于当前值的比例, 剔除负值。"
            "低分位 ≠ 买入信号, 详见「估值备忘录」。"
        )
    with st.expander("最近同步日志"):
        _recent_sync_log(repo)