"""用户自定义指标目录 (FR-12 方式 a).

在本目录新增 .py 文件即可自动加载, 示例:

    # my_metrics.py
    from bizlens.metrics import register_metric

    @register_metric("my_margin", "我的利润率", "%")
    def my_margin(ctx):
        return ctx.get("income", "NETPROFIT") / ctx.get("income", "OPERATE_INCOME") * 100

注册后自动进入 UI 序列选择器与统计卡片, 无需改框架.
"""

import importlib
import pkgutil
from pathlib import Path

for _mod in pkgutil.iter_modules([str(Path(__file__).parent)]):
    importlib.import_module(f"{__name__}.{_mod.name}")