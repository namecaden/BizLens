"""页面 2: 四图工作台 (FR-14/15/16).

2×2 最多 4 张图; 全局公司/范围联动 (一键换公司);
模板加载 / 自由叠图配置 / 保存模板 / 工作台布局保存与恢复.
"""

from __future__ import annotations

import copy
import datetime

import pandas as pd
import streamlit as st

from bizlens.charts import build_figure
from bizlens.core.statistics import describe
from bizlens.series.access import apply_exclude, get_series, list_series, resolve_range
from bizlens.ui.common import (
    company_has_data,
    company_options,
    get_repo,
    setup_metrics,
    valuation_hint,
)

_FREQ_LABELS = {"D": "日", "W-FRI": "周(周五)", "M": "月", "Q": "季"}
_AXIS_LABELS = {"left": "左轴", "right": "右轴"}
_STYLE_LABELS = {"line": "线", "bar": "柱", "area": "面积"}
_CATEGORY_LABELS = {"quotes": "行情估值", "financial": "财务科目", "metric": "计算指标", "segment": "主营构成", "group": "合并科目"}
_QUOTE_LABELS = {
    "close": "收盘价", "pe": "PE(静)", "pe_ttm": "PE(TTM)", "pb": "PB",
    "dv_ratio": "股息率TTM(%)", "total_mv": "总市值",
    "open": "开盘价", "high": "最高价", "low": "最低价",
    "volume": "成交量(手)", "amount": "成交额(元)", "turnover_rate": "换手率(%)",
}
_MAX_SLOTS = 4
_CURRENT_COMPANY = "(当前公司)"
DEFAULT_SPAN_YEARS = 8  # 顶部默认时间跨度 (所有图默认 8 年)
# 子图时间窗口: 未设置(跟随顶部) / 相对滚动窗口 / 全历史 / 自定义起止
_TIME_WINDOW_LABELS = {
    "inherit": "跟随顶部", "1y": "近1年", "3y": "近3年", "5y": "近5年", "8y": "近8年",
    "all": "全历史", "custom": "自定义",
}


def _default_span() -> tuple[datetime.date, datetime.date]:
    """顶部默认时间范围: 今天往前 8 年 ~ 今天."""
    end = pd.Timestamp.today().normalize()
    return (end - pd.DateOffset(years=DEFAULT_SPAN_YEARS)).date(), end.date()


def _resolve_slot_range(config: dict, start, end):
    """子图生效时间范围: 子图配置优先; 未设置 → 使用顶部(全局)范围."""
    mode = config.get("time_window") or "inherit"
    if mode in ("inherit", "custom", "all", "1y", "3y", "5y", "8y"):
        if mode == "inherit":
            return start, end
        if mode == "custom":
            s = pd.Timestamp(config["time_start"]) if config.get("time_start") else start
            e = pd.Timestamp(config["time_end"]) if config.get("time_end") else end
            return s, e
        return resolve_range(mode)
    return start, end
# FEAT-1 变换链选项: 口径类 (仅财务类序列) + 形态类 (任意序列)
_CALIBER_TRANSFORMS = ["ttm", "single_q", "yoy", "qoq"]
_SHAPE_TRANSFORMS = ["ma:4", "ma:8", "ewm:4", "normalize", "log", "diff", "cumsum", "winsorize"]


def _slots() -> list:
    if "ws_slots" not in st.session_state:
        st.session_state.ws_slots = [None] * _MAX_SLOTS
    return st.session_state.ws_slots


def _epochs() -> list:
    if "ws_epochs" not in st.session_state:
        st.session_state.ws_epochs = [0] * _MAX_SLOTS
    return st.session_state.ws_epochs


def _k(i: int, suffix: str) -> str:
    """UI-7: 槽位内 widget key 带 epoch, 换模板/关闭后旧状态天然失效."""
    return f"ws_{i}_e{_epochs()[i]}_{suffix}"


def _bump_epoch(i: int) -> None:
    _epochs()[i] += 1


def _slot_time_control(i: int, slot: dict, start, end):
    """子图时间窗口控件: 默认跟随顶部; 设置后本图按自身窗口取数 (参考线统计同窗口).

    返回本图实际生效的 (start, end). 配置存入 config["time_window"]/
    ["time_start"]/["time_end"], 随模板与工作台布局保存.
    """
    config = slot["config"]
    cur = config.get("time_window") or "inherit"
    if cur not in _TIME_WINDOW_LABELS:
        cur = "inherit"
    cols = st.columns([1, 2])
    mode = cols[0].selectbox(
        "时间窗口", list(_TIME_WINDOW_LABELS), index=list(_TIME_WINDOW_LABELS).index(cur),
        format_func=lambda m: _TIME_WINDOW_LABELS[m], key=_k(i, "tw"),
    )
    if mode != cur:
        cfg = dict(config)
        if mode == "inherit":
            for key in ("time_window", "time_start", "time_end"):
                cfg.pop(key, None)
        else:
            cfg["time_window"] = mode
            if mode == "custom":
                ds, de = _default_span()
                cfg.setdefault(
                    "time_start",
                    str(pd.Timestamp(start).date()) if start is not None else str(ds),
                )
                cfg.setdefault(
                    "time_end",
                    str(pd.Timestamp(end).date()) if end is not None else str(de),
                )
            else:
                cfg.pop("time_start", None)
                cfg.pop("time_end", None)
        slot["config"] = cfg
    if mode == "custom":
        ds, de = _default_span()
        cur_s = pd.Timestamp(
            slot["config"].get("time_start")
            or (pd.Timestamp(start).date() if start is not None else ds)
        ).date()
        cur_e = pd.Timestamp(
            slot["config"].get("time_end")
            or (pd.Timestamp(end).date() if end is not None else de)
        ).date()
        c1, c2 = st.columns(2)
        s_in = c1.date_input("子图起", value=cur_s, key=_k(i, "tw_start"))
        e_in = c2.date_input("子图止", value=cur_e, key=_k(i, "tw_end"))
        if s_in > e_in:
            s_in = e_in  # 起晚于止 → 回退到止日, 不抛异常
        if (
            str(s_in) != str(slot["config"].get("time_start"))
            or str(e_in) != str(slot["config"].get("time_end"))
        ):
            slot["config"] = {**slot["config"], "time_start": str(s_in), "time_end": str(e_in)}
    elif mode == "inherit":
        cols[1].caption("未设置 → 使用顶部时间范围")
    else:
        cols[1].caption("本图独立时间窗口")
    return _resolve_slot_range(slot["config"], start, end)


def _load_preset_into_slot(repo, i: int, name: str) -> None:
    preset = repo.preset_get(name)
    if preset is None:
        st.error(f"模板不存在: {name}")
        return
    _slots()[i] = {"preset": name, "config": copy.deepcopy(preset["config"])}
    st.session_state[f"ws_edit_{i}"] = False
    _bump_epoch(i)


def _top_bar(repo) -> tuple[str, tuple]:
    opts = company_options(repo)
    if not opts:
        st.info("关注清单为空 → 先到「数据管理」添加公司并同步")
        st.stop()
    c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
    code = c1.selectbox("公司 (切换后四图联动)", list(opts), format_func=lambda c: opts[c], key="ws_code")
    # 顶部时间范围: 起/止日期直接调整 (默认近8年); 旧会话残留的 range 下拉状态忽略
    st.session_state.pop("ws_range", None)
    d_start, d_end = _default_span()
    for _key, _default in (("ws_start", d_start), ("ws_end", d_end)):
        if not isinstance(st.session_state.get(_key), datetime.date):
            st.session_state[_key] = _default
    start_d = c2.date_input("起", key="ws_start")
    end_d = c3.date_input("止", key="ws_end")
    if start_d > end_d:
        c4.caption("⚠️ 起始晚于结束, 已按结束日处理")
        start_d = end_d
    else:
        c4.caption(f"默认近{DEFAULT_SPAN_YEARS}年")
    start, end = pd.Timestamp(start_d), pd.Timestamp(end_d)

    with st.expander("💾 工作台保存 / 恢复 · 模板库管理"):
        _workspace_and_templates(repo)

    if not company_has_data(repo, code):
        st.warning(f"{opts[code]} 暂无数据 → 到「数据管理」页一键同步")
    hint = valuation_hint(repo, code)
    if hint:
        st.info(f"💡 {hint}")
    return code, (start, end)


def _workspace_and_templates(repo) -> None:
    tab_ws, tab_tpl = st.tabs(["工作台布局", "图表模板库"])
    with tab_ws:
        c1, c2 = st.columns([3, 1])
        ws_name = c1.text_input("布局名称", placeholder="如 我的常用视图", key="ws_save_name")
        if c2.button("💾 保存工作台", width="stretch") and ws_name.strip():
            slots = [
                {"preset": s["preset"], "config": s["config"]} if s else None
                for s in _slots()
            ]
            repo.preset_save(ws_name.strip(), {"slots": slots}, type_="workspace")
            st.success(f"工作台「{ws_name.strip()}」已保存 (随 .db 迁移)")
        workspaces = repo.preset_list(type_="workspace")
        if workspaces:
            c1, c2 = st.columns([3, 1])
            pick = c1.selectbox("恢复布局", [w["name"] for w in workspaces], key="ws_load_pick")
            if c2.button("📂 恢复", width="stretch"):
                cfg = repo.preset_get(pick, type_="workspace")["config"]
                loaded = cfg.get("slots", [])[:_MAX_SLOTS]
                st.session_state.ws_slots = loaded + [None] * (_MAX_SLOTS - len(loaded))
                for j in range(_MAX_SLOTS):
                    _bump_epoch(j)
                st.rerun()
    with tab_tpl:
        presets = repo.preset_list(type_="chart")
        rows = [{"模板": p["name"], "类型": "内置" if p["builtin"] else "用户"} for p in presets]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        user_presets = [p["name"] for p in presets if not p["builtin"]]
        if user_presets:
            c1, c2, c3 = st.columns([2, 2, 1])
            target = c1.selectbox("用户模板", user_presets, key="tpl_manage_pick")
            new_name = c2.text_input("新名称 (重命名用)", key="tpl_rename")
            if c3.button("重命名", width="stretch") and new_name.strip():
                cfg = repo.preset_get(target)["config"]
                try:
                    repo.preset_save(new_name.strip(), cfg)
                    repo.preset_delete(target)
                    st.success("已重命名")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
            if st.button("🗑 删除选中模板", key="tpl_del"):
                try:
                    repo.preset_delete(target)
                    st.success(f"已删除 {target}")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        else:
            st.caption("暂无用户模板; 在图表配置面板中「保存为模板」")


def _empty_slot(repo, i: int) -> None:
    st.markdown(f"##### 图 {i + 1}")
    presets = repo.preset_list(type_="chart")
    names = [p["name"] for p in presets]
    pick = st.selectbox(
        "添加图表", ["＋ 选择模板或自由叠图…"] + names + ["✏️ 自由叠图 (空白)"],
        key=f"ws_add_{i}", label_visibility="collapsed",
    )
    if pick == "✏️ 自由叠图 (空白)":
        _slots()[i] = {"preset": None, "config": {"normalize": False, "series": []}}
        st.session_state[f"ws_edit_{i}"] = True
        _bump_epoch(i)
        st.rerun()
    elif pick in names:
        _load_preset_into_slot(repo, i, pick)
        st.rerun()
    else:
        st.caption("空位: 选一个模板, 或自由叠图")


def _config_panel(repo, code: str, i: int, slot: dict) -> None:
    """FR-14 叠图配置面板: 勾选即重绘 (每次 rerun 从控件组装配置).

    FEAT-1: 每序列独立公司 (跨公司混搭) + 数据处理变换链 (按序应用, 随模板落库).
    """
    from bizlens.series.access import default_transforms_for
    from bizlens.series.transforms import transform_label

    catalog = list_series(repo, code)
    config = slot["config"]
    existing = {f"{sp['category']}:{sp['name']}": sp for sp in config.get("series", [])}
    codes = repo.watchlist_list()
    comp_opts = {_CURRENT_COMPANY: _CURRENT_COMPANY}
    for c in codes:
        stock = repo.stock_get(c)
        comp_opts[c] = f"{c} {stock.name}" if stock and stock.name else c
    specs: list[dict] = []
    for cat in ("quotes", "financial", "metric", "segment", "group"):
        current = [sp["name"] for sp in config.get("series", []) if sp["category"] == cat]
        sel = st.multiselect(
            _CATEGORY_LABELS[cat], catalog.get(cat, []), default=current,
            format_func=(lambda n: _QUOTE_LABELS.get(n, n)) if cat == "quotes" else (lambda n: n),
            key=_k(i, f"sel_{cat}"),
        )
        for name in sel:
            sid = f"{cat}:{name}"
            old = existing.get(sid, {})
            default_freq = old.get("freq", "D" if cat == "quotes" else "Q")
            c1, c2, c3, c4, c5 = st.columns([3, 1, 1, 1, 2])
            c1.caption(_QUOTE_LABELS.get(name, name) if cat == "quotes" else name)
            freq = c2.selectbox(
                "频率", list(_FREQ_LABELS), index=list(_FREQ_LABELS).index(default_freq),
                format_func=lambda f: _FREQ_LABELS[f],
                key=_k(i, f"freq_{sid}"), label_visibility="collapsed",
            )
            axis = c3.selectbox(
                "轴", ["left", "right"], index=0 if old.get("axis", "left") == "left" else 1,
                format_func=lambda a: _AXIS_LABELS[a],
                key=_k(i, f"axis_{sid}"), label_visibility="collapsed",
            )
            style = c4.selectbox(
                "样式", ["line", "bar", "area"], index=["line", "bar", "area"].index(old.get("style", "line")),
                format_func=lambda s: _STYLE_LABELS[s],
                key=_k(i, f"style_{sid}"), label_visibility="collapsed",
            )
            cur_code = old.get("code") or _CURRENT_COMPANY
            comp = c5.selectbox(
                "公司", [_CURRENT_COMPANY] + codes,
                index=([_CURRENT_COMPANY] + codes).index(cur_code) if cur_code in ([_CURRENT_COMPANY] + codes) else 0,
                format_func=lambda c: comp_opts.get(c, c),
                key=_k(i, f"code_{sid}"), label_visibility="collapsed",
            )
            # 变换链: 缺省回显自动默认口径 (流量类 TTM); 显式修改后随配置落库
            base_opts = _SHAPE_TRANSFORMS if cat == "quotes" else _CALIBER_TRANSFORMS + _SHAPE_TRANSFORMS
            cur_tf = old.get("transforms")
            if cur_tf is None:
                cur_tf = default_transforms_for(repo, code, cat, name)
            opts = base_opts + [t for t in cur_tf if t not in base_opts]
            t1, t2 = st.columns([1, 5])
            t1.caption("处理")
            tf = t2.multiselect(
                "数据处理 (按序应用)", opts, default=[t for t in cur_tf if t in opts],
                format_func=transform_label,
                key=_k(i, f"tf_{sid}"), label_visibility="collapsed",
            )
            sp = {"category": cat, "name": name, "freq": freq, "axis": axis, "style": style, "transforms": tf}
            if comp != _CURRENT_COMPANY:
                sp["code"] = comp
            specs.append(sp)

    if any(sp.get("freq") == "Q" for sp in specs):
        st.caption("口径: 季频下利润表/现金流量表流量科目与FCF默认 TTM(滚动四季), 资产负债表存量科目保持期末值")
    normalize = st.checkbox("归一化 (起点=100, 跨量纲对比)", value=bool(config.get("normalize", False)), key=_k(i, "norm"))
    cats = {sp["category"] for sp in specs}
    if not normalize and "quotes" in cats and cats & {"financial", "metric", "group", "segment"}:
        st.caption("💡 价格与财务金额量纲差异大: 建议勾选归一化, 或将财务序列放到右轴")
    slot["config"] = {**config, "series": specs, "normalize": normalize}

    c1, c2 = st.columns([3, 1])
    tpl_name = c1.text_input("保存为模板 (公司无关, 任意公司可套用)", key=_k(i, "tpl_name"), label_visibility="collapsed", placeholder="模板名称…")
    if c2.button("保存为模板", key=f"ws_{i}_tpl_save", width="stretch") and tpl_name.strip():
        try:
            repo.preset_save(tpl_name.strip(), slot["config"])
            slot["preset"] = tpl_name.strip()
            st.success(f"模板「{tpl_name.strip()}」已入库")
        except ValueError as exc:
            st.error(str(exc))


def _exclude_panel(i: int, slot: dict) -> None:
    """FR-17 单图数据屏蔽: 每图独立配置屏蔽时间段, 随模板/工作台保存."""
    config = slot["config"]
    excludes = config.get("exclude", [])
    with st.expander(f"🚫 数据屏蔽 ({len(excludes)} 段) — 屏蔽段内数据不参与绘图与统计"):
        changed = False
        kept: list[dict] = []
        for j, r in enumerate(excludes):
            c1, c2 = st.columns([4, 1])
            c1.caption(f"段 {j + 1}: {r.get('start') or '最早'} ~ {r.get('end') or '最新'}")
            if c2.button("移除", key=f"ws_{i}_exdel_{j}"):
                changed = True
            else:
                kept.append(r)
        c1, c2, c3 = st.columns([2, 2, 1])
        new_start = c1.date_input("屏蔽起", value=None, key=_k(i, "exstart"))
        new_end = c2.date_input("屏蔽止", value=None, key=_k(i, "exend"))
        if c3.button("＋ 添加", key=f"ws_{i}_exadd", width="stretch"):
            if new_start and new_end and new_start <= new_end:
                kept.append({"start": str(new_start), "end": str(new_end)})
                changed = True
            else:
                st.warning("请选择有效的起止日期 (起 ≤ 止)")
        if changed:
            slot["config"] = {**config, "exclude": kept}
            st.rerun()


def _stats_expander(repo, code: str, config: dict, start, end) -> None:
    if "series" not in config:
        return
    with st.expander("📊 描述统计 (跟随所选序列与屏蔽)"):
        rows = []
        for sp in config["series"]:
            try:
                s = get_series(repo, code, sp["category"], sp["name"], start, end,
                               sp.get("freq", "D"), transforms=sp.get("transforms"))
                s = apply_exclude(s, config.get("exclude"))
                if s.dropna().empty:
                    continue
                st_ = describe(s)
                rows.append({
                    "序列": sp.get("label") or sp["name"],
                    "最大": f"{st_.max:.2f} ({st_.max_date.date()})",
                    "最小": f"{st_.min:.2f} ({st_.min_date.date()})",
                    "均值": f"{st_.mean:.2f}",
                    "当前": f"{st_.current:.2f}",
                    "历史分位": f"{st_.percentile:.1f}%",
                })
            except ValueError:
                continue
        if rows:
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        else:
            st.caption("所选序列在当前范围内无数据")


def _occupied_slot(repo, code: str, i: int, slot: dict, start, end) -> None:
    title = slot["preset"] or "自由叠图 (未命名)"
    st.markdown(f"##### 图 {i + 1} · {title}")
    # 子图时间窗口: 未设置 → 跟随顶部; 设置了 → 本图生效范围 (start/end 改写为本图范围)
    start, end = _slot_time_control(i, slot, start, end)
    config = slot["config"]

    is_module = "module" in config
    editing = st.session_state.get(f"ws_edit_{i}", False)
    if editing and not is_module:
        with st.container(border=True):
            _config_panel(repo, code, i, slot)

    # FR-19 科目结构图: 分组编辑器 (拖拽合并科目, 方案可保存复用)
    if config.get("module") == "structure_bar":
        ge_open = st.session_state.get(f"ws_ge_edit_{i}", False)
        if st.button(
            "✅ 完成分组编辑" if ge_open else "✏️ 编辑分组 (拖拽合并科目)",
            key=f"ws_ge_btn_{i}",
        ):
            if ge_open:
                st.session_state.pop(f"ge_{i}", None)  # 关闭即弃编辑态, 槽位配置已同步
            st.session_state[f"ws_ge_edit_{i}"] = not ge_open
            st.rerun()
        if ge_open:
            from bizlens.ui.group_editor import render_group_editor

            render_group_editor(repo, code, i, slot)

    # PE/PS/PB 估值模块: 参考线两组勾选框 (分位线/方差线, UI-4 v2);
    # 参考线统计基于本图实际显示的时间段 → 由上方「时间窗口」(子图/顶部) 决定
    if config.get("module") in ("pe_valuation", "ps_valuation", "pb_valuation"):
        from bizlens.charts.modules import BAND_GROUPS, _BAND_GROUP_LABELS, normalize_bands

        cur_bands = normalize_bands(config.get("bands", "both"))
        # 旧模板部分勾选向上归整: 组内任一条开 → 整组视为开 (不丢已有可见线), 归整写回 config
        group_on = {g: any(cur_bands[k] for k in keys) for g, keys in BAND_GROUPS.items()}
        c1, c2 = st.columns(2)
        q_on = c1.checkbox(_BAND_GROUP_LABELS["quantile"], value=group_on["quantile"], key=_k(i, "bandq"))
        s_on = c2.checkbox(_BAND_GROUP_LABELS["sigma"], value=group_on["sigma"], key=_k(i, "bandsigma"))
        on = {"quantile": q_on, "sigma": s_on}
        bands = {k: on[g] for g, keys in BAND_GROUPS.items() for k in keys}
        if bands != cur_bands:
            slot["config"] = {**config, "bands": bands}

    _exclude_panel(i, slot)

    try:
        fig = build_figure(repo, code, slot["config"], start, end)
        if not fig.data:
            st.info("当前范围内无可绘数据")
        else:
            # key 随范围变化: 换范围即重建组件, 重置前端缩放状态, 保证实时按新窗口渲染
            st.plotly_chart(fig, width="stretch", key=f"ws_fig_{i}_{start}_{end}")
    except ValueError as exc:
        st.warning(f"无法渲染: {exc}")

    _stats_expander(repo, code, slot["config"], start, end)

    c1, c2, c3 = st.columns([1, 2, 1])
    if not is_module:
        if c1.button("✏️ 编辑配置" if not editing else "✅ 完成编辑", key=f"ws_edit_btn_{i}", width="stretch"):
            st.session_state[f"ws_edit_{i}"] = not editing
            st.rerun()
    else:
        c1.caption("内置特殊图表")
    presets = [p["name"] for p in repo.preset_list(type_="chart")]
    current_idx = presets.index(slot["preset"]) + 1 if slot["preset"] in presets else 0
    pick = c2.selectbox(
        "换模板", ["(保持当前)"] + presets, index=current_idx,
        key=_k(i, "switch"), label_visibility="collapsed",
    )
    if pick != "(保持当前)" and pick != slot["preset"]:
        _load_preset_into_slot(repo, i, pick)
        st.rerun()
    if c3.button("× 关闭", key=f"ws_close_{i}", width="stretch"):
        _slots()[i] = None
        st.session_state[f"ws_edit_{i}"] = False
        _bump_epoch(i)
        st.rerun()


def render() -> None:
    st.title("📈 分析工作台")
    setup_metrics()
    repo = get_repo()
    code, (start, end) = _top_bar(repo)

    slots = _slots()
    for row in range(2):
        cols = st.columns(2)
        for col in range(2):
            i = row * 2 + col
            with cols[col]:
                with st.container(border=True):
                    if slots[i] is None:
                        _empty_slot(repo, i)
                    else:
                        _occupied_slot(repo, code, i, slots[i], start, end)
    st.caption("最多同屏 4 张图; 模板与公司无关, 顶部切换公司即一键套用全部图表")