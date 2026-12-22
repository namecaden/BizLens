"""科目合并方案 (FR-19): 叶子科目过滤 / 方案校验 / 虚拟聚合.

纯函数层, 无 UI 依赖, 可完整单测.
语义 (已确认):
- 合并 = 按报告期求和; 缺失科目按 0 处理并给出警告
- 虚拟聚合: 原始数据不变, 方案公司无关, 跨公司复用
- 防双重计算: 资产负债表合计项 (TOTAL_* / *_BALANCE) 禁止入组; *_YOY 衍生字段一律过滤
"""

from __future__ import annotations

import pandas as pd
from sqlalchemy import func, select

from bizlens.storage.models import FinancialItem
from bizlens.storage.repository import Repository

STATEMENTS = ("balance", "income", "cashflow")
STATEMENT_LABELS = {"balance": "资产负债表", "income": "利润表", "cashflow": "现金流量表"}

UNGROUPED = "待分组"

# 东财字段 → 中文标签 (编辑器显示用; 未收录字段回退显示原代码)
ITEM_LABELS: dict[str, str] = {
    # 资产负债表
    "MONETARYFUNDS": "货币资金", "TRADE_FINASSET": "交易性金融资产",
    "DERIVE_FINASSET": "衍生金融资产", "NOTE_RECE": "应收票据",
    "ACCOUNTS_RECE": "应收账款", "NOTE_ACCOUNTS_RECE": "应收票据及应收账款",
    "FINANCE_RECE": "应收款项融资", "PREPAYMENT": "预付款项",
    "OTHER_RECE": "其他应收款", "DIVIDEND_RECE": "应收股利", "INTEREST_RECE": "应收利息",
    "INVENTORY": "存货", "CONTRACT_ASSET": "合同资产",
    "NONCURRENT_ASSET_1YEAR": "一年内到期的非流动资产",
    "OTHER_CURRENT_ASSET": "其他流动资产",
    "LONG_EQUITY_INVEST": "长期股权投资", "OTHER_EQUITY_INVEST": "其他权益工具投资",
    "OTHER_NONCURRENT_FINASSET": "其他非流动金融资产",
    "INVEST_REALESTATE": "投资性房地产", "FIXED_ASSET": "固定资产",
    "CIP": "在建工程", "USERIGHT_ASSET": "使用权资产",
    "INTANGIBLE_ASSET": "无形资产", "DEVELOP_EXPENSE": "开发支出",
    "GOODWILL": "商誉", "LONG_PREPAID_EXPENSE": "长期待摊费用",
    "DEFER_TAX_ASSET": "递延所得税资产", "OTHER_NONCURRENT_ASSET": "其他非流动资产",
    "SHORT_LOAN": "短期借款", "LONG_LOAN": "长期借款", "BOND_PAYABLE": "应付债券",
    "LEASE_LIAB": "租赁负债", "DERIVE_FINLIAB": "衍生金融负债",
    "ACCOUNTS_PAYABLE": "应付账款", "NOTE_PAYABLE": "应付票据",
    "NOTE_ACCOUNTS_PAYABLE": "应付票据及应付账款", "ADVANCE_RECEIVABLES": "预收款项",
    "CONTRACT_LIAB": "合同负债", "STAFF_SALARY_PAYABLE": "应付职工薪酬",
    "LONG_STAFFSALARY_PAYABLE": "长期应付职工薪酬", "TAX_PAYABLE": "应交税费",
    "OTHER_PAYABLE": "其他应付款", "DIVIDEND_PAYABLE": "应付股利",
    "INTEREST_PAYABLE": "应付利息", "NONCURRENT_LIAB_1YEAR": "一年内到期的非流动负债",
    "OTHER_CURRENT_LIAB": "其他流动负债", "PREDICT_LIAB": "预计负债",
    "PREDICT_CURRENT_LIAB": "预计流动负债", "DEFER_INCOME": "递延收益",
    "DEFER_TAX_LIAB": "递延所得税负债", "OTHER_NONCURRENT_LIAB": "其他非流动负债",
    "LONG_PAYABLE": "长期应付款", "SPECIAL_PAYABLE": "专项应付款",
    "SHARE_CAPITAL": "股本", "CAPITAL_RESERVE": "资本公积",
    "SURPLUS_RESERVE": "盈余公积", "UNASSIGN_RPOFIT": "未分配利润",
    "TREASURY_SHARES": "库存股", "OTHER_COMPRE_INCOME": "其他综合收益",
    "MINORITY_EQUITY": "少数股东权益", "PERPETUAL_BOND": "永续债",
    "PREFERRED_SHARES": "优先股",
    "TOTAL_OTHER_PAYABLE": "其他应付款合计", "OTHER_LIAB": "其他负债", "LIAB_OTHER": "其他负债",
    # 银行/非银金融科目 (东财银行资产负债表)
    "ACCEPT_DEPOSIT": "吸收存款(客户存款)", "IOFI_DEPOSIT": "同业及其他金融机构存放",
    "LOAN_PBC": "向央行借款", "BORROW_FUND": "拆入资金",
    "DEPOSIT_INTERBANK": "同业存放", "SELL_REPO_FINASSET": "卖出回购金融资产款",
    "CD_NOTE_PAYABLE": "应付同业存单",
    # 利润表
    "OPERATE_INCOME": "营业收入", "OPERATE_COST": "营业成本",
    "OPERATE_TAX_ADD": "税金及附加", "SALE_EXPENSE": "销售费用",
    "MANAGE_EXPENSE": "管理费用", "RESEARCH_EXPENSE": "研发费用",
    "FINANCE_EXPENSE": "财务费用", "CREDIT_IMPAIRMENT_INCOME": "信用减值损失",
    "ASSET_IMPAIRMENT_INCOME": "资产减值损失",
    "FAIRVALUE_CHANGE_INCOME": "公允价值变动收益", "INVEST_INCOME": "投资收益",
    "OTHER_INCOME": "其他收益", "ASSET_DISPOSAL_INCOME": "资产处置收益",
    "OPERATE_PROFIT": "营业利润", "NONBUSINESS_INCOME": "营业外收入",
    "NONBUSINESS_EXPENSE": "营业外支出", "TOTAL_PROFIT": "利润总额",
    "INCOME_TAX": "所得税费用", "NETPROFIT": "净利润",
    "PARENT_NETPROFIT": "归母净利润", "MINORITY_INTEREST": "少数股东损益",
    "BASIC_EPS": "基本每股收益", "DILUTED_EPS": "稀释每股收益",
    "TOTAL_COMPRE_INCOME": "综合收益总额",
    # 现金流量表
    "SALES_SERVICES": "销售商品提供劳务收到的现金",
    "RECEIVE_TAX_REFUND": "收到的税费返还",
    "RECEIVE_OTHER_OPERATE": "收到其他经营现金",
    "BUY_SERVICES": "购买商品接受劳务支付的现金",
    "PAY_STAFF_CASH": "支付给职工的现金", "PAY_ALL_TAX": "支付的各项税费",
    "PAY_OTHER_OPERATE": "支付其他经营现金",
    "NETCASH_OPERATE": "经营现金流净额",
    "WITHDRAW_INVEST": "收回投资收到的现金",
    "RECEIVE_INVEST_INCOME": "取得投资收益收到的现金",
    "DISPOSAL_LONG_ASSET": "处置长期资产收回现金",
    "INVEST_PAY_CASH": "投资支付的现金",
    "CONSTRUCT_LONG_ASSET": "购建长期资产支出",
    "NETCASH_INVEST": "投资现金流净额",
    "RECEIVE_INVEST_CASH": "吸收投资收到的现金",
    "RECEIVE_LOAN_CASH": "取得借款收到的现金",
    "ISSUE_BOND": "发行债券收到的现金",
    "PAY_DEBT_CASH": "偿还债务支付的现金",
    "ASSIGN_DIVIDEND_PORFIT": "分配股利利润或偿付利息支付的现金",
    "NETCASH_FINANCE": "筹资现金流净额",
    "CCE_ADD": "现金及等价物净增加额",
    "BEGIN_CCE": "期初现金及等价物余额", "END_CCE": "期末现金及等价物余额",
    "END_CASH": "期末现金及等价物余额",
}


def item_label(code: str) -> str:
    """科目显示名: 中文标签优先, 未收录回退原代码."""
    return ITEM_LABELS.get(code, code)


def is_aggregate(statement: str, item: str) -> bool:
    """合计/小计项判定 (防双重计算). 资产负债表的恒等式汇总项禁止入组."""
    if statement == "balance":
        return item.startswith("TOTAL_") or item.endswith("_BALANCE")
    return False


def is_derived(item: str) -> bool:
    """东财衍生字段 (同比/环比等), 非原始科目."""
    return item.endswith("_YOY")


def leaf_items(repo: Repository, code: str, statement: str) -> list[str]:
    """公司有效叶子科目: 过滤衍生字段/合计项/全空或全零科目, 按名称排序.

    全零过滤: 东财返回全行业字段, 非本行业科目恒为 0 (如制造业的保险准备金), 属噪声.
    """
    with repo._session_factory() as s:
        rows = s.execute(
            select(FinancialItem.item_name, func.count(FinancialItem.value))
            .where(
                FinancialItem.code == code,
                FinancialItem.statement_type == statement,
                FinancialItem.value != 0,  # SQL 中 != 0 自动排除 NULL
            )
            .group_by(FinancialItem.item_name)
        ).all()
    return sorted(
        name
        for name, non_zero in rows
        if non_zero > 0 and not is_derived(name) and not is_aggregate(statement, name)
    )


def validate_mapping(config: dict, statement: str) -> None:
    """方案校验: 组名唯一非空 / 科目不跨组重复 / 禁止合计项与衍生字段. 失败抛 ValueError."""
    groups = config.get("groups")
    if not groups:
        raise ValueError("方案至少需要一个分组")
    seen_names: set[str] = set()
    seen_items: set[str] = set()
    for g in groups:
        name = (g.get("name") or "").strip()
        if not name:
            raise ValueError("分组名不能为空")
        if name in seen_names:
            raise ValueError(f"分组名重复: {name}")
        seen_names.add(name)
        items = g.get("items") or []
        if not items:
            raise ValueError(f"分组 '{name}' 为空, 请拖入科目或删除该组")
        for it in items:
            if is_derived(it):
                raise ValueError(f"衍生字段不可入组: {it}")
            if is_aggregate(statement, it):
                raise ValueError(f"合计项 '{it}' 入组会导致双重计算, 请改用其明细科目")
            if it in seen_items:
                raise ValueError(f"科目 '{it}' 出现在多个分组, 会导致双重计算")
            seen_items.add(it)


def aggregate(
    repo: Repository,
    code: str,
    statement: str,
    groups: list[dict],
) -> tuple[pd.DataFrame, list[str]]:
    """虚拟聚合 → (期×组 DataFrame, 警告列表).

    每组 = 成员科目按报告期求和; 该公司缺失的科目按 0 处理并警告.
    """
    from bizlens.series.access import financial_series

    warnings: list[str] = []
    cols: dict[str, pd.Series] = {}
    for g in groups:
        parts = []
        for it in g["items"]:
            s = financial_series(repo, code, statement, it)
            if s.dropna().empty:
                warnings.append(f"{g['name']}: 科目 {it} 在 {code} 无数据, 按 0 处理")
            else:
                parts.append(s)
        if parts:
            df = pd.concat(parts, axis=1).fillna(0.0)
            cols[g["name"]] = df.sum(axis=1)
    if not cols:
        return pd.DataFrame(), warnings
    out = pd.DataFrame(cols).sort_index()
    out.index = pd.to_datetime(out.index)
    out.index.name = "period"
    return out, warnings


def group_series(repo: Repository, code: str, name: str) -> pd.Series:
    """get_series('group', '方案名:组名') 的后端: 单组季频求和序列."""
    if ":" not in name:
        raise ValueError(f"合并科目序列需 '方案名:组名' 格式: {name}")
    mapping_name, group_name = name.split(":", 1)
    mapping = repo.mapping_get(mapping_name)
    if mapping is None:
        raise ValueError(f"合并方案不存在: {mapping_name}")
    group = next((g for g in mapping["config"]["groups"] if g["name"] == group_name), None)
    if group is None:
        raise ValueError(f"方案 '{mapping_name}' 中无分组: {group_name}")
    df, _ = aggregate(repo, code, mapping["statement_type"], [group])
    if df.empty:
        return pd.Series(dtype=float, name=name)
    s = df[group_name]
    s.name = name
    return s