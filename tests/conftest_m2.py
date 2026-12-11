"""M2 共享 fixture: 带真实结构假数据的仓储 (日频行情含节假日周五 + 季频财报)."""

from __future__ import annotations

import pandas as pd
import pytest

from bizlens.storage.repository import Repository


@pytest.fixture
def stocked_repo(engine):
    """600900 假日数据:
    - 行情: 2024-01-01 ~ 2024-03-29 工作日, 剔除 2024-02-09(周五, 模拟春节休市)
    - 财报: 2023Q1 ~ 2024Q4 共 8 个季度 (income/cashflow/balance)
    - 主营构成: 2023/2024 年报, 按产品分类
    """
    repo = Repository(engine)
    repo.stock_upsert("600900", name="长江电力", industry="电力")
    repo.watchlist_add("600900")

    days = pd.bdate_range("2024-01-01", "2024-03-29")
    days = days[days != pd.Timestamp("2024-02-09")]
    quotes = [
        {
            "trade_date": d.strftime("%Y-%m-%d"),
            "close": 20.0 + i * 0.1,
            "pe": 15.0 + i * 0.05,
            "pe_ttm": 14.0 + i * 0.05,
            "pb": 2.0,
            "dv_ratio": None,
            "total_mv": 5e11 + i * 1e9,
        }
        for i, d in enumerate(days)
    ]
    repo.upsert_quotes("600900", quotes)

    periods = [f"{y}-{md}" for y in (2023, 2024) for md in ("03-31", "06-30", "09-30", "12-31")]
    fin = []
    for i, p in enumerate(periods):
        rev = 100.0 + i * 10.0  # 100..170
        fin += [
            {"period": p, "statement_type": "income", "item_name": "OPERATE_INCOME", "value": rev},
            {"period": p, "statement_type": "income", "item_name": "OPERATE_COST", "value": rev * 0.6},
            {"period": p, "statement_type": "income", "item_name": "NETPROFIT", "value": rev * 0.2},
            {"period": p, "statement_type": "income", "item_name": "PARENT_NETPROFIT", "value": rev * 0.18},
            {"period": p, "statement_type": "cashflow", "item_name": "NETCASH_OPERATE", "value": 50.0},
            {"period": p, "statement_type": "cashflow", "item_name": "CONSTRUCT_LONG_ASSET", "value": 20.0},
            {"period": p, "statement_type": "balance", "item_name": "TOTAL_ASSETS", "value": 1000.0},
            {"period": p, "statement_type": "balance", "item_name": "TOTAL_LIABILITIES", "value": 600.0},
            {"period": p, "statement_type": "balance", "item_name": "TOTAL_EQUITY", "value": 400.0},
            {"period": p, "statement_type": "balance", "item_name": "TOTAL_PARENT_EQUITY", "value": 380.0},
            # FR-19 叶子科目 (合并方案测试用)
            {"period": p, "statement_type": "balance", "item_name": "MONETARYFUNDS", "value": 200.0},
            {"period": p, "statement_type": "balance", "item_name": "INVENTORY", "value": 150.0},
            {"period": p, "statement_type": "balance", "item_name": "SHORT_LOAN", "value": 100.0},
            {"period": p, "statement_type": "balance", "item_name": "LONG_LOAN", "value": 200.0},
            {"period": p, "statement_type": "balance", "item_name": "ACCOUNTS_PAYABLE", "value": 180.0},
            {"period": p, "statement_type": "balance", "item_name": "TAX_PAYABLE", "value": 20.0},
            {"period": p, "statement_type": "balance", "item_name": "MONETARYFUNDS_YOY", "value": 5.0},
        ]
    repo.upsert_financial_items("600900", fin)

    segs = []
    for p in ("2023-12-31", "2024-12-31"):
        segs += [
            {"period": p, "classify_type": "按产品分类", "segment_name": "水电", "revenue": 80.0, "revenue_ratio": 0.8},
            {"period": p, "classify_type": "按产品分类", "segment_name": "其他", "revenue": 20.0, "revenue_ratio": 0.2},
        ]
    repo.upsert_segments("600900", segs)
    return repo