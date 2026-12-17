"""BizLens CLI: init / status / add / remove / list / fetch / sync / export / ui.

CLI = 数据的搬运工 (FR-08), 不含分析类命令.
"""

from __future__ import annotations

import os
import sys
import tempfile
from typing import Optional

import typer

from bizlens.config import Settings, load_settings
from bizlens.pipeline import DATA_TYPES, fetch_and_store
from bizlens.sources.akshare_source import AkshareSource
from bizlens.sources.base import DataSource
from bizlens.storage.db import ensure_writable_tempdir, make_engine
from bizlens.storage.migrate import current_revision, ensure_schema, head_revision, upgrade_to_head
from bizlens.storage.repository import Repository

app = typer.Typer(help="BizLens - A股上市公司财报与业务分析工具 (数据管理 CLI)", no_args_is_help=True)


def _reconfigure_stdio(stream) -> None:  # noqa: ANN001
    """ENV-4: GBK 控制台 (Windows cp936) 下 emoji 输出不再 UnicodeEncodeError."""
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError, OSError):
        pass  # 非 TextIOWrapper (如测试捕获流) 不支持 reconfigure, 跳过


def _preflight_tempdir(settings: Settings) -> None:
    """ENV-2: sync 前预检临时目录可写性, 不可写时一条明确提示 (避免误判为接口抖动)."""
    before = tempfile.gettempdir()
    ok = ensure_writable_tempdir(settings.data_dir)
    if ok is None:
        typer.echo("❌ 系统临时目录不可写, 且数据目录兜底也失败, 无法写入财报大数据.")
        typer.echo(f"   当前 TEMP: {before}")
        typer.echo("   请先设置可写临时目录再重试, 例如: set TEMP=D:\\tmp && set TMP=D:\\tmp")
        raise typer.Exit(code=1)
    if ok != before:
        typer.echo(f"⚠️ 系统临时目录不可写 ({before}), 已自动改用: {ok}")


def get_source(settings: Settings) -> DataSource:
    """数据源工厂 (测试中可替换)."""
    return AkshareSource(interval=settings.fetch_interval, retries=settings.fetch_retries)


def _repo(settings: Settings) -> Repository:
    ensure_schema(settings.db_url)
    return Repository(make_engine(settings.db_url))


@app.command()
def init() -> None:
    """一键建库 + 迁移到最新 schema + 播种内置图表预设."""
    settings = load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    upgrade_to_head(settings.db_url)
    from bizlens.charts.presets import seed_builtin_mappings, seed_builtin_presets

    repo = Repository(make_engine(settings.db_url))
    seeded = seed_builtin_presets(repo)
    seeded_mappings = seed_builtin_mappings(repo)
    typer.echo(f"✅ 数据库已就绪: {settings.db_path}")
    typer.echo(f"   schema 版本: {current_revision(settings.db_url)} (最新: {head_revision()})")
    if seeded:
        typer.echo(f"   内置图表预设: 新增 {seeded} 个")
    if seeded_mappings:
        typer.echo(f"   内置科目合并方案: 新增 {seeded_mappings} 个")


@app.command()
def status() -> None:
    """解析/检视数据库: 版本、数据量、覆盖区间、最近同步."""
    settings = load_settings()
    if not settings.db_path.exists():
        typer.echo("⚠️ 数据库不存在, 请先运行: bizlens init")
        raise typer.Exit(code=1)
    ensure_schema(settings.db_url)
    repo = Repository(make_engine(settings.db_url))
    summary = repo.summary()
    typer.echo(f"数据库: {settings.db_path}")
    typer.echo(f"schema: {current_revision(settings.db_url)} (最新: {head_revision()})")
    typer.echo("数据量: " + ", ".join(f"{k}={v}" for k, v in summary["counts"].items()))
    typer.echo("")
    if not summary["companies"]:
        typer.echo("关注清单为空, 使用 bizlens add <代码> 添加公司")
    for c in summary["companies"]:
        fin = c["financial_coverage"]
        q = c["quotes_coverage"]
        typer.echo(f"  {c['code']} {c['name']} [{c['industry']}]")
        typer.echo(f"    财报覆盖: {fin[0] or '-'} ~ {fin[1] or '-'}   行情覆盖: {q[0] or '-'} ~ {q[1] or '-'}")
        typer.echo(f"    最近成功同步: {c['last_success'] or '从未'}")
    typer.echo("")
    typer.echo("最近同步/导入记录:")
    for log in repo.fetch_log_recent(10):
        typer.echo(
            f"  [{log.created_at:%Y-%m-%d %H:%M}] {log.code} {log.data_type} "
            f"{log.status} +{log.rows_added}/~{log.rows_updated} {log.message[:80]}"
        )


@app.command()
def add(codes: list[str]) -> None:
    """添加公司到关注清单 (自动获取名称/行业, 失败不阻塞)."""
    settings = load_settings()
    repo = _repo(settings)
    source = get_source(settings)
    for code in codes:
        if not repo.watchlist_add(code):
            typer.echo(f"· {code} 已在清单中")
            continue
        try:
            info = source.stock_info(code)
            repo.stock_upsert(code, info.name, info.industry)
            typer.echo(f"✅ 已添加 {code} {info.name} [{info.industry}]")
        except Exception as exc:  # noqa: BLE001
            repo.stock_upsert(code)
            typer.echo(f"✅ 已添加 {code} (名称获取失败: {str(exc)[:80]}, 可稍后 sync 补全)")


@app.command()
def remove(codes: list[str]) -> None:
    """从关注清单移除公司 (已入库数据保留)."""
    settings = load_settings()
    repo = _repo(settings)
    for code in codes:
        if repo.watchlist_remove(code):
            typer.echo(f"✅ 已移除 {code}")
        else:
            typer.echo(f"· {code} 不在清单中")


@app.command("list")
def list_() -> None:
    """列出关注清单."""
    settings = load_settings()
    repo = _repo(settings)
    codes = repo.watchlist_list()
    if not codes:
        typer.echo("关注清单为空")
        return
    for code in codes:
        stock = repo.stock_get(code)
        typer.echo(f"  {code}  {stock.name if stock else ''}")


@app.command()
def fetch(
    code: str,
    type_: str = typer.Option("all", "--type", help="financial / quotes / segments / filings / all"),
) -> None:
    """抓取指定公司数据 (可指定类型)."""
    settings = load_settings()
    repo = _repo(settings)
    source = get_source(settings)
    types = DATA_TYPES if type_ == "all" else (type_,)
    for data_type in types:
        try:
            added, updated = fetch_and_store(repo, source, code, data_type)
            typer.echo(f"✅ {code} {data_type}: 新增 {added}, 更新 {updated}")
        except Exception as exc:  # noqa: BLE001
            typer.echo(f"❌ {code} {data_type} 失败: {str(exc)[:120]}")
            raise typer.Exit(code=1)


@app.command()
def sync(
    code: Optional[list[str]] = typer.Option(None, "--code", help="仅同步指定公司, 默认清单全部"),
) -> None:
    """增量更新: 默认同步关注清单内全部公司, 单点失败不中断."""
    settings = load_settings()
    _preflight_tempdir(settings)
    repo = _repo(settings)
    source = get_source(settings)
    codes = code if code else repo.watchlist_list()
    if not codes:
        typer.echo("关注清单为空, 使用 bizlens add <代码> 添加公司")
        raise typer.Exit(code=1)
    failed = 0
    for c in codes:
        for data_type in DATA_TYPES:
            try:
                added, updated = fetch_and_store(repo, source, c, data_type)
                typer.echo(f"✅ {c} {data_type}: 新增 {added}, 更新 {updated}")
            except Exception as exc:  # noqa: BLE001
                failed += 1
                typer.echo(f"❌ {c} {data_type} 失败: {str(exc)[:120]}")
    if failed:
        typer.echo(f"⚠️ 完成, 但有 {failed} 项失败 (详见 bizlens status)")
        raise typer.Exit(code=1)
    typer.echo("✅ 同步完成")


@app.command()
def export(
    dest: Optional[str] = typer.Option(None, "--dest", help="快照输出路径 (默认 data/export/bizlens_日期.db)"),
    csv: bool = typer.Option(False, "--csv", help="同时导出三张数据表 CSV (快照同名目录)"),
) -> None:
    """数据 export (M4): SQLite 在线备份快照, 换机拷贝即用; 可选附 CSV.

    使用 sqlite3 backup API, WAL 模式下也能得到一致快照 (无需停 UI).
    """
    import sqlite3
    from datetime import date
    from pathlib import Path

    import pandas as pd

    settings = load_settings()
    if not settings.db_path.exists():
        typer.echo("⚠️ 数据库不存在, 请先运行: bizlens init")
        raise typer.Exit(code=1)
    ensure_schema(settings.db_url)  # 快照前先迁移到最新 schema, 保证换机即用
    target = Path(dest) if dest else settings.data_dir / "export" / f"bizlens_{date.today():%Y%m%d}.db"
    target.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(settings.db_path))
    dst = sqlite3.connect(str(target))
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()

    snap_repo = Repository(make_engine(f"sqlite:///{target}"))
    summary = snap_repo.summary()
    typer.echo(f"✅ 快照已导出: {target}")
    typer.echo("   数据量: " + ", ".join(f"{k}={v}" for k, v in summary["counts"].items()))
    typer.echo("   换机使用: 拷贝该文件到新机器 data/bizlens.db (或改 config.toml data_dir)")
    if csv:
        csv_dir = target.with_suffix("")
        csv_dir.mkdir(parents=True, exist_ok=True)
        for table in ("financial_items", "market_quotes", "business_segments"):
            df = pd.read_sql(f"SELECT * FROM {table}", snap_repo.engine)
            out = csv_dir / f"{table}.csv"
            df.to_csv(out, index=False, encoding="utf-8-sig")
            typer.echo(f"   CSV: {out} ({len(df)} 行)")
    snap_repo.engine.dispose()


@app.command()
def ui() -> None:
    """启动 Streamlit UI (数据管理 / 四图工作台 / 报告导出 / 估值备忘录), 自动打开浏览器."""
    import subprocess
    import sys
    import threading
    import webbrowser
    from pathlib import Path

    settings = load_settings()
    if not settings.db_path.exists():
        typer.echo("⚠️ 数据库不存在, 先自动初始化…")
        init()
    app_path = Path(__file__).resolve().parent.parent / "ui" / "app.py"
    project_root = app_path.parents[2]  # .streamlit/config.toml 主题从 cwd 读取
    env = dict(os.environ)
    env["BIZLENS_DATA_DIR"] = str(settings.data_dir.resolve())
    url = f"http://localhost:{settings.ui_port}"
    typer.echo(f"🚀 启动 UI: {url} (自动打开浏览器, Ctrl+C 退出)")
    timer = threading.Timer(2.0, webbrowser.open, args=(url,))
    timer.daemon = True
    timer.start()
    raise typer.Exit(
        subprocess.call(
            [sys.executable, "-m", "streamlit", "run", str(app_path),
             "--server.port", str(settings.ui_port), "--server.headless", "true"],
            env=env, cwd=str(project_root),
        )
    )


def main() -> None:
    _reconfigure_stdio(sys.stdout)
    _reconfigure_stdio(sys.stderr)
    app()


if __name__ == "__main__":
    main()