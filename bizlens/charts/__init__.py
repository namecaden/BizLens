"""图表层 (FR-07/14/16): 模板引擎 + 图表模块 + 内置预设."""

from bizlens.charts.engine import build_figure
from bizlens.charts.presets import BUILTIN_PRESETS, seed_builtin_mappings, seed_builtin_presets

__all__ = ["build_figure", "BUILTIN_PRESETS", "seed_builtin_presets", "seed_builtin_mappings"]