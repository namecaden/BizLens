"""特殊图表模块 (无法用纯序列配置表达的内置预设)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from sqlalchemy import select

from bizlens.charts.theme import CANVAS, TEMPLATE_NAME
from bizlens.series.access import _quotes_series, apply_exclude, financial_series, get_series
from bizlens.storage.models import BusinessSegment
from bizlens.storage.repository import Repository


def _pe_hline(fig: go.Figure, level: float, color: str, dash: str, label: str, yref: str = "y2") -> None:
    """在估值轴上画水平参考线 + 标注.

    注意: add_hline 不支持 secondary_y, 必须用 add_shape 显式指定 yref
    (双轴图 "y2" = 右轴估值线; 单轴图 "y"), 否则线会画到错误的轴上.
    """
    fig.add_shape(
        type="line", xref="paper", x0=0, x1=1, yref=yref, y0=level, y1=level,
        line=dict(color=color, width=1, dash=dash), opacity=0.6,
    )
    fig.add_annotation(
        xref="paper", x=1, xanchor="right", yref=yref, y=level,
        text=label, showarrow=False, font=dict(size=10, color=color),
        bgcolor="rgba(255,255,255,0.7)",
    )


def _report_deadline(p: pd.Timestamp) -> pd.Timestamp:
    """报告期法定披露截止日 (point-in-time 可用日): Q1→4/30, 中报→8/31, Q3→10/31, 年报→次年4/30."""
    if p.month == 3:
        return pd.Timestamp(p.year, 4, 30)
    if p.month == 6:
        return pd.Timestamp(p.year, 8, 31)
    if p.month == 9:
        return pd.Timestamp(p.year, 10, 31)
    return pd.Timestamp(p.year + 1, 4, 30)


def ps_ttm_series(repo: Repository, code: str) -> pd.Series:
    """日频 PS(TTM) = 总市值 / TTM 营业收入 (point-in-time, 无未来函数).

    TTM 营收 = 本期累计 + 上年年报 - 上年同期累计 (Q4 即年报), 复用 transforms.to_ttm.
    报告期按法定披露截止日才视为可用: Q1→4/30, 中报→8/31, Q3→10/31, 年报→次年4/30.
    """
    from bizlens.series.transforms import to_ttm

    rev = financial_series(repo, code, "income", "OPERATE_INCOME")
    ttm = to_ttm(rev).dropna().to_dict()

    # 按报告期顺序写入: 同一截止日 (年报与 Q1 均为 4/30) 以更新的 Q1 为准
    avail = pd.Series({_report_deadline(p): v for p, v in sorted(ttm.items())}).sort_index()
    avail = avail[avail > 0]
    mv = _quotes_series(repo, code, "total_mv")
    if avail.empty or mv.empty:
        return pd.Series(dtype=float, name="ps_ttm")
    ttm_daily = avail.reindex(avail.index.union(mv.index)).ffill().reindex(mv.index)
    ps = mv / ttm_daily
    ps.name = "ps_ttm"
    return ps


BAND_KEYS = ("p25", "p50", "p75", "mean", "sigma_up", "sigma_dn")
_BAND_LABELS = {
    "p25": "25分位", "p50": "50分位", "p75": "75分位",
    "mean": "均值", "sigma_up": "均值+1σ", "sigma_dn": "均值-1σ",
}
# UI-4 v2: 参考线按组勾选 (勾一组 → 整组全部显示), 组内单条不再单独暴露
BAND_GROUPS = {
    "quantile": ("p25", "p50", "p75"),
    "sigma": ("mean", "sigma_up", "sigma_dn"),
}
_BAND_GROUP_LABELS = {
    "quantile": "分位线 (25/50/75分位)",
    "sigma": "方差线 (均值 ±1σ)",
}
_LEGACY_BANDS = {
    "both": dict.fromkeys(BAND_KEYS, True),
    "quantile": {"p25": True, "p50": True, "p75": True, "mean": False, "sigma_up": False, "sigma_dn": False},
    "sigma": {"p25": False, "p50": False, "p75": False, "mean": True, "sigma_up": True, "sigma_dn": True},
}


def normalize_bands(value) -> dict:
    """UI-4: bands 兼容旧字符串 (both/quantile/sigma) 与新布尔字典, 读时归一化."""
    if isinstance(value, dict):
        return {k: bool(value.get(k, False)) for k in BAND_KEYS}
    return dict(_LEGACY_BANDS.get(value, _LEGACY_BANDS["both"]))


def _bands_label(bands: dict) -> str:
    on = {k for k, v in bands.items() if v}
    if on == set(BAND_KEYS):
        return "分位带+均值±1σ"
    if on == {"p25", "p50", "p75"}:
        return "分位带"
    if on == {"mean", "sigma_up", "sigma_dn"}:
        return "均值±1σ"
    if not on:
        return "无参考线"
    return "自定义参考线"


def _valuation_bands(
    fig: go.Figure, valid: pd.Series, config: dict, precision: int = 1, yref: str = "y2",
) -> dict:
    """估值参考线 (PE/PS/PB 共用): bands 布尔字典任意组合.

    统计基于传入的 valid 序列 (调用方需已应用屏蔽/范围), 也就是图上实际显示的时间段;
    yref 指定估值轴 (双轴 y2 / 单轴 y).
    """
    bands = normalize_bands(config.get("bands", "both"))
    if not valid.empty:
        for key, q, color in [("p25", 0.25, "green"), ("p50", 0.5, "orange"), ("p75", 0.75, "red")]:
            if bands[key]:
                level = float(valid.quantile(q))
                _pe_hline(fig, level, color, "dash", f"{int(q * 100)}分位 {level:.{precision}f}", yref)
        if bands["mean"] or bands["sigma_up"] or bands["sigma_dn"]:
            mu, sd = float(valid.mean()), float(valid.std())
            if bands["mean"]:
                _pe_hline(fig, mu, "gray", "dot", f"均值 {mu:.{precision}f}", yref)
            if bands["sigma_up"]:
                _pe_hline(fig, mu + sd, "red", "dashdot", f"+1σ {mu + sd:.{precision}f} (高估)", yref)
            if bands["sigma_dn"]:
                _pe_hline(fig, mu - sd, "green", "dashdot", f"-1σ {mu - sd:.{precision}f} (低估)", yref)
    return bands


def _valuation_figure(
    main: pd.Series, main_label: str, config: dict,
    close: pd.Series | None, extra: tuple[pd.Series, str] | None,
    title: str, precision: int,
) -> go.Figure:
    """估值图通用骨架 (UI-1/2): 默认单轴单序列 + 参考线; show_price/show_static 可选叠加.

    main: 估值线 (PE_TTM/PS_TTM/PB); extra: 可选第二估值线 (PE静).
    """
    from plotly.subplots import make_subplots

    dual = close is not None or extra is not None
    if dual:
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        if close is not None:
            fig.add_trace(go.Scatter(x=close.index, y=close.values, name="收盘价", mode="lines"), secondary_y=False)
        fig.add_trace(go.Scatter(x=main.index, y=main.values, name=main_label, mode="lines"), secondary_y=True)
        if extra is not None:
            s, label = extra
            fig.add_trace(go.Scatter(x=s.index, y=s.values, name=label, mode="lines", line=dict(dash="dot")), secondary_y=True)
        yref = "y2"
    else:
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=main.index, y=main.values, name=main_label, mode="lines"))
        yref = "y"

    bands = _valuation_bands(fig, main.dropna(), config, precision=precision, yref=yref)
    fig.update_layout(
        title=config.get("title") or f"{title} · {_bands_label(bands)}",
        template=TEMPLATE_NAME, hovermode="x unified", height=420,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    if dual:
        fig.update_yaxes(title_text="收盘价", secondary_y=False)
        fig.update_yaxes(title_text=main_label, secondary_y=True)
    else:
        fig.update_yaxes(title_text=main_label)
    return fig


def pe_valuation(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """PE 估值分析 (UI-1): 默认单轴单序列 PE(TTM) + 参考线.

    config 选项:
    - show_price / show_static: 可选叠加收盘价 / PE静 (默认关, 开启后恢复双轴)
    - bands: 布尔字典任意组合 (兼容旧 both/quantile/sigma 字符串)
    参考线统计基于图表实际显示的时间段 (时间窗口由工作台顶部/子图配置决定).
    """
    pe_ttm = get_series(repo, code, "quotes", "pe_ttm", start, end, "D")
    excludes = config.get("exclude")
    pe_ttm = apply_exclude(pe_ttm, excludes)

    close = None
    if config.get("show_price", False):
        close = apply_exclude(get_series(repo, code, "quotes", "close", start, end, "D"), excludes)
    extra = None
    if config.get("show_static", False):
        pe = apply_exclude(get_series(repo, code, "quotes", "pe", start, end, "D"), excludes)
        extra = (pe, "PE(静)")
    return _valuation_figure(pe_ttm, "PE(TTM)", config, close, extra, f"{code} PE估值分析", precision=1)


def ps_valuation(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """PS 估值分析 (市销率, UI-2): 默认单轴单序列 PS(TTM) + 参考线.

    适用于利润波动大/亏损但营收稳定的公司 (如周期底部的比亚迪).
    PS(TTM) = 总市值 / TTM 营业收入, 自算 point-in-time (无未来函数).
    config 选项与 PE 估值一致: show_price / bands / exclude.
    """
    ps = ps_ttm_series(repo, code)
    if start is not None:
        ps = ps[ps.index >= start]
    if end is not None:
        ps = ps[ps.index <= end]
    excludes = config.get("exclude")
    ps = apply_exclude(ps, excludes)
    if ps.dropna().empty:
        raise ValueError(f"{code} 无法计算 PS(TTM): 缺少总市值或营业收入数据")

    close = None
    if config.get("show_price", False):
        close = apply_exclude(get_series(repo, code, "quotes", "close", start, end, "D"), excludes)
    return _valuation_figure(ps, "PS(TTM)", config, close, None, f"{code} PS估值分析(市销率)", precision=2)


def pb_parent_series(repo: Repository, code: str) -> pd.Series:
    """日频 PB = 总市值 / (归母净资产 - 其他权益工具) (point-in-time, 无未来函数, UI-3).

    市场标准口径 (东财/Wind 一致): 扣除永续债/优先股等其他权益工具 (OTHER_EQUITY_TOOL),
    银行永续债规模大, 不扣除会显著低估 PB (招行实测 0.775 vs 市场 0.906).
    净资产为存量科目, 按法定披露截止日可用 (_report_deadline), 取最新已披露值;
    银行/保险/券商的主估值锚 (金融股 PE 易失真).
    """
    equity = financial_series(repo, code, "balance", "TOTAL_PARENT_EQUITY")
    other = financial_series(repo, code, "balance", "OTHER_EQUITY_TOOL")
    if not other.empty:
        equity = equity - other.reindex(equity.index).fillna(0.0)
    avail = pd.Series({
        _report_deadline(p): float(v)
        for p, v in equity.sort_index().items() if pd.notna(v)
    }).sort_index()
    avail = avail[avail > 0]
    mv = _quotes_series(repo, code, "total_mv")
    if avail.empty or mv.empty:
        return pd.Series(dtype=float, name="pb_parent")
    eq_daily = avail.reindex(avail.index.union(mv.index)).ffill().reindex(mv.index)
    pb = mv / eq_daily
    pb.name = "pb_parent"
    return pb


def pb_valuation(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """PB 估值分析 (市净率, UI-3): 默认单轴单序列 PB(归母) + 参考线.

    PB = 总市值 / (归母净资产 - 其他权益工具), point-in-time 自算; 金融/重资产行业主锚.
    config 选项与 PE/PS 估值一致: show_price / bands / exclude.
    """
    pb = pb_parent_series(repo, code)
    if start is not None:
        pb = pb[pb.index >= start]
    if end is not None:
        pb = pb[pb.index <= end]
    excludes = config.get("exclude")
    pb = apply_exclude(pb, excludes)
    if pb.dropna().empty:
        raise ValueError(f"{code} 无法计算 PB: 缺少总市值或归母净资产数据")

    close = None
    if config.get("show_price", False):
        close = apply_exclude(get_series(repo, code, "quotes", "close", start, end, "D"), excludes)
    return _valuation_figure(pb, "PB(归母)", config, close, None, f"{code} PB估值分析(市净率)", precision=2)


def segments_composition(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """主营构成: 分产品/行业营收占比堆叠柱 (top N + 其他)."""
    classify = config.get("classify_type", "按产品分类")
    top_n = int(config.get("top_n", 8))
    with repo._session_factory() as s:
        rows = s.execute(
            select(
                BusinessSegment.period,
                BusinessSegment.segment_name,
                BusinessSegment.revenue_ratio,
            ).where(
                BusinessSegment.code == code,
                BusinessSegment.classify_type == classify,
            )
        ).all()
    if not rows:
        raise ValueError(f"{code} 无主营构成数据 ({classify})")
    df = pd.DataFrame(rows, columns=["period", "segment", "ratio"])
    df["period"] = pd.to_datetime(df["period"])
    if start is not None:
        df = df[df.period >= start]
    if end is not None:
        df = df[df.period <= end]
    for r in config.get("exclude") or []:
        lo = pd.Timestamp(r["start"]) if r.get("start") else pd.Timestamp.min
        hi = pd.Timestamp(r["end"]) if r.get("end") else pd.Timestamp.max
        df = df[~((df.period >= lo) & (df.period <= hi))]
    if df.empty:
        raise ValueError(f"{code} 屏蔽后无主营构成数据 ({classify})")
    pivot = df.pivot_table(index="period", columns="segment", values="ratio", aggfunc="sum").fillna(0.0)
    pivot = pivot.sort_index()
    top = pivot.mean().sort_values(ascending=False).head(top_n).index.tolist()
    rest = [c for c in pivot.columns if c not in top]
    if rest:
        pivot["其他"] = pivot[rest].sum(axis=1)
        pivot = pivot[top + ["其他"]]
    else:
        pivot = pivot[top]

    fig = go.Figure()
    for seg in pivot.columns:
        fig.add_trace(go.Bar(
            x=pivot.index, y=pivot[seg].values * 100.0, name=seg,
            marker=dict(line=dict(color=CANVAS, width=0.5)),  # v1.12.3 段间白色发丝
            hovertemplate="%{x|%Y-%m-%d}<br>%{fullData.name}: %{y:.1f}%<extra></extra>",
        ))
    fig.update_layout(
        title=config.get("title") or f"{code} 主营构成 ({classify})",
        barmode="stack", template=TEMPLATE_NAME, height=420,
        yaxis_title="营收占比 %",
        # v1.12.3: 堆叠柱最多 9 段, unified 悬浮框堆满全部标签盖住图表 → closest 只显悬停段
        hovermode="closest",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


def multi_compare(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """多公司对比: 同一序列跨公司归一化 (起点=100)."""
    specs = config.get("series", [])
    if not specs:
        raise ValueError("多公司对比配置缺少 series")
    spec = specs[0]
    targets = codes if codes else repo.watchlist_list()
    if not targets:
        raise ValueError("关注清单为空, 无法对比")

    fig = go.Figure()
    for c in targets:
        s = get_series(repo, c, spec["category"], spec["name"], start, end,
                       spec.get("freq", "D"), transforms=spec.get("transforms"))
        s = apply_exclude(s, config.get("exclude"))
        s = s.dropna()
        if s.empty or s.iloc[0] == 0:
            continue
        norm = s / s.iloc[0] * 100.0
        stock = repo.stock_get(c)
        label = f"{c} {stock.name}" if stock and stock.name else c
        fig.add_trace(go.Scatter(x=norm.index, y=norm.values, name=label, mode="lines"))
    fig.update_layout(
        title=config.get("title") or f"{spec['name']} 多公司对比",
        template=TEMPLATE_NAME,
        # v1.12.3: 公司数多时 unified 悬浮框随序列数膨胀 → 退化为 closest
        hovermode="closest" if len(fig.data) > 6 else "x unified",
        height=420,
        yaxis_title="归一化 (起点=100)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


def structure_bar(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """FR-19 科目结构分析: 合并分组堆叠柱, hover 柱段显示成员科目.

    config 二选一:
    - mapping: 已保存方案名 (方案含 statement_type 与 groups)
    - groups + statement: 内联分组 (编辑器实时预览用, 未保存)
    支持 range / exclude (FR-17).
    """
    from bizlens.series.grouping import STATEMENT_LABELS, aggregate

    if "groups" in config:
        statement = config.get("statement", "balance")
        groups = config["groups"]
        source_label = "内联分组"
    else:
        mapping_name = config.get("mapping")
        if not mapping_name:
            raise ValueError("科目结构图缺少 mapping (方案名) 或 groups (内联分组)")
        m = repo.mapping_get(mapping_name)
        if m is None:
            raise ValueError(f"合并方案不存在: {mapping_name}")
        statement, groups = m["statement_type"], m["config"]["groups"]
        source_label = mapping_name

    df, _warnings = aggregate(repo, code, statement, groups)
    if df.empty:
        raise ValueError(f"{code} 在该方案下无数据可聚合 (科目均缺失?)")
    # 季频窗口语义: 报告期与窗口相交即保留 (与 get_series 一致)
    period_starts = df.index - pd.DateOffset(months=3) + pd.Timedelta(days=1)
    mask = pd.Series(True, index=df.index)
    if start is not None:
        mask &= df.index >= start
    if end is not None:
        mask &= period_starts <= end
    df = df[mask]
    for r in config.get("exclude") or []:
        lo = pd.Timestamp(r["start"]) if r.get("start") else pd.Timestamp.min
        hi = pd.Timestamp(r["end"]) if r.get("end") else pd.Timestamp.max
        df = df[~((df.index >= lo) & (df.index <= hi))]
    if df.empty:
        raise ValueError(f"{code} 范围/屏蔽后无科目结构数据")

    fig = go.Figure()
    for g in groups:
        name = g["name"]
        if name not in df.columns:
            continue
        members = "、".join(g["items"])
        fig.add_trace(go.Bar(
            x=df.index, y=df[name].values, name=name,
            marker=dict(line=dict(color=CANVAS, width=0.5)),  # v1.12.3 段间白色发丝
            customdata=[members] * len(df),
            hovertemplate="%{x|%Y-%m-%d}<br>%{fullData.name}: %{y:,.0f}<br>含: %{customdata}<extra></extra>",
        ))
    fig.update_layout(
        title=config.get("title") or f"{code} {STATEMENT_LABELS.get(statement, statement)}结构 · {source_label}",
        barmode="stack", template=TEMPLATE_NAME, height=420,
        yaxis_title="金额 (元)",
        # v1.12.3: 分组数不定, unified 悬浮框随组数膨胀盖住图表 → closest 只显悬停段
        hovermode="closest",
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


def _clip_range(s: pd.Series, start, end) -> pd.Series:
    if s.empty:  # 空序列索引可能是 RangeIndex, 与 Timestamp 比较会抛 TypeError
        return s
    if start is not None:
        s = s[s.index >= start]
    if end is not None:
        s = s[s.index <= end]
    return s


def valuation_trio(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """PE/PS/PB 三线走势 (v1.14.0 默认图1): 三行共享 X 轴子图, 各自独立参考线.

    参考线两组勾选框 (分位线/方差线), 缺省方差线 (均值±1σ);
    统计基于全局范围+屏蔽后各线实际显示区间. 三序列量纲不同 (PE~十/PS~个位/PB~1),
    不做归一化叠画, 分行保留绝对值与参考线语义.
    """
    from plotly.subplots import make_subplots

    excludes = config.get("exclude")
    pe = apply_exclude(get_series(repo, code, "quotes", "pe_ttm", start, end, "D"), excludes)
    ps = apply_exclude(_clip_range(ps_ttm_series(repo, code), start, end), excludes)
    pb = apply_exclude(_clip_range(pb_parent_series(repo, code), start, end), excludes)
    rows_data = [("PE(TTM)", pe, 1), ("PS(TTM)", ps, 2), ("PB(归母)", pb, 2)]
    if all(s.dropna().empty for _, s, _ in rows_data):
        raise ValueError(f"{code} 无估值数据 (PE/PS/PB 均缺), 请先同步")

    bands = normalize_bands(config.get("bands", "sigma"))
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.06,
        subplot_titles=("PE(TTM)", "PS(TTM)", "PB(归母)"),
    )
    for row, (label, s, prec) in enumerate(rows_data, start=1):
        if s.dropna().empty:
            continue
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=label, mode="lines"), row=row, col=1)
        yref = "y" if row == 1 else f"y{row}"
        _valuation_bands(fig, s.dropna(), {"bands": bands}, precision=prec, yref=yref)
        fig.update_yaxes(title_text=label, row=row, col=1)
    fig.update_layout(
        title=config.get("title") or f"{code} 估值三线走势 · {_bands_label(bands)}",
        template=TEMPLATE_NAME, hovermode="x unified", height=720,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


# ----------------------------------------------------------------------
# 现金流与负债 (v1.14.0 默认图3): 同类科目合并, 按报告期点选切换
# ----------------------------------------------------------------------
# 合并方案公司无关: 每个"槽位"给候选科目 (按序取第一个该公司有数据的),
# 避免 EM 汇总项与明细项双重计算 (NOTE_ACCOUNTS_PAYABLE vs ACCOUNTS_PAYABLE+NOTE_PAYABLE,
# TOTAL_OTHER_PAYABLE vs DIVIDEND_PAYABLE+INTEREST_PAYABLE+OTHER_PAYABLE).
_CF_FLOW_SLOTS = [
    ("经营现金流净额", [("NETCASH_OPERATE",)]),
    ("投资现金流净额", [("NETCASH_INVEST",)]),
    ("筹资现金流净额", [("NETCASH_FINANCE",)]),
]
_CF_STOCK_SLOTS = [("期末现金及等价物", [("END_CCE", "END_CASH")])]
_DEBT_SLOTS = [
    ("有息负债", [
        ("SHORT_LOAN",), ("LONG_LOAN",), ("BOND_PAYABLE",), ("LEASE_LIAB",),
        ("NONCURRENT_LIAB_1YEAR",),
        # 银行/非银金融: 向央行借款/拆入/同业存放/卖出回购/发行存单
        ("LOAN_PBC",), ("BORROW_FUND",), ("DEPOSIT_INTERBANK",),
        ("SELL_REPO_FINASSET",), ("CD_NOTE_PAYABLE",),
    ]),
    ("客户存款", [("ACCEPT_DEPOSIT",), ("IOFI_DEPOSIT",)]),
    ("经营负债", [
        ("NOTE_ACCOUNTS_PAYABLE", "ACCOUNTS_PAYABLE", "NOTE_PAYABLE"),
        ("ADVANCE_RECEIVABLES",), ("CONTRACT_LIAB",),
        ("STAFF_SALARY_PAYABLE",), ("TAX_PAYABLE",),
        ("TOTAL_OTHER_PAYABLE", "DIVIDEND_PAYABLE", "INTEREST_PAYABLE", "OTHER_PAYABLE"),
    ]),
    ("其他负债", [
        ("OTHER_CURRENT_LIAB", "CURRENT_LIAB_OTHER"),
        ("OTHER_NONCURRENT_LIAB", "NONCURRENT_LIAB_OTHER"),
        ("DEFER_INCOME",), ("DEFER_TAX_LIAB",), ("PREDICT_LIAB",),
        ("LONG_PAYABLE",), ("OTHER_LIAB", "LIAB_OTHER"),
    ]),
]


def _resolve_slots(repo: Repository, code: str, statement: str, slots: list) -> list[dict]:
    """槽位 → 实际分组: 每槽取首个有数据候选; 经营负债的汇总/明细互斥展开.

    候选元组含多个科目时: 若为首个汇总项 (NOTE_ACCOUNTS_PAYABLE/TOTAL_OTHER_PAYABLE)
    且有数据 → 仅取汇总项; 否则取其余全部有数据明细项 (防双重计算).
    """
    groups: list[dict] = []
    for name, slot_list in slots:
        items: list[str] = []
        for alts in slot_list:
            avail = [
                it for it in alts
                if not financial_series(repo, code, statement, it).dropna().empty
            ]
            if not avail:
                continue
            if len(alts) > 1 and alts[0] in ("NOTE_ACCOUNTS_PAYABLE", "TOTAL_OTHER_PAYABLE"):
                if alts[0] in avail:
                    items.append(alts[0])  # 汇总项有数据 → 仅取汇总, 不再加明细
                else:
                    items.extend(avail)  # 无汇总 → 全部有数据明细
            else:
                items.append(avail[0])
        if items:
            groups.append({"name": name, "items": items})
    return groups


def cashflow_debt(
    repo: Repository,
    code: str,
    config: dict,
    start: pd.Timestamp | None,
    end: pd.Timestamp | None,
    codes: list[str] | None = None,
) -> go.Figure:
    """现金流与负债 (单季净额/期末余额), 同类科目自动合并, config['period'] 点选季度.

    口径: 三大现金流净额 = 单季 (本期累计-上期累计, Q1 即本期);
    期末现金/负债 = 期末时点值. 金融企业自动适配 (客户存款/同业负债入组).
    """
    from plotly.subplots import make_subplots

    from bizlens.charts.theme import COLORWAY
    from bizlens.series.grouping import aggregate, item_label
    from bizlens.series.transforms import to_single_q

    cf_groups = _resolve_slots(repo, code, "cashflow", _CF_FLOW_SLOTS + _CF_STOCK_SLOTS)
    debt_groups = _resolve_slots(repo, code, "balance", _DEBT_SLOTS)
    if not cf_groups and not debt_groups:
        raise ValueError(f"{code} 无现金流/负债科目数据, 请先同步")

    df_cf, _ = aggregate(repo, code, "cashflow", cf_groups) if cf_groups else (pd.DataFrame(), [])
    df_debt, _ = aggregate(repo, code, "balance", debt_groups) if debt_groups else (pd.DataFrame(), [])
    flow_names = {n for n, _ in _CF_FLOW_SLOTS}
    for col in df_cf.columns:
        if col in flow_names:
            df_cf[col] = to_single_q(df_cf[col])

    periods = sorted(set(df_cf.index) | set(df_debt.index), reverse=True)
    if start is not None:
        periods = [p for p in periods if p >= start]
    if end is not None:
        periods = [p for p in periods if p <= end]
    if not periods:
        raise ValueError(f"{code} 全局范围内无财报季度数据")
    period = pd.Timestamp(config["period"]) if config.get("period") else periods[0]
    if period not in periods:
        period = periods[0]

    members = {g["name"]: "、".join(item_label(it) for it in g["items"])
               for g in cf_groups + debt_groups}
    fig = make_subplots(
        rows=1, cols=2, horizontal_spacing=0.14,
        subplot_titles=("现金流 (单季净额 · 期末现金)", "负债 (期末余额)"),
    )
    for col, (df, groups) in enumerate(((df_cf, cf_groups), (df_debt, debt_groups)), start=1):
        if df.empty or period not in df.index:
            continue
        row = df.loc[period].dropna()
        row = row[[g["name"] for g in groups if g["name"] in row.index]]
        if row.empty:
            continue
        names = list(row.index)
        fig.add_trace(go.Bar(
            x=row.values / 1e8, y=names, orientation="h",
            marker=dict(
                color=[COLORWAY[i % len(COLORWAY)] for i in range(len(names))],
                line=dict(color=CANVAS, width=0.5),
            ),
            customdata=[members.get(n, "") for n in names],
            hovertemplate="%{y}: %{x:,.2f} 亿元<br>含: %{customdata}<extra></extra>",
            showlegend=False,
        ), row=1, col=col)
    if not fig.data:
        raise ValueError(f"{code} {period.date()} 无可绘现金流/负债数据")
    fig.update_layout(
        title=config.get("title") or f"{code} 现金流与负债 · {period.date()}",
        template=TEMPLATE_NAME, hovermode="closest", height=420,
        margin=dict(l=140, r=40, t=80, b=40),
    )
    fig.update_xaxes(title_text="亿元", zeroline=True)
    return fig


MODULE_BUILDERS = {
    "pe_valuation": pe_valuation,
    "ps_valuation": ps_valuation,
    "pb_valuation": pb_valuation,
    "segments_composition": segments_composition,
    "multi_compare": multi_compare,
    "structure_bar": structure_bar,
    "valuation_trio": valuation_trio,
    "cashflow_debt": cashflow_debt,
}