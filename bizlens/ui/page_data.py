"""页面 1: 数据管理 (FR-09/11/13).

库状态卡片 / 关注清单 / 一键同步 / 文件导入 / 同步历史.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from bizlens.config import load_settings
from bizlens.pipeline import DATA_TYPES, fetch_and_store
from bizlens.storage.migrate import current_revision
from bizlens.ui.common import get_repo


def _status_card(repo) -> None:
    settings = load_settings()
    summary = repo.summary()
    size_mb = settings.db_path.stat().st_size / 1e6 if settings.db_path.exists() else 0
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("schema", f"v{current_revision(settings.db_url)}")
    c2.metric("关注公司", summary["counts"]["watchlist"])
    c3.metric("财报条目", f"{summary['counts']['financial_items']:,}")
    c4.metric("库大小", f"{size_mb:.1f} MB")
    st.caption(f"路径: {settings.db_path}")
    logs = repo.fetch_log_recent(1)
    if logs:
        log = logs[0]
        icon = "✅" if log.status == "success" else "❌"
        st.caption(
            f"最近同步: {log.created_at:%Y-%m-%d %H:%M} {icon} {log.code} {log.data_type} "
            f"(新增 {log.rows_added} / 更新 {log.rows_updated})"
        )


def _watchlist(repo) -> None:
    st.subheader("关注清单")
    col_input, col_btn = st.columns([3, 1])
    new_code = col_input.text_input("股票代码", placeholder="如 600900", label_visibility="collapsed", key="add_code")
    if col_btn.button("＋ 添加", width="stretch") and new_code.strip():
        code = new_code.strip()
        if not repo.watchlist_add(code):
            st.info(f"{code} 已在清单中")
        else:
            from bizlens.cli.main import get_source

            try:
                info = get_source(load_settings()).stock_info(code)
                repo.stock_upsert(code, info.name, info.industry)
                st.success(f"已添加 {code} {info.name}")
            except Exception as exc:  # noqa: BLE001
                repo.stock_upsert(code)
                st.warning(f"已添加 {code} (名称获取失败: {str(exc)[:60]}, 同步时补全)")
            st.rerun()

    codes = repo.watchlist_list()
    if not codes:
        st.info("清单为空，先添加公司")
        return

    summary = repo.summary()
    cov_map = {c["code"]: c for c in summary["companies"]}
    rows = []
    for code in codes:
        cov = cov_map.get(code, {})
        fin = cov.get("financial_coverage", (None, None))
        q = cov.get("quotes_coverage", (None, None))
        rows.append({
            "代码": code,
            "名称": cov.get("name", ""),
            "财报覆盖": f"{fin[0] or '-'} ~ {fin[1] or '-'}",
            "行情覆盖": f"{q[0] or '-'} ~ {q[1] or '-'}",
            "最近同步": f"{cov['last_success']:%Y-%m-%d %H:%M}" if cov.get("last_success") else "从未",
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    c1, c2, c3 = st.columns([2, 2, 1])
    sync_all = c1.button("🔄 一键同步全部", width="stretch")
    sync_codes = c2.multiselect("同步选中公司", codes, label_visibility="collapsed", placeholder="同步选中公司…")
    do_sync_sel = c2.button("同步选中", width="stretch")
    del_codes = c3.multiselect("删除公司", codes, label_visibility="collapsed", placeholder="删除…")
    if c3.button("删除", width="stretch") and del_codes:
        for code in del_codes:
            repo.watchlist_remove(code)
        st.success(f"已移除 {len(del_codes)} 家 (已入库数据保留)")
        st.rerun()

    targets = codes if sync_all else (sync_codes if do_sync_sel else [])
    if targets:
        _run_sync(repo, targets, with_market=sync_all)


def _run_sync(repo, targets: list[str], with_market: bool = False) -> None:
    from bizlens.cli.main import get_source

    source = get_source(load_settings())
    failed = 0
    with st.status(f"同步 {len(targets)} 家公司…", expanded=True) as status:
        for code in targets:
            for data_type in DATA_TYPES:
                try:
                    added, updated = fetch_and_store(repo, source, code, data_type)
                    st.write(f"✅ {code} {data_type}: 新增 {added}, 更新 {updated}")
                except Exception as exc:  # noqa: BLE001
                    failed += 1
                    st.write(f"❌ {code} {data_type}: {str(exc)[:100]}")
        if with_market:
            # v1.15.0: 一键同步附带全 A 市场市盈率 (首次月采样回填, 此后每日增量)
            from bizlens.pipeline import sync_market_pe

            try:
                added, updated = sync_market_pe(repo, source, progress=lambda m: st.write(m))
                st.write(f"✅ 市场PE: 新增 {added}, 更新 {updated}")
            except Exception as exc:  # noqa: BLE001
                failed += 1
                st.write(f"❌ 市场PE: {str(exc)[:100]}")
        status.update(
            label="同步完成" if not failed else f"完成, {failed} 项失败",
            state="complete" if not failed else "error",
        )
    st.caption("提示: 同步不影响浏览已有数据; 刷新页面可见最新结果")


def _import_section(repo) -> None:
    st.subheader("导入数据 (来源标记 manual)")
    from bizlens.importer import OPTIONAL_FIELDS, REQUIRED_FIELDS, guess_mapping, import_dataframe, parse_file

    codes = repo.watchlist_list()
    if not codes:
        st.info("先添加公司再导入")
        return
    c1, c2 = st.columns(2)
    code = c1.selectbox("导入到公司", codes, key="imp_code")
    data_type = c2.selectbox(
        "数据类型", ["financial", "quotes", "segments"],
        format_func=lambda x: {"financial": "财报科目", "quotes": "行情估值", "segments": "主营构成"}[x],
        key="imp_type",
    )
    uploaded = st.file_uploader("上传 CSV / Excel / JSON", type=["csv", "xlsx", "xls", "json"], key="imp_file")
    if uploaded is None:
        return
    try:
        df = parse_file(uploaded.getvalue(), uploaded.name)
    except Exception as exc:  # noqa: BLE001
        st.error(f"解析失败: {exc}")
        return
    st.caption(f"预览 ({len(df)} 行)")
    st.dataframe(df.head(10), width="stretch")

    fields = REQUIRED_FIELDS[data_type] + OPTIONAL_FIELDS[data_type]
    guess = guess_mapping(list(df.columns), data_type)
    st.markdown("**字段映射** (必填字段不可为空)")
    mapping: dict[str, str | None] = {}
    cols = st.columns(min(len(fields), 4))
    options = ["(不映射)"] + list(df.columns)
    for i, field in enumerate(fields):
        default = guess.get(field)
        idx = options.index(default) if default in options else 0
        choice = cols[i % len(cols)].selectbox(
            f"{field}{' *' if field in REQUIRED_FIELDS[data_type] else ''}",
            options, index=idx, key=f"map_{data_type}_{field}",
        )
        mapping[field] = None if choice == "(不映射)" else choice

    if st.button("确认入库", type="primary"):
        try:
            result = import_dataframe(repo, code, data_type, df, mapping)
            st.success(
                f"入库完成: 新增 {result['added']} / 更新 {result['updated']} / 跳过 {result['skipped']}"
            )
            if result["errors"]:
                with st.expander(f"跳过明细 ({len(result['errors'])} 条)"):
                    for e in result["errors"]:
                        st.text(e)
        except ValueError as exc:
            st.error(str(exc))


def _history(repo) -> None:
    with st.expander("同步 / 导入历史 (最近 20 条)"):
        logs = repo.fetch_log_recent(20)
        if not logs:
            st.caption("暂无记录")
            return
        rows = [{
            "时间": f"{log.created_at:%Y-%m-%d %H:%M}",
            "公司": log.code,
            "类型": log.data_type,
            "来源": log.source,
            "状态": log.status,
            "新增": log.rows_added,
            "更新": log.rows_updated,
            "信息": log.message[:80],
        } for log in logs]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def render() -> None:
    st.title("📦 数据管理")
    repo = get_repo()
    _status_card(repo)
    st.divider()
    _watchlist(repo)
    st.divider()
    _import_section(repo)
    _history(repo)