"""FR-19 科目合并方案测试: 叶子过滤 / 校验 / 虚拟聚合 / CRUD / 取数接入 / 结构图."""

from __future__ import annotations

import pandas as pd
import pytest

from bizlens.charts import build_figure, seed_builtin_mappings, seed_builtin_presets
from bizlens.series.access import get_series, list_series
from bizlens.series.grouping import aggregate, is_aggregate, leaf_items, validate_mapping

_GROUPS = [
    {"name": "有息负债", "items": ["SHORT_LOAN", "LONG_LOAN"]},
    {"name": "经营应付", "items": ["ACCOUNTS_PAYABLE", "BOND_PAYABLE"]},  # BOND_PAYABLE 夹具缺失
]


def test_leaf_items_filters(stocked_repo):
    items = leaf_items(stocked_repo, "600900", "balance")
    assert "SHORT_LOAN" in items and "MONETARYFUNDS" in items
    assert not any(i.endswith("_YOY") for i in items)  # 衍生字段过滤
    assert not any(i.startswith("TOTAL_") for i in items)  # 合计项过滤
    assert "LONG_LOAN" in items
    # 全空科目过滤
    stocked_repo.upsert_financial_items("600900", [
        {"period": "2024-12-31", "statement_type": "balance", "item_name": "GOODWILL", "value": None},
    ])
    assert "GOODWILL" not in leaf_items(stocked_repo, "600900", "balance")
    # 全零科目过滤 (非本行业字段噪声)
    stocked_repo.upsert_financial_items("600900", [
        {"period": "2024-12-31", "statement_type": "balance", "item_name": "INSURANCE_CONTRACT_RESERVE", "value": 0.0},
    ])
    assert "INSURANCE_CONTRACT_RESERVE" not in leaf_items(stocked_repo, "600900", "balance")


def test_is_aggregate():
    assert is_aggregate("balance", "TOTAL_LIABILITIES")
    assert is_aggregate("balance", "CURRENT_LIAB_BALANCE")
    assert not is_aggregate("balance", "SHORT_LOAN")
    assert not is_aggregate("income", "TOTAL_PROFIT")  # 利润表合计项是有意义科目, 不拦截


def test_validate_mapping_rules():
    validate_mapping({"groups": _GROUPS}, "balance")  # 合法
    with pytest.raises(ValueError, match="至少"):
        validate_mapping({"groups": []}, "balance")
    with pytest.raises(ValueError, match="重复"):
        validate_mapping({"groups": [_GROUPS[0], _GROUPS[0]]}, "balance")
    with pytest.raises(ValueError, match="多个分组"):
        validate_mapping({"groups": [
            {"name": "A", "items": ["SHORT_LOAN"]},
            {"name": "B", "items": ["SHORT_LOAN"]},
        ]}, "balance")
    with pytest.raises(ValueError, match="双重计算"):
        validate_mapping({"groups": [{"name": "A", "items": ["TOTAL_LIABILITIES"]}]}, "balance")
    with pytest.raises(ValueError, match="衍生"):
        validate_mapping({"groups": [{"name": "A", "items": ["SHORT_LOAN_YOY"]}]}, "balance")
    with pytest.raises(ValueError, match="为空"):
        validate_mapping({"groups": [{"name": "A", "items": []}]}, "balance")
    with pytest.raises(ValueError, match="分组名"):
        validate_mapping({"groups": [{"name": " ", "items": ["SHORT_LOAN"]}]}, "balance")


def test_aggregate_sum_and_missing(stocked_repo):
    df, warnings = aggregate(stocked_repo, "600900", "balance", _GROUPS)
    assert list(df.columns) == ["有息负债", "经营应付"]
    assert (df["有息负债"] == 300.0).all()  # 100 + 200
    assert (df["经营应付"] == 180.0).all()  # 缺失 BOND_PAYABLE 按 0
    assert any("BOND_PAYABLE" in w for w in warnings)
    assert len(df) == 8  # 2023Q1 ~ 2024Q4


def test_mapping_crud_and_builtin(stocked_repo):
    stocked_repo.mapping_save("我的负债方案", "balance", {"groups": _GROUPS})
    got = stocked_repo.mapping_get("我的负债方案")
    assert got["statement_type"] == "balance"
    assert got["config"]["groups"] == _GROUPS
    assert got["builtin"] is False
    assert len(stocked_repo.mapping_list("balance")) == 1
    assert stocked_repo.mapping_list("income") == []
    # 非法方案保存被拦截
    with pytest.raises(ValueError):
        stocked_repo.mapping_save("坏方案", "balance", {"groups": [
            {"name": "A", "items": ["TOTAL_ASSETS"]}]})
    # 内置保护
    assert seed_builtin_mappings(stocked_repo) == 1
    assert seed_builtin_mappings(stocked_repo) == 0
    with pytest.raises(ValueError, match="不可覆盖"):
        stocked_repo.mapping_save("负债结构示例", "balance", {"groups": _GROUPS})
    with pytest.raises(ValueError, match="不可删除"):
        stocked_repo.mapping_delete("负债结构示例")
    assert stocked_repo.mapping_delete("我的负债方案") is True
    assert stocked_repo.mapping_delete("我的负债方案") is False


def test_get_series_group_category(stocked_repo):
    stocked_repo.mapping_save("负债方案", "balance", {"groups": _GROUPS})
    s = get_series(stocked_repo, "600900", "group", "负债方案:有息负债", freq="Q")
    assert (s == 300.0).all() and len(s) == 8
    # 季频 → 日频阶梯展开 (与 financial 同语义)
    sd = get_series(stocked_repo, "600900", "group", "负债方案:有息负债", freq="D")
    assert len(sd) > len(s) and (sd == 300.0).all()
    # 目录包含 group 类别
    catalog = list_series(stocked_repo, "600900")
    assert "负债方案:有息负债" in catalog["group"]
    # 错误路径
    with pytest.raises(ValueError, match="格式"):
        get_series(stocked_repo, "600900", "group", "无冒号")
    with pytest.raises(ValueError, match="不存在"):
        get_series(stocked_repo, "600900", "group", "没有:有息负债")
    with pytest.raises(ValueError, match="无分组"):
        get_series(stocked_repo, "600900", "group", "负债方案:没有的组")


def test_structure_bar_inline_and_mapping(stocked_repo):
    # 内联分组 (编辑器预览)
    fig = build_figure(stocked_repo, "600900", {
        "module": "structure_bar", "statement": "balance", "groups": _GROUPS,
    })
    assert len(fig.data) == 2
    assert fig.layout.barmode == "stack"
    assert all(v == 300.0 for v in fig.data[0].y)
    # hover 显示成员科目 (点击查看合并成员)
    assert "SHORT_LOAN" in fig.data[0].customdata[0]
    assert "LONG_LOAN" in fig.data[0].customdata[0]
    # 已保存方案
    stocked_repo.mapping_save("负债方案", "balance", {"groups": _GROUPS})
    fig2 = build_figure(stocked_repo, "600900", {"module": "structure_bar", "mapping": "负债方案"})
    assert "负债方案" in fig2.layout.title.text
    with pytest.raises(ValueError, match="不存在"):
        build_figure(stocked_repo, "600900", {"module": "structure_bar", "mapping": "没有"})
    with pytest.raises(ValueError, match="缺少"):
        build_figure(stocked_repo, "600900", {"module": "structure_bar"})


def test_structure_bar_range_and_exclude(stocked_repo):
    cfg = {"module": "structure_bar", "statement": "balance", "groups": _GROUPS}
    fig = build_figure(stocked_repo, "600900", {
        **cfg, "exclude": [{"start": "2024-01-01", "end": "2024-12-31"}],
    })
    assert all(pd.Timestamp(d) < pd.Timestamp("2024-01-01") for d in fig.data[0].x)
    fig2 = build_figure(stocked_repo, "600900", cfg, start="2024-01-01", end="2024-12-31")
    assert all(pd.Timestamp(d) >= pd.Timestamp("2024-01-01") for d in fig2.data[0].x)


def test_builtin_preset_structure(stocked_repo):
    seed_builtin_mappings(stocked_repo)
    seed_builtin_presets(stocked_repo)
    preset = stocked_repo.preset_get("资产负债结构")
    assert preset["config"]["mapping"] == "负债结构示例"
    fig = build_figure(stocked_repo, "600900", preset["config"])
    # 夹具只有 SHORT_LOAN/LONG_LOAN/ACCOUNTS_PAYABLE/TAX_PAYABLE → 有息负债/经营应付/薪酬税费 3 组有列
    assert len(fig.data) >= 2


def test_migration_0002_to_0003(tmp_path):
    from alembic import command

    from bizlens.storage.db import make_engine
    from bizlens.storage.migrate import _alembic_config, current_revision, ensure_schema, head_revision
    from bizlens.storage.repository import Repository

    db_url = f"sqlite:///{tmp_path / 'old.db'}"
    command.upgrade(_alembic_config(db_url), "0002")
    assert current_revision(db_url) == "0002"
    ensure_schema(db_url)
    assert current_revision(db_url) == head_revision()
    repo = Repository(make_engine(db_url))
    repo.mapping_save("升级后方案", "balance", {"groups": _GROUPS})
    assert repo.mapping_get("升级后方案") is not None
    repo.engine.dispose()