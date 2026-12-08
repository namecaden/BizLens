"""数据导入后端测试 (FR-13): 解析 / 自动映射 / 校验 / upsert(source=manual)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from bizlens.importer import guess_mapping, import_dataframe, parse_file


def test_parse_csv():
    df = parse_file(b"a,b\n1,2\n", "x.csv")
    assert list(df.columns) == ["a", "b"]


def test_parse_json_records_and_single():
    df = parse_file(json.dumps([{"x": 1}, {"x": 2}]).encode(), "x.json")
    assert len(df) == 2
    df2 = parse_file(json.dumps({"x": 1}).encode(), "x.json")
    assert len(df2) == 1


def test_parse_unsupported():
    with pytest.raises(ValueError, match="不支持的文件格式"):
        parse_file(b"", "x.txt")


def test_guess_mapping_chinese_headers():
    cols = ["报告期", "报表类型", "科目", "值"]
    m = guess_mapping(cols, "financial")
    assert m == {"period": "报告期", "statement_type": "报表类型", "item_name": "科目", "value": "值"}


def test_guess_mapping_quotes_partial():
    m = guess_mapping(["交易日期", "收盘价", "市盈率TTM", "无关列"], "quotes")
    assert m["trade_date"] == "交易日期"
    assert m["close"] == "收盘价"
    assert m["pe_ttm"] == "市盈率TTM"
    assert m["pb"] is None


def test_import_financial_chinese(repo):
    df = pd.DataFrame({
        "报告期": ["2024-12-31", "2024/09/30", "坏日期"],
        "报表类型": ["利润表", "income", "income"],
        "科目": ["MY_ITEM", "MY_ITEM", "MY_ITEM"],
        "值": ["100.5", 200, 300],
    })
    result = import_dataframe(repo, "600900", "financial", df, guess_mapping(list(df.columns), "financial"))
    assert result["added"] == 2 and result["skipped"] == 1
    assert result["errors"] and "行4" in result["errors"][0]

    s = repo._session_factory()
    with s:
        from sqlalchemy import select

        from bizlens.storage.models import FinancialItem

        row = s.scalar(
            select(FinancialItem).where(
                FinancialItem.code == "600900",
                FinancialItem.period == "2024-12-31",
                FinancialItem.item_name == "MY_ITEM",
            )
        )
        assert row.source == "manual"
        assert row.value == 100.5

    # 重复导入 → 更新而非新增
    result2 = import_dataframe(repo, "600900", "financial", df.iloc[:2], guess_mapping(list(df.columns), "financial"))
    assert result2["added"] == 0 and result2["updated"] == 2


def test_import_quotes(repo):
    df = pd.DataFrame({
        "trade_date": ["2024-01-02", "2024-01-03"],
        "close": [10.0, 11.0],
        "pe_ttm": [None, 15.0],
    })
    result = import_dataframe(repo, "600900", "quotes", df, guess_mapping(list(df.columns), "quotes"))
    assert result["added"] == 2
    logs = repo.fetch_log_recent(1)
    assert logs[0].source == "manual" and logs[0].status == "success"


def test_import_segments_percent_normalization(repo):
    df = pd.DataFrame({
        "period": ["2024-12-31"],
        "classify_type": ["按产品分类"],
        "segment_name": ["水电"],
        "revenue": [80.0],
        "revenue_ratio": [80.0],  # 百分数 → 0.8
    })
    result = import_dataframe(repo, "600900", "segments", df, guess_mapping(list(df.columns), "segments"))
    assert result["added"] == 1
    from bizlens.series.access import get_series

    s = get_series(repo, "600900", "segment", "按产品分类:水电", freq="Q")
    assert s.iloc[-1] == 80.0


def test_import_validation_errors(repo):
    df = pd.DataFrame({"period": ["2024-12-31"], "value": [1.0]})
    with pytest.raises(ValueError, match="缺少必需字段映射"):
        import_dataframe(repo, "600900", "financial", df, {"period": "period", "value": "value"})
    # quotes 无数值字段
    df2 = pd.DataFrame({"trade_date": ["2024-01-02"]})
    with pytest.raises(ValueError, match="至少需要一个数值字段"):
        import_dataframe(repo, "600900", "quotes", df2, {"trade_date": "trade_date"})
    with pytest.raises(ValueError, match="未知数据类型"):
        import_dataframe(repo, "600900", "nope", df2, {})