"""内置预设框架 (FR-16, 9 个).

旧版 4 图 (git 历史 37f03ce) 的分析思路作为框架参考, 代码全部重写.
预设公司无关: 只描述"画什么/怎么画", 公司由调用方决定.
"""

from __future__ import annotations

from bizlens.storage.repository import Repository

BUILTIN_PRESETS: list[tuple[str, dict]] = [
    (
        "价格vs营收(近8年)",
        {
            "range": "8y",
            "normalize": False,
            "series": [
                {"category": "quotes", "name": "close", "freq": "W-FRI", "axis": "left",
                 "style": "line", "label": "周五收盘价"},
                {"category": "financial", "name": "income.OPERATE_INCOME", "freq": "Q",
                 "axis": "right", "style": "bar", "label": "营业收入(季)"},
            ],
        },
    ),
    (
        "自由现金流vs营收",
        {
            "range": "all",
            "series": [
                {"category": "metric", "name": "fcf", "freq": "Q", "axis": "left",
                 "style": "bar", "label": "自由现金流(季)"},
                {"category": "financial", "name": "income.OPERATE_INCOME", "freq": "Q",
                 "axis": "right", "style": "line", "label": "营业收入(季)"},
            ],
        },
    ),
    (
        "营收现金流趋势",
        {
            "range": "all",
            "series": [
                {"category": "financial", "name": "income.OPERATE_INCOME", "freq": "Q",
                 "axis": "left", "style": "line", "label": "营业收入"},
                {"category": "financial", "name": "income.NETPROFIT", "freq": "Q",
                 "axis": "left", "style": "line", "label": "净利润"},
                {"category": "financial", "name": "cashflow.NETCASH_OPERATE", "freq": "Q",
                 "axis": "left", "style": "line", "label": "经营现金流净额"},
            ],
        },
    ),
    (
        "利润现金质量",
        {
            "range": "all",
            "series": [
                {"category": "financial", "name": "income.NETPROFIT", "freq": "Q",
                 "axis": "left", "style": "bar", "label": "净利润"},
                {"category": "financial", "name": "cashflow.NETCASH_OPERATE", "freq": "Q",
                 "axis": "left", "style": "bar", "label": "经营现金流净额"},
                {"category": "metric", "name": "cash_quality", "freq": "Q",
                 "axis": "right", "style": "line", "label": "现金含量"},
            ],
        },
    ),
    (
        "市场表现",
        {
            "range": "all",
            "series": [
                {"category": "quotes", "name": "close", "freq": "D", "axis": "left",
                 "style": "line", "label": "收盘价"},
                {"category": "quotes", "name": "total_mv", "freq": "D", "axis": "right",
                 "style": "line", "label": "总市值"},
            ],
        },
    ),
    ("PE估值分析", {"module": "pe_valuation", "range": "all", "bands": "both", "window": "all"}),
    ("市销率估值分析", {"module": "ps_valuation", "range": "all", "bands": "both", "window": "all"}),
    ("主营构成", {"module": "segments_composition", "range": "all", "classify_type": "按产品分类"}),
    (
        "多公司对比",
        {
            "module": "multi_compare",
            "range": "5y",
            "series": [{"category": "quotes", "name": "close", "freq": "W-FRI"}],
        },
    ),
]


def seed_builtin_presets(repo: Repository) -> int:
    """幂等写入内置预设, 返回新增数量.

    已存在的内置预设若配置落后于代码定义, 自动升级 (内置预设以代码为准).
    """
    added = 0
    for name, config in BUILTIN_PRESETS:
        existing = repo.preset_get(name)
        if existing is None:
            repo.preset_save(name, config, builtin=True)
            added += 1
        elif existing["builtin"] and existing["config"] != config:
            repo.preset_save(name, config, builtin=True)
    return added