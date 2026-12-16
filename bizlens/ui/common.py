"""UI 公共层: 仓储获取 / 库状态 / 指标初始化 / 范围解析."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from bizlens.config import load_settings
from bizlens.storage.db import make_engine
from bizlens.storage.migrate import current_revision, ensure_schema, head_revision, upgrade_to_head
from bizlens.storage.repository import Repository

RANGE_OPTIONS = {"近1年": "1y", "近5年": "5y", "近8年": "8y", "全部": "all", "自定义": "custom"}
DEFAULT_RANGE_LABEL = "近8年"  # 所有图表默认 8 年数据


@st.cache_resource
def _cached_engine(db_url: str):
    return make_engine(db_url)


def get_repo() -> Repository:
    settings = load_settings()
    return Repository(_cached_engine(settings.db_url))


def setup_metrics() -> None:
    """FR-12: 加载自定义指标 (custom/ 目录 + config 表达式), 幂等."""
    from bizlens.metrics import load_custom_metrics, register_expression_metrics

    load_custom_metrics()
    settings = load_settings()
    if settings.metric_expressions:
        register_expression_metrics(settings.metric_expressions)


def init_db() -> int:
    """一键建库 + 迁移 + 播种内置预设与合并方案, 返回新增预设数."""
    from bizlens.charts.presets import seed_builtin_mappings, seed_builtin_presets

    settings = load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    upgrade_to_head(settings.db_url)
    repo = Repository(make_engine(settings.db_url))
    seed_builtin_mappings(repo)
    return seed_builtin_presets(repo)


def db_ready() -> bool:
    return load_settings().db_path.exists()


_seeded_dbs: set[str] = set()


def ensure_builtin_presets() -> None:
    """OPEN-2: 每进程每库一次幂等播种 —— 代码升级后内置模板自动升级/清理废弃项.

    不覆盖用户模板; 库不存在时跳过 (由初始化流程负责).
    """
    settings = load_settings()
    if not settings.db_path.exists():
        return
    key = str(settings.db_path.resolve())
    if key in _seeded_dbs:
        return
    from bizlens.charts.presets import seed_builtin_mappings, seed_builtin_presets

    repo = get_repo()
    seed_builtin_mappings(repo)
    seed_builtin_presets(repo)
    _seeded_dbs.add(key)


def sidebar_status() -> None:
    """侧边栏底部常驻数据库状态灯."""
    st.divider()
    if not db_ready():
        st.warning("⚠️ 未初始化")
        if st.button("去初始化", key="sidebar_init"):
            n = init_db()
            st.success(f"已建库, 内置预设 {n} 个")
            st.rerun()
        return
    settings = load_settings()
    ensure_schema(settings.db_url)
    ensure_builtin_presets()
    repo = get_repo()
    summary = repo.summary()
    rev = current_revision(settings.db_url)
    ok = "✅" if rev == head_revision() else "⚠️"
    st.caption(f"库状态: {ok} schema v{rev}")
    st.caption(f"{summary['counts']['watchlist']} 家公司 · {settings.db_path}")


def resolve_ui_range(range_label: str, custom_start=None, custom_end=None):
    """UI 范围选择 → (start, end)."""
    from bizlens.series.access import resolve_range

    key = RANGE_OPTIONS.get(range_label, "all")
    if key == "custom":
        return (
            pd.Timestamp(custom_start) if custom_start else None,
            pd.Timestamp(custom_end) if custom_end else None,
        )
    return resolve_range(key)


def company_options(repo: Repository) -> dict[str, str]:
    """code → 显示名."""
    opts = {}
    for code in repo.watchlist_list():
        stock = repo.stock_get(code)
        opts[code] = f"{code} {stock.name}" if stock and stock.name else code
    return opts


def company_has_data(repo: Repository, code: str) -> bool:
    summary = repo.summary()
    cov = next((c for c in summary["companies"] if c["code"] == code), None)
    if cov is None:
        return False
    return bool(cov["financial_coverage"][1] or cov["quotes_coverage"][1])


# 金融行业估值提示 (M4): 行业字段优先, 名称关键词兜底 (个股信息接口行业可能为空)
_FINANCIAL_HINTS: tuple[tuple[str, str], ...] = (
    ("银行", "银行股: PE 受拨备调节影响、PS 无意义 (营收口径特殊)。建议以 **PB + 股息率TTM** 为估值锚, 加载「PB估值分析」模板, 详见「估值备忘录」。"),
    ("保险", "保险股: 利润受投资收益波动影响大, PE 参考性弱。建议以 **PB** 为主锚 (内含价值 EV 数据暂未收录), 加载「PB估值分析」模板, 详见「估值备忘录」。"),
    ("证券", "券商股: 盈利随市场周期大幅波动, PE 易失真。建议以 **PB** 为估值锚, 加载「PB估值分析」模板, 详见「估值备忘录」。"),
)


def valuation_hint(repo: Repository, code: str) -> str | None:
    """金融类公司 → 估值口径提示文案; 非金融返回 None."""
    stock = repo.stock_get(code)
    if stock is None:
        return None
    text = f"{stock.industry} {stock.name}"
    for keyword, hint in _FINANCIAL_HINTS:
        if keyword in text:
            return hint
    return None