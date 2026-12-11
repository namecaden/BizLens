"""FR-19 科目分组编辑器: 拖拽分组 (streamlit-sortables) + 点选兜底 + 实时预览 + 方案保存.

第三方拖拽组件依赖被隔离在本文件; 组件不可用/用户勾选点选模式时降级为 multiselect 分组.
合并逻辑全部在 bizlens/series/grouping.py 纯函数层, 本文件只做交互.
"""

from __future__ import annotations

import streamlit as st

from bizlens.charts import build_figure
from bizlens.series.grouping import (
    STATEMENT_LABELS,
    STATEMENTS,
    UNGROUPED,
    aggregate,
    item_label,
    leaf_items,
)

_SORT_CSS = """
.sortable-component {gap: 10px;}
.sortable-container {min-width: 150px; border: 1px solid #ddd; border-radius: 6px; padding: 4px;}
.sortable-container-header {font-weight: 600; font-size: 0.85em; padding: 4px;}
.sortable-item {font-size: 0.8em; padding: 3px 6px; margin: 2px; border-radius: 4px;}
"""


def _init_state(i: int, config: dict, repo) -> dict:
    """从槽位配置初始化编辑器状态 (mapping 引用或内联 groups)."""
    statement = config.get("statement", "balance")
    groups: dict[str, list[str]] = {}
    loaded_from = None
    if config.get("mapping"):
        m = repo.mapping_get(config["mapping"])
        if m is not None:
            statement = m["statement_type"]
            groups = {g["name"]: list(g["items"]) for g in m["config"]["groups"]}
            loaded_from = m["name"]
    elif config.get("groups"):
        groups = {g["name"]: list(g["items"]) for g in config["groups"]}
    return {"statement": statement, "groups": groups, "ver": 0, "loaded_from": loaded_from}


def _state(i: int, config: dict, repo) -> dict:
    key = f"ge_{i}"
    if key not in st.session_state:
        st.session_state[key] = _init_state(i, config, repo)
    return st.session_state[key]


def _bump(state: dict) -> None:
    """组结构变化 → 拖拽组件换 key 重挂载 (防止组件内旧状态覆盖新结构)."""
    state["ver"] += 1


def _sync_slot(i: int, slot: dict, state: dict) -> None:
    """编辑器分组实时写回槽位配置 (内联 groups, 主图同步重绘)."""
    groups = [{"name": n, "items": its} for n, its in state["groups"].items() if its]
    slot["config"] = {
        **slot["config"],
        "module": "structure_bar",
        "statement": state["statement"],
        "groups": groups,
    }


def _group_management(i: int, repo, state: dict) -> None:
    """组的增删改名 + 成员查看."""
    c1, c2 = st.columns([3, 1])
    new_name = c1.text_input(
        "新分组名", key=f"ge_{i}_newname", label_visibility="collapsed",
        placeholder="新分组名, 如: 有息负债",
    )
    if c2.button("＋ 添加组", key=f"ge_{i}_add", use_container_width=True):
        name = new_name.strip()
        if not name:
            st.warning("分组名不能为空")
        elif name in state["groups"] or name == UNGROUPED:
            st.warning(f"分组名已存在: {name}")
        else:
            state["groups"][name] = []
            _bump(state)
            st.rerun()

    for j, name in enumerate(list(state["groups"])):
        c1, c2, c3 = st.columns([4, 1, 1])
        c1.caption(f"**{name}** ({len(state['groups'][name])} 科目)")
        with c2.popover("👁 成员", use_container_width=True):
            items = state["groups"][name]
            if items:
                st.markdown("\n".join(f"- {item_label(it)} (`{it}`)" for it in items))
            else:
                st.caption("空组: 拖入科目")
        if c3.button("🗑", key=f"ge_{i}_del_{j}", help=f"删除分组 {name}"):
            del state["groups"][name]
            _bump(state)
            st.rerun()

    with st.expander("✏️ 重命名分组"):
        names = list(state["groups"])
        if names:
            c1, c2, c3 = st.columns([2, 2, 1])
            target = c1.selectbox("分组", names, key=f"ge_{i}_rn_pick", label_visibility="collapsed")
            new = c2.text_input("新名称", key=f"ge_{i}_rn_name", label_visibility="collapsed", placeholder="新名称")
            if c3.button("重命名", key=f"ge_{i}_rn_btn", use_container_width=True):
                new = new.strip()
                if not new or new in state["groups"] or new == UNGROUPED:
                    st.warning("名称为空或已存在")
                else:
                    state["groups"] = {
                        (new if n == target else n): its for n, its in state["groups"].items()
                    }
                    _bump(state)
                    st.rerun()


def _drag_area(i: int, repo, code: str, state: dict) -> None:
    """拖拽分组区 (A 模式); 组件不可用或勾选点选 → C 模式兜底."""
    leaves = leaf_items(repo, code, state["statement"])
    assigned = {it for its in state["groups"].values() for it in its}
    unassigned = [it for it in leaves if it not in assigned]

    click_mode = st.checkbox(
        "点选模式 (不拖拽, 用多选框分组)", key=f"ge_{i}_click",
        help="拖拽组件异常时的兜底交互",
    )
    sortable = None
    if not click_mode:
        try:
            from streamlit_sortables import sort_items as sortable
        except ImportError:
            st.caption("⚠️ 拖拽组件未安装 (pip install streamlit-sortables), 已降级点选模式")
            click_mode = True

    label_of: dict[str, str] = {}
    seen_labels: dict[str, str] = {}
    for it in leaves + sorted(assigned):
        lb = item_label(it)
        if lb in seen_labels and seen_labels[lb] != it:
            lb = f"{lb}({it})"  # 标签冲突时附代码消歧
        seen_labels[lb] = it
        label_of[it] = lb
    code_of = {v: k for k, v in label_of.items()}

    if not click_mode:
        containers = [{"header": UNGROUPED, "items": [label_of[it] for it in unassigned]}]
        containers += [
            {"header": n, "items": [label_of.get(it, it) for it in its]}
            for n, its in state["groups"].items()
        ]
        result = sortable(
            containers, multi_containers=True, direction="horizontal",
            custom_style=_SORT_CSS, key=f"ge_sort_{i}_v{state['ver']}",
        )
        if isinstance(result, list):
            new_groups = {
                c["header"]: [code_of.get(lb, lb) for lb in c["items"]]
                for c in result if c.get("header") != UNGROUPED
            }
            if new_groups != state["groups"]:
                state["groups"] = new_groups
        st.caption("拖动科目到组桶即合并; 拖回「待分组」即移出。组结构增删改在上方管理。")
    else:
        taken: set[str] = set()
        for j, (name, items) in enumerate(list(state["groups"].items())):
            options = [it for it in leaves if it not in taken]
            default = [it for it in items if it in options]
            # 方案公司无关: 保留当前公司不存在的科目 (换公司套用不丢项)
            foreign = [it for it in items if it not in leaves]
            sel = st.multiselect(
                f"{name} ({len(items)} 科目)", options, default=default,
                format_func=item_label, key=f"ge_{i}_ms_{j}",
            )
            state["groups"][name] = sel + foreign
            taken.update(sel)
            taken.update(foreign)
        rest = [it for it in leaves if it not in taken]
        st.caption(f"{UNGROUPED} ({len(rest)}): " + ("、".join(item_label(it) for it in rest) or "无"))


def render_group_editor(repo, code: str, i: int, slot: dict) -> None:
    """工作台 structure_bar 槽位的分组编辑面板."""
    state = _state(i, slot["config"], repo)
    with st.container(border=True):
        st.markdown("##### ✏️ 科目分组编辑")
        c1, c2, c3 = st.columns([2, 2, 1])
        stmt = c1.selectbox(
            "报表", list(STATEMENTS), index=list(STATEMENTS).index(state["statement"]),
            format_func=lambda s: STATEMENT_LABELS[s], key=f"ge_{i}_stmt",
        )
        if stmt != state["statement"]:
            state["statement"] = stmt
            state["groups"] = {}
            _bump(state)
            st.rerun()
        mappings = repo.mapping_list(stmt)
        if mappings:
            pick = c2.selectbox(
                "加载已有方案", [m["name"] for m in mappings], key=f"ge_{i}_load_pick",
            )
            if c3.button("📂 加载", key=f"ge_{i}_load", use_container_width=True):
                m = repo.mapping_get(pick)
                state["groups"] = {g["name"]: list(g["items"]) for g in m["config"]["groups"]}
                state["loaded_from"] = m["name"]
                st.session_state[f"ge_{i}_save_name"] = m["name"]
                _bump(state)
                st.rerun()

        _group_management(i, repo, state)
        _drag_area(i, repo, code, state)
        _sync_slot(i, slot, state)

        # 实时预览 + 缺失科目警告
        groups = [{"name": n, "items": its} for n, its in state["groups"].items() if its]
        if groups:
            _df, warnings = aggregate(repo, code, stmt, groups)
            if warnings:
                with st.expander(f"⚠️ 缺失科目提示 ({len(warnings)})"):
                    for w in warnings:
                        st.caption(w)
            try:
                fig = build_figure(repo, code, {
                    "module": "structure_bar", "statement": stmt, "groups": groups,
                })
                st.plotly_chart(fig, use_container_width=True, key=f"ge_prev_{i}")
            except ValueError as exc:
                st.info(f"预览: {exc}")
        else:
            st.info("添加分组并拖入科目后显示预览")

        c1, c2 = st.columns([3, 1])
        save_name = c1.text_input(
            "保存为合并方案 (公司无关, 任意公司可套用)", key=f"ge_{i}_save_name",
            label_visibility="collapsed", placeholder="方案名称, 如: 我的负债结构",
            value=state.get("loaded_from") or "",
        )
        if c2.button("💾 保存方案", key=f"ge_{i}_save", use_container_width=True):
            if not save_name.strip():
                st.warning("请填写方案名称")
            elif not groups:
                st.warning("没有可保存的非空分组")
            else:
                try:
                    repo.mapping_save(save_name.strip(), stmt, {"groups": groups})
                    slot["config"] = {
                        k: v for k, v in slot["config"].items()
                        if k not in ("groups", "statement", "mapping")
                    }
                    slot["config"]["mapping"] = save_name.strip()
                    state["loaded_from"] = save_name.strip()
                    st.success(f"方案「{save_name.strip()}」已入库 (随 .db 迁移)")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))