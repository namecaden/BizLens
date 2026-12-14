"""序列数据处理管线 (UI-5/6 口径修正 · FEAT-1 变换链): 纯函数注册表.

口径类 (仅季频原生序列, 在重采样/阶梯展开之前应用):
- ttm:      TTM = 本期累计 + 上年年报 - 上年同期累计 (Q4 即年报); 缺基数 → NaN
- single_q: 单季 = 本期累计 - 上期累计 (Q1 即本期); 缺上期 → NaN
- yoy/qoq:  同比/环比增速 % (补齐季度网格, 缺季自然 NaN)

形态类 (任意频率, 重采样后按顺序应用):
- ma[:n] 移动平均 (默认 n=4) / ewm[:n] 指数平滑 (默认 span=4)
- normalize 归一化起点=100 / log 自然对数 (非正值 NaN) / diff 差分 / cumsum 累计
- winsorize 分位裁剪 (1%/99%)

默认口径 (get_series transforms=None 时自动应用):
利润表/现金流量表流量科目与 fcf 指标 → ["ttm"]; 资产负债表存量科目保持原值.
显式 transforms=[] 表示强制原始累计口径.
"""

from __future__ import annotations

import math
from typing import Callable

import pandas as pd

QUARTERLY_ONLY = {"ttm", "single_q", "yoy", "qoq"}

# 流量型计算指标 (默认 TTM); 比率/增速类指标不做口径变换
FLOW_METRICS = {"fcf"}


def to_ttm(s: pd.Series) -> pd.Series:
    """季频累计 → TTM. 与 ps_ttm_series 共用同一公式 (point-in-time 由调用方处理)."""
    if s.empty:
        return s
    s = s.sort_index()
    out: dict[pd.Timestamp, float] = {}
    for p, v in s.items():
        if pd.isna(v):
            continue
        if p.month == 12:
            out[p] = float(v)
        else:
            pa = s.get(pd.Timestamp(p.year - 1, 12, 31))
            ps_ = s.get(pd.Timestamp(p.year - 1, p.month, p.day))
            if pa is not None and ps_ is not None and not pd.isna(pa) and not pd.isna(ps_):
                out[p] = float(v + pa - ps_)
    return pd.Series({p: out.get(p, float("nan")) for p in s.index}, dtype=float, name=s.name)


def to_single_q(s: pd.Series) -> pd.Series:
    """季频累计 → 单季值. Q1 即本期; 其余 = 本期 - 同年上期, 缺上期 → NaN."""
    if s.empty:
        return s
    s = s.sort_index()
    out: dict[pd.Timestamp, float] = {}
    for p, v in s.items():
        if pd.isna(v):
            continue
        if p.month == 3:
            out[p] = float(v)
        else:
            prev_key = pd.Timestamp(p.year, p.month - 3, 1) + pd.offsets.MonthEnd(0)
            prev = s.get(prev_key)
            if prev is not None and not pd.isna(prev):
                out[p] = float(v - prev)
    return pd.Series({p: out.get(p, float("nan")) for p in s.index}, dtype=float, name=s.name)


def _quarter_grid(s: pd.Series) -> pd.Series:
    return s.sort_index().resample("QE").last()


def yoy(s: pd.Series) -> pd.Series:
    """同比增速 %: 补齐季度网格后与 4 个季度前对比."""
    if s.empty:
        return s
    full = _quarter_grid(s)
    return (full / full.shift(4) - 1.0) * 100.0


def qoq(s: pd.Series) -> pd.Series:
    """环比增速 %: 与上一季度对比."""
    if s.empty:
        return s
    full = _quarter_grid(s)
    return (full / full.shift(1) - 1.0) * 100.0


def ma(s: pd.Series, n: int = 4) -> pd.Series:
    return s.rolling(n, min_periods=1).mean()


def ewm(s: pd.Series, span: int = 4) -> pd.Series:
    return s.ewm(span=span, adjust=False).mean()


def normalize(s: pd.Series) -> pd.Series:
    """归一化: 首个有效值 = 100."""
    valid = s.dropna()
    if valid.empty or valid.iloc[0] == 0:
        return s
    return s / valid.iloc[0] * 100.0


def log(s: pd.Series) -> pd.Series:
    return s.map(lambda v: math.log(v) if pd.notna(v) and v > 0 else float("nan"))


def diff(s: pd.Series) -> pd.Series:
    return s.diff()


def cumsum(s: pd.Series) -> pd.Series:
    return s.cumsum()


def winsorize(s: pd.Series) -> pd.Series:
    """分位裁剪: 限制到 [1%, 99%] 分位, 抑制极端值."""
    valid = s.dropna()
    if valid.empty:
        return s
    lo, hi = valid.quantile(0.01), valid.quantile(0.99)
    return s.clip(lower=lo, upper=hi)


# 注册表: 基名 → (函数, 中文标签, 是否接受整数参数)
TRANSFORMS: dict[str, tuple[Callable, str, bool]] = {
    "ttm": (to_ttm, "TTM(滚动四季)", False),
    "single_q": (to_single_q, "单季", False),
    "yoy": (yoy, "同比%", False),
    "qoq": (qoq, "环比%", False),
    "ma": (ma, "移动平均", True),
    "ewm": (ewm, "指数平滑", True),
    "normalize": (normalize, "归一化(起点=100)", False),
    "log": (log, "对数", False),
    "diff": (diff, "差分", False),
    "cumsum": (cumsum, "累计", False),
    "winsorize": (winsorize, "分位裁剪(1/99%)", False),
}


def parse_token(token: str) -> tuple[str, int | None]:
    """'ma:8' → ('ma', 8); 'ttm' → ('ttm', None). 未知变换抛 ValueError."""
    base, _, arg = token.partition(":")
    if base not in TRANSFORMS:
        raise ValueError(f"未知数据变换: {token}, 可选: {sorted(TRANSFORMS)}")
    if arg:
        if not TRANSFORMS[base][2] or not arg.isdigit() or int(arg) < 1:
            raise ValueError(f"变换参数无效: {token} (仅 ma/ewm 支持正整数参数)")
        return base, int(arg)
    return base, None


def apply_transforms(s: pd.Series, tokens: list[str]) -> pd.Series:
    """按顺序应用变换链 (纯函数, 不修改入参)."""
    for token in tokens:
        base, arg = parse_token(token)
        func = TRANSFORMS[base][0]
        s = func(s, arg) if arg is not None else func(s)
    return s


def transform_label(token: str) -> str:
    base, arg = parse_token(token)
    label = TRANSFORMS[base][1]
    return f"{label}({arg})" if arg is not None else label


def default_transforms(statement: str | None = None, metric: str | None = None) -> list[str]:
    """默认口径: 流量类 (利润表/现金流量表/fcf) → TTM; 存量保持原值."""
    if statement in ("income", "cashflow"):
        return ["ttm"]
    if metric in FLOW_METRICS:
        return ["ttm"]
    return []