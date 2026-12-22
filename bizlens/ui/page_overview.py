"""页面 0: 总览 (v1.15.0 市场温度计 + σ 信号主表): 关注清单全局态势.

顶部: 全 A 市场市盈率图 (巨潮行业市盈率聚合加权静态 PE, 可选剔除银行, 均值/±1σ 参考线);
下方: 可排序/可搜索的估值信号主表 + 行内「去分析」深链 (?goto=code).
v1.15.0 高低估信号改标准差口径: σ偏离 = (当前 − 全历史均值) / 标准差,
低于 −1σ 判低位, 高于 +1σ 判高位 (与工作台估值图参考线一致); 分位列移除.
负 PE/PB 无估值意义 → 剔除; 统计基于全历史交易日.
信号列用文字 低位/中位/高位 (色彩配给制, 不用红绿轰炸).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from bizlens.series.access import get_series
from bizlens.ui.common import get_repo

_SIGMA_K = 1.0
_FAIL_WINDOW_DAYS = 7


def _valuation_snapshot(repo, code: str) -> dict:
    """当前 PE/PB/股息率 + 全历史 σ 偏离 (负 PE/PB 无估值意义 → None).

    σ偏离 = (当前 − 均值) / 标准差; 单点序列 σ=0 → 偏离记 0 (中位).
    """
    out: dict = {}
    for key, name in (("pe", "pe_ttm"), ("pb", "pb")):
        s = get_series(repo, code, "quotes", name, freq="D").dropna()
        s = s[s > 0]
        if s.empty:
            out[key] = (None, None)
        else:
            cur = float(s.iloc[-1])
            sd = float(s.std()) if len(s) > 1 else 0.0
            z = (cur - float(s.mean())) / sd if sd > 0 else 0.0
            out[key] = (cur, z)
    dv = get_series(repo, code, "quotes", "dv_ratio", freq="D").dropna()
    out["dv"] = float(dv.iloc[-1]) if not dv.empty else None
    return out


def _signal_word(z: float | None) -> str:
    if z is None:
        return "—"
    if z < -_SIGMA_K:
        return "低位"
    if z > _SIGMA_K:
        return "高位"
    return "中位"


def _signal_frame(snaps: dict[str, dict], names: dict[str, str],
                  asof: dict[str, str]) -> pd.DataFrame:
    """信号主表: 默认 PE σ偏离升序 (越低越便宜), 无数据者排最后."""
    rows = []
    for code, snap in snaps.items():
        rows.append({
            "公司": f"{code} {names.get(code, '')}".strip(),
            "PE(TTM)": snap["pe"][0],
            "PEσ偏离": snap["pe"][1],
            "信号": _signal_word(snap["pe"][1]),
            "PB": snap["pb"][0],
            "PBσ偏离": snap["pb"][1],
            "股息率TTM": snap["dv"],
            "行情至": asof.get(code) or "—",
            "操作": f"?goto={code}",
            "_sort": snap["pe"][1] if snap["pe"][1] is not None else 101.0,
        })
    return pd.DataFrame(rows).sort_values("_sort").drop(columns="_sort")


def _run_market_sync(repo) -> None:
    """市场 PE 单独同步 (首次月采样回填约 1-2 分钟, 此后每日增量秒级)."""
    from bizlens.cli.main import get_source
    from bizlens.config import load_settings
    from bizlens.pipeline import sync_market_pe

    source = get_source(load_settings())
    with st.status("同步全 A 市场市盈率…", expanded=True) as status:
        try:
            added, updated = sync_market_pe(repo, source, progress=lambda m: st.write(m))
            status.update(label=f"市场PE同步完成: 新增 {added}, 更新 {updated}", state="complete")
        except Exception as exc:  # noqa: BLE001
            status.update(label=f"市场PE同步失败: {str(exc)[:100]}", state="error")


def _market_pe_section(repo) -> None:
    """全 A 市场市盈率 (v1.15.0): 加权静态 PE + 剔除银行开关 + 均值/±1σ 线."""
    from bizlens.charts.modules import market_pe_figure

    st.markdown("#### 🌡️ 全 A 市场市盈率")
    rows = repo.market_pe_rows()
    c1, c2 = st.columns([3, 1])
    ex_bank = c1.toggle(
        "剔除银行", key="ov_ex_bank",
        help="剔除货币金融服务 (J66, 全部上市银行); 银行低估值拉低全市场加权 PE, 剔除后显著抬升",
    )
    if c2.button(
        "🔄 更新市场数据" if rows else "🔄 同步市场数据",
        key="ov_sync_market", width="stretch",
    ):
        _run_market_sync(repo)
        st.rerun()
    if not rows:
        st.info("暂无市场市盈率数据 → 点「同步市场数据」回填 (首次自 2023-06 月采样, 约 1-2 分钟)")
        return
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date").sort_index()
    try:
        fig = market_pe_figure(df, exclude_bank=ex_bank)
    except ValueError as exc:
        st.warning(str(exc))
        return
    st.plotly_chart(fig, width="stretch", key=f"ov_market_fig_{int(ex_bank)}")
    st.caption(
        "数据源: 巨潮行业市盈率聚合 (加权静态PE = Σ总市值 ÷ Σ净利润, 剔除亏损股) · "
        "剔除银行 = 排除货币金融服务(J66) · 历史月采样 + 每日增量 · "
        f"数据至 {df.index.max():%Y-%m-%d} · 均值/±1σ 基于库内全历史"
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

    if sync_all:
        from bizlens.ui.page_data import _run_sync

        _run_sync(repo, codes, with_market=True)

    names = {c: (repo.stock_get(c).name if repo.stock_get(c) else "") for c in codes}
    snaps = {c: _valuation_snapshot(repo, c) for c in codes}

    # 低/高位计数并入状态行 (σ 口径: < −1σ 低位, > +1σ 高位)
    pe_zs = [s["pe"][1] for s in snaps.values()]
    n_low = sum(z is not None and z < -_SIGMA_K for z in pe_zs)
    n_high = sum(z is not None and z > _SIGMA_K for z in pe_zs)
    cutoff = datetime.now() - timedelta(days=_FAIL_WINDOW_DAYS)
    n_fail = sum(
        log.status == "failed" and log.created_at >= cutoff
        for log in repo.fetch_log_recent(200)
    )
    status = (
        f"关注清单 {len(codes)} 家 · 行情数据至 {latest or '—'} · "
        f"低位 {n_low} / 高位 {n_high}"
    )
    if n_fail:
        status += f" · ⚠️ 近7天同步失败 {n_fail} (见下方日志)"
    st.caption(status + " · 点表内「去分析 →」直达工作台")

    _market_pe_section(repo)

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
                "PEσ偏离": st.column_config.NumberColumn(
                    format="%.2f", help="(当前 − 全历史均值) ÷ 标准差, 剔除负值; < −1 低位, > +1 高位",
                ),
                "PBσ偏离": st.column_config.NumberColumn(
                    format="%.2f", help="(当前 − 全历史均值) ÷ 标准差, 剔除负值",
                ),
                "股息率TTM": st.column_config.NumberColumn(format="%.2f%%"),
                "操作": st.column_config.LinkColumn(
                    "操作", display_text="去分析 →",
                    help="跳转分析工作台并预选该公司",
                ),
            },
        )
        st.caption(
            "默认按 PE σ偏离升序 (越低越便宜), 表头可点击重排; "
            "σ偏离 = (当前 − 全历史均值) ÷ 标准差, 剔除负值; "
            "低于 −1σ 判低位, 高于 +1σ 判高位。低位 ≠ 买入信号, 详见「估值备忘录」。"
        )
    with st.expander("最近同步日志"):
        _recent_sync_log(repo)