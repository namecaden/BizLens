"""仓储层测试: upsert 增量语义 / 清单 CRUD / 日志 / 状态检视."""

from __future__ import annotations

from bizlens.storage.models import FinancialItem, MarketQuote
from sqlalchemy import select


def test_upsert_add_then_update(repo, fake_source):
    rows = fake_source.financial("600900")
    added, updated = repo.upsert_financial_items("600900", rows)
    assert (added, updated) == (3, 0)

    # 重复同批: 全部命中唯一键 → 0 新增 3 更新
    added, updated = repo.upsert_financial_items("600900", rows)
    assert (added, updated) == (0, 3)

    # 修正值覆盖
    rows[0]["value"] = 999.0
    added, updated = repo.upsert_financial_items("600900", rows)
    assert (added, updated) == (0, 3)
    with repo._session_factory() as s:
        item = s.scalar(
            select(FinancialItem).where(
                FinancialItem.code == "600900",
                FinancialItem.period == "2024-12-31",
                FinancialItem.item_name == "REVENUE",
            )
        )
        assert item.value == 999.0


def test_upsert_dedup_within_batch(repo):
    rows = [
        {"period": "2024-12-31", "statement_type": "income", "item_name": "REVENUE", "value": 1.0},
        {"period": "2024-12-31", "statement_type": "income", "item_name": "REVENUE", "value": 2.0},
    ]
    added, updated = repo.upsert_financial_items("600900", rows)
    assert (added, updated) == (1, 0)  # 同批重复键以最后一条为准
    with repo._session_factory() as s:
        assert s.scalar(select(FinancialItem.value)) == 2.0


def test_upsert_empty(repo):
    assert repo.upsert_financial_items("600900", []) == (0, 0)
    assert repo.upsert_quotes("600900", []) == (0, 0)
    assert repo.upsert_segments("600900", []) == (0, 0)


def test_quotes_upsert(repo, fake_source):
    rows = fake_source.quotes("600900")
    assert repo.upsert_quotes("600900", rows) == (2, 0)
    rows[0]["pe"] = 21.0
    assert repo.upsert_quotes("600900", rows) == (0, 2)
    with repo._session_factory() as s:
        q = s.scalar(select(MarketQuote).where(MarketQuote.trade_date == "2026-12-07"))
        assert q.pe == 21.0


def test_segments_upsert(repo, fake_source):
    rows = fake_source.segments("600900")
    assert repo.upsert_segments("600900", rows) == (1, 0)
    assert repo.upsert_segments("600900", rows) == (0, 1)


def test_watchlist_crud(repo):
    assert repo.watchlist_add("600900") is True
    assert repo.watchlist_add("600900") is False
    repo.watchlist_add("000651")
    assert repo.watchlist_list() == ["600900", "000651"]
    assert repo.watchlist_remove("600900") is True
    assert repo.watchlist_remove("600900") is False
    assert repo.watchlist_list() == ["000651"]


def test_stock_upsert_partial(repo):
    repo.stock_upsert("600900")
    repo.stock_upsert("600900", name="长江电力", industry="电力")
    stock = repo.stock_get("600900")
    assert stock.name == "长江电力"
    repo.stock_upsert("600900", industry="水电")  # name 空不覆盖
    assert repo.stock_get("600900").name == "长江电力"


def test_fetch_log_and_summary(repo, fake_source):
    repo.watchlist_add("600900")
    repo.stock_upsert("600900", name="长江电力")
    repo.upsert_financial_items("600900", fake_source.financial("600900"))
    repo.upsert_quotes("600900", fake_source.quotes("600900"))
    repo.fetch_log_record("600900", "financial", "fake", "success", 3, 0, "ok")
    repo.fetch_log_record("600900", "quotes", "fake", "failed", 0, 0, "boom")

    logs = repo.fetch_log_recent(10)
    assert len(logs) == 2
    assert logs[0].status == "failed"  # 最新在前

    summary = repo.summary()
    assert summary["counts"]["financial_items"] == 3
    assert summary["counts"]["market_quotes"] == 2
    c = summary["companies"][0]
    assert c["code"] == "600900"
    assert c["financial_coverage"] == ("2024-12-31", "2025-12-31")
    assert c["quotes_coverage"] == ("2026-12-07", "2026-12-08")
    assert c["last_success"] is not None