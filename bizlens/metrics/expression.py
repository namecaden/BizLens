"""表达式指标 (FR-12 方式 b): 安全的四则运算求值, 不使用 eval.

操作数: 字段别名 (ALIASES) 或已注册指标名.
示例: "net_profit / revenue"  "(operate_cashflow - capex) / revenue"
"""

from __future__ import annotations

import ast
import operator

import pandas as pd

from bizlens.metrics import MetricContext

ALIASES: dict[str, tuple[str, str]] = {
    "revenue": ("income", "OPERATE_INCOME"),
    "operate_cost": ("income", "OPERATE_COST"),
    "net_profit": ("income", "NETPROFIT"),
    "operate_cashflow": ("cashflow", "NETCASH_OPERATE"),
    "capex": ("cashflow", "CONSTRUCT_LONG_ASSET"),
    "total_assets": ("balance", "TOTAL_ASSETS"),
    "total_liabilities": ("balance", "TOTAL_LIABILITIES"),
    "total_equity": ("balance", "TOTAL_EQUITY"),
}

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def _check_node(node: ast.AST) -> None:
    if isinstance(node, ast.Expression):
        _check_node(node.body)
    elif isinstance(node, ast.BinOp):
        if type(node.op) not in _OPS:
            raise ValueError(f"表达式仅支持 + - * /: {ast.dump(node.op)}")
        _check_node(node.left)
        _check_node(node.right)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        _check_node(node.operand)
    elif isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        pass
    elif isinstance(node, ast.Name):
        from bizlens.metrics import _REGISTRY

        if node.id not in ALIASES and node.id not in _REGISTRY:
            raise ValueError(f"未知操作数: {node.id}, 可用别名: {sorted(ALIASES)}")
    else:
        raise ValueError(f"表达式含不支持的语法: {ast.dump(node)}")


def validate_expression(expr: str) -> ast.Expression:
    tree = ast.parse(expr, mode="eval")
    _check_node(tree)
    return tree


def _eval(node: ast.AST, ctx: MetricContext) -> pd.Series | float:
    if isinstance(node, ast.Expression):
        return _eval(node.body, ctx)
    if isinstance(node, ast.BinOp):
        return _OPS[type(node.op)](_eval(node.left, ctx), _eval(node.right, ctx))
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, ctx)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.Constant):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id in ALIASES:
            statement, item = ALIASES[node.id]
            return ctx.get(statement, item)
        from bizlens.metrics import compute_series

        return compute_series(ctx.repo, ctx.code, node.id)
    raise ValueError(f"表达式含不支持的语法: {ast.dump(node)}")


def eval_expression(expr: str, ctx: MetricContext) -> pd.Series:
    tree = validate_expression(expr)
    result = _eval(tree, ctx)
    if not isinstance(result, pd.Series):
        raise ValueError("表达式结果必须是序列 (至少包含一个字段/指标操作数)")
    return result