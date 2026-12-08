"""配置加载: config.toml + 环境变量覆盖.

优先级: 环境变量 > config.toml > 默认值
环境变量: BIZLENS_CONFIG(配置文件路径), BIZLENS_DATA_DIR(数据目录)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python 3.10
    import tomli as tomllib


@dataclass
class Settings:
    data_dir: Path = Path("data")
    fetch_interval: float = 0.5
    fetch_retries: int = 2
    ui_port: int = 8501
    metric_expressions: dict[str, str] = field(default_factory=dict)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "bizlens.db"

    @property
    def db_url(self) -> str:
        return f"sqlite:///{self.db_path}"


def load_settings(config_file: str | Path | None = None) -> Settings:
    """加载配置. 配置文件查找顺序: 显式参数 > BIZLENS_CONFIG > ./config.toml."""
    settings = Settings()

    path: Path | None = None
    if config_file is not None:
        path = Path(config_file)
    elif os.environ.get("BIZLENS_CONFIG"):
        path = Path(os.environ["BIZLENS_CONFIG"])
    elif Path("config.toml").exists():
        path = Path("config.toml")

    if path is not None and path.exists():
        with path.open("rb") as f:
            data = tomllib.load(f)
        if "data_dir" in data:
            settings.data_dir = Path(data["data_dir"])
        if "fetch_interval" in data:
            settings.fetch_interval = float(data["fetch_interval"])
        if "fetch_retries" in data:
            settings.fetch_retries = int(data["fetch_retries"])
        if "ui" in data and "port" in data["ui"]:
            settings.ui_port = int(data["ui"]["port"])
        if "metrics" in data:
            settings.metric_expressions = {str(k): str(v) for k, v in data["metrics"].items()}

    if os.environ.get("BIZLENS_DATA_DIR"):
        settings.data_dir = Path(os.environ["BIZLENS_DATA_DIR"])

    return settings