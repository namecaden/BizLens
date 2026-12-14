"""引擎工厂: SQLite + WAL + busy_timeout (FR-02 并发安全).

ENV-2 加固 (Windows 受限环境):
- PRAGMA temp_store=MEMORY: 大语句临时数据走内存, 不依赖系统 TEMP;
- 建引擎前探测系统临时目录可写性, 不可写自动回退到数据库所在目录下的 tmp/
  (进程级 TMPDIR/TEMP/TMP 兜底, 不改系统环境变量).
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine


def _tempdir_writable(path: str) -> bool:
    """探测目录可写性: 实际创建并删除一个临时文件."""
    try:
        probe = Path(path)
        probe.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix="bizlens_probe_", dir=str(probe))
        os.close(fd)
        os.unlink(name)
        return True
    except OSError:
        return False


def ensure_writable_tempdir(fallback_dir: Path | str | None = None) -> str | None:
    """返回可用的临时目录; 系统 TEMP 不可写时回退 fallback_dir/tmp.

    两者均不可写返回 None (调用方应给出明确提示, 而非让 SQLite 报
    'unable to open database file' 误导为接口/数据问题).
    """
    current = tempfile.gettempdir()
    if _tempdir_writable(current):
        return current
    if fallback_dir is not None:
        fb = Path(fallback_dir) / "tmp"
        if _tempdir_writable(str(fb)):
            tempfile.tempdir = str(fb)
            for var in ("TMPDIR", "TEMP", "TMP"):
                os.environ[var] = str(fb)
            return str(fb)
    return None


def make_engine(db_url: str, echo: bool = False) -> Engine:
    if db_url.startswith("sqlite:///") and ":memory:" not in db_url:
        db_file = db_url[len("sqlite:///"):]
        ensure_writable_tempdir(Path(db_file).parent)
    engine = create_engine(db_url, echo=echo)

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_conn, _record):  # noqa: ANN001
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.close()

    return engine