"""Windows 双击启动器: BizLens.bat → pythonw scripts/win_launch.py (无控制台窗口).

重复打开逻辑 (三层防护):
1. UI 已在运行 (Streamlit 健康检查 /_stcore/health 通过) → 只重开浏览器页面, 不启动第二实例;
2. 连点双击 / 两个启动器并发 → Windows 命名互斥锁保证只有一个启动 Streamlit,
   另一个等就绪后退出 (浏览器由第一个启动器打开, 不重复开标签页);
3. 竞争兜底: 自家 Streamlit 因端口被占退出, 但健康检查通过 (另一实例胜出) → 照常打开浏览器.

网页关闭但服务还在 → 启动器转为守护进程: 监测端口上的浏览器连接 (websocket),
页面全部关闭超过 ui_idle_grace 秒 (默认 60, config.toml [ui] idle_grace 可配, <=0 关闭)
自动结束服务, 避免无控制台后台残留; 宽限期内重开页面则继续服务.

首次使用自动建库 (等价 bizlens init); Streamlit 以 detached 后台进程运行,
日志写 data/ui_launch.log; 失败弹系统对话框 (pythonw 下无控制台可输出).
本模块跨平台可导入 (Windows 专属 API 均惰性调用), 便于单元测试.
"""

from __future__ import annotations

import os
import sys
import time
import webbrowser
from pathlib import Path

from bizlens.config import Settings, load_settings

_ERROR_ALREADY_EXISTS = 183
_MUTEX_NAME = "Local\\BizLensUILaunchMutex"


def health_ok(port: int, timeout: float = 1.0) -> bool:
    """Streamlit 健康检查: 端口已有实例在跑 → True."""
    import requests

    try:
        r = requests.get(f"http://127.0.0.1:{port}/_stcore/health", timeout=timeout)
        return r.status_code == 200 and r.text.strip() == "ok"
    except Exception:  # noqa: BLE001 - 连接拒绝/超时均视为未运行
        return False


def wait_ready(
    port: int,
    timeout: float = 60.0,
    interval: float = 0.5,
    proc=None,
    grace: float = 3.0,
) -> bool:
    """轮询健康检查直到就绪/超时.

    proc: 本启动器拉起的 Streamlit 子进程. 子进程退出后再给 grace 秒宽限
    (端口竞争时另一实例可能正在绑定), 宽限内仍未就绪 → 提前判失败, 不等满 timeout.
    """
    deadline = time.monotonic() + timeout
    dead_at: float | None = None
    while time.monotonic() < deadline:
        if health_ok(port):
            return True
        if proc is not None and dead_at is None and proc.poll() is not None:
            dead_at = time.monotonic()
        if dead_at is not None and time.monotonic() - dead_at > grace:
            return False
        time.sleep(interval)
    return health_ok(port)


def ensure_db(settings: Settings) -> None:
    """幂等初始化: 建库/迁移 + 播种内置预设/方案.

    OPEN-2: 库已存在也执行播种 (函数本身幂等) —— 代码升级后新增/更名的内置模板
    自动就位并清理废弃项, 用户模板不受影响, 无需手工 bizlens init.
    """
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    from bizlens.charts.presets import seed_builtin_mappings, seed_builtin_presets
    from bizlens.storage.db import make_engine
    from bizlens.storage.migrate import upgrade_to_head
    from bizlens.storage.repository import Repository

    upgrade_to_head(settings.db_url)
    repo = Repository(make_engine(settings.db_url))
    seed_builtin_presets(repo)
    seed_builtin_mappings(repo)


def start_streamlit(settings: Settings):
    """后台 detached 拉起 Streamlit (headless, 浏览器由本启动器统一打开)."""
    import subprocess

    root = Path(__file__).resolve().parent.parent
    app = root / "bizlens" / "ui" / "app.py"
    python = Path(sys.executable)
    # 子进程用 pythonw (GUI 子系统) 避免弹出控制台窗口; 缺失时回退 python.exe
    exe = python.with_name("pythonw.exe")
    if exe.exists():
        python = exe
    env = dict(os.environ)
    env["BIZLENS_DATA_DIR"] = str(settings.data_dir.resolve())
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    # OPEN-6: 受限账户系统 TEMP 不可写 → 回退 data_dir/tmp (TMP/TEMP/TMPDIR 一并注入子进程)
    from bizlens.storage.db import ensure_writable_tempdir

    ensure_writable_tempdir(settings.data_dir)
    env.update({k: os.environ[k] for k in ("TMPDIR", "TEMP", "TMP") if k in os.environ})
    log = open(settings.data_dir / "ui_launch.log", "ab")  # noqa: SIM115 - 子进程继承句柄
    # CREATE_NO_WINDOW|NEW_PROCESS_GROUP: 不弹控制台窗口, 且脱离调用方控制台
    flags = 0x08000000 | 0x00000200 if os.name == "nt" else 0
    return subprocess.Popen(
        [str(python), "-m", "streamlit", "run", str(app),
         "--server.port", str(settings.ui_port), "--server.headless", "true",
         # 关闭匿名统计: Streamlit 启动会写 ~/.streamlit/machine_id_v4, 受限账户/重定向
         # 用户目录不可写时会导致新会话消息创建失败 (每次 rerun 报错退出)
         "--browser.gatherUsageStats=false"],
        cwd=str(root), env=env,
        stdout=log, stderr=log, stdin=subprocess.DEVNULL,
        creationflags=flags,
    )


def _parse_netstat_windows(text: str, port: int) -> bool:
    """Windows `netstat -ano` 输出 → 本地端口上是否有 ESTABLISHED 客户端连接."""
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0].upper() == "TCP" and parts[3].upper() == "ESTABLISHED":
            if parts[1].rsplit(":", 1)[-1] == str(port):  # 兼容 IPv6 [::1]:port
                return True
    return False


def _parse_proc_net(text: str, port: int) -> bool:
    """Linux /proc/net/tcp{,6} → 本地端口上是否有 ESTABLISHED (st=01) 连接."""
    hex_port = f"{port:04X}"
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 4 and parts[3] == "01" and parts[1].split(":")[-1].upper() == hex_port:
            return True
    return False


def has_client_connections(port: int) -> bool:
    """端口上是否有浏览器连接 (Streamlit 页面开着 = 长连 websocket).

    探测失败保守返回 True (宁可漏回收, 不可误杀正在看的页面).
    """
    import subprocess

    if os.name == "nt":
        try:
            # 不能加 -p tcp: 它只列 IPv4 连接, 浏览器走 localhost 时会连 [::1] (IPv6),
            # 探测不到 → watchdog 误判页面全关, 长时间同步中途把服务回收 (同步"崩溃")
            # CREATE_NO_WINDOW: pythonw 是 GUI 进程, 直接起 netstat(控制台程序) 会每 2 秒
            # 弹一次黑色控制台窗口; 必须传隐藏标志 (守护进程每 2 秒探测一次)
            out = subprocess.run(
                ["netstat", "-ano"], capture_output=True, text=True, timeout=10,
                creationflags=0x08000000,  # CREATE_NO_WINDOW
            ).stdout
        except Exception:  # noqa: BLE001
            return True
        return _parse_netstat_windows(out, port)
    proc_tcp = Path("/proc/net/tcp")
    if proc_tcp.exists():
        for name in ("tcp", "tcp6"):
            p = Path(f"/proc/net/{name}")
            if p.exists() and _parse_proc_net(p.read_text(), port):
                return True
        return False
    try:  # 无 /proc (macOS 等) → netstat 兜底
        out = subprocess.run(["netstat", "-an"], capture_output=True, text=True, timeout=10).stdout
    except Exception:  # noqa: BLE001
        return True
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and "ESTABLISHED" in parts and (
            parts[3].endswith(f".{port}") or parts[3].endswith(f":{port}")
        ):
            return True
    return False


def _stop_service(proc) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except Exception:  # noqa: BLE001 - terminate 无效则强杀
        proc.kill()


def watch_until_idle(
    port: int,
    proc,
    idle_grace: float,
    interval: float = 2.0,
    startup_grace: float = 300.0,
) -> None:
    """守护: 浏览器全部关闭超过 idle_grace 秒 → 结束服务 (避免无控制台后台残留).

    OPEN-7: 首次连接宽限与空闲回收分开计时 —— 浏览器尚未连上过 (首次双击启动慢/
    被杀) 时, startup_grace (默认 5 分钟) 内不回收; 曾连接成功后再全关, 才按
    idle_grace 倒计时. 宽限期内重开页面 (连接恢复) → 计时重置; 服务自行退出 → 守护结束.
    """
    start = time.monotonic()
    ever_connected = False
    idle_since: float | None = None
    while proc.poll() is None:
        now = time.monotonic()
        if has_client_connections(port):
            ever_connected = True
            idle_since = None
        elif ever_connected:
            if idle_since is None:
                idle_since = now
            elif now - idle_since >= idle_grace:
                _stop_service(proc)
                return
        elif now - start >= startup_grace:
            _stop_service(proc)  # 从未有浏览器连上, 超过启动宽限 → 回收
            return
        time.sleep(interval)


def acquire_launch_mutex() -> tuple[object, bool]:
    """Windows 命名互斥锁: 返回 (句柄, 是否已有其他启动器持锁). 非 Windows 恒未持锁."""
    if os.name != "nt":
        return None, False
    import ctypes
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = wintypes.HANDLE
    k.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    handle = k.CreateMutexW(None, False, _MUTEX_NAME)
    return handle, ctypes.get_last_error() == _ERROR_ALREADY_EXISTS


def release_mutex(handle: object) -> None:
    if handle is None or os.name != "nt":
        return
    import ctypes

    ctypes.windll.kernel32.CloseHandle(handle)


def show_error(msg: str) -> None:
    """失败提示: Windows 弹系统对话框 (pythonw 无控制台); 其他平台打印 stderr."""
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, msg, "BizLens", 0x10)
    else:
        print(msg, file=sys.stderr)


def main() -> int:
    settings = load_settings()
    port = settings.ui_port
    url = f"http://localhost:{port}"

    # 1) 已在运行 → 只重开浏览器页面
    if health_ok(port):
        webbrowser.open(url)
        return 0

    # 2) 并发双击 → 仅持锁者启动, 其余等就绪即退 (不重复开标签页)
    handle, already = acquire_launch_mutex()
    if already:
        if not wait_ready(port, timeout=90.0):
            show_error(f"UI 启动超时 (端口 {port}), 请查看日志: {settings.data_dir / 'ui_launch.log'}")
            return 1
        return 0

    # 3) 冷启动: 建库兜底 → 后台拉起 → 等就绪 → 开浏览器 → 守护 (页面全关自动回收)
    try:
        ensure_db(settings)
        proc = start_streamlit(settings)
        ready = wait_ready(port, proc=proc)
    except Exception as exc:  # noqa: BLE001 - 启动器兜底, 弹窗提示而非静默失败
        show_error(f"UI 启动失败: {exc}\n请查看日志: {settings.data_dir / 'ui_launch.log'}")
        return 1
    finally:
        release_mutex(handle)  # 启动阶段结束即释放锁 (守护期间再双击应走"重开页面"分支)
    if not ready:
        show_error(
            f"UI 启动失败 (端口 {port})。\n"
            f"请查看日志: {settings.data_dir / 'ui_launch.log'}\n"
            f"常见原因: 端口被其他程序占用 (config.toml [ui] port 可改)、依赖未装全。"
        )
        return 1
    webbrowser.open(url)
    if settings.ui_idle_grace > 0:
        watch_until_idle(port, proc, settings.ui_idle_grace)
    return 0


if __name__ == "__main__":
    sys.exit(main())