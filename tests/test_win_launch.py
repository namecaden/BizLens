"""Windows 双击启动器测试: 重复打开三层防护 / 健康检查 / 就绪轮询 / 自动建库.

跨平台运行 (Linux CI): Windows 专属 API (mutex/MessageBox) 全部 mock.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from bizlens.config import Settings

_SPEC = importlib.util.spec_from_file_location(
    "win_launch", Path(__file__).resolve().parent.parent / "scripts" / "win_launch.py"
)
win = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(win)


class _FakeProc:
    def __init__(self, returncode=None):
        self._rc = returncode

    def poll(self):
        return self._rc


class _WatchProc:
    """守护测试用: 一直存活, 记录 terminate/wait/kill."""

    def __init__(self):
        self.terminated = 0
        self.killed = 0

    def poll(self):
        return None

    def terminate(self):
        self.terminated += 1

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.killed += 1


class _Recorder:
    def __init__(self):
        self.opens: list[str] = []
        self.errors: list[str] = []
        self.released: list = []
        self.started = 0
        self.watches: list = []


@pytest.fixture
def env(tmp_path, monkeypatch):
    settings = Settings(data_dir=tmp_path / "data", ui_port=8599)
    rec = _Recorder()
    monkeypatch.setattr(win, "load_settings", lambda *a, **k: settings)
    monkeypatch.setattr(win.webbrowser, "open", lambda url: rec.opens.append(url) or True)
    monkeypatch.setattr(win, "show_error", lambda msg: rec.errors.append(msg))
    monkeypatch.setattr(win, "release_mutex", lambda h: rec.released.append(h))
    monkeypatch.setattr(win, "ensure_db", lambda s: None)
    monkeypatch.setattr(win, "watch_until_idle",
                        lambda port, proc, grace, **k: rec.watches.append((port, grace)))
    monkeypatch.setattr(win.time, "sleep", lambda s: None)

    def _start(s):
        rec.started += 1
        return _FakeProc(None)

    monkeypatch.setattr(win, "start_streamlit", _start)
    return settings, rec


def _mutex(monkeypatch, already: bool):
    handle = object()
    monkeypatch.setattr(win, "acquire_launch_mutex", lambda: (handle, already))
    return handle


# ---------------------------------------------------------------- main 流程

def test_already_running_only_opens_browser(env, monkeypatch):
    """UI 已在运行 → 只重开浏览器页, 不启动第二实例, 不碰互斥锁."""
    settings, rec = env
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: True)
    monkeypatch.setattr(win, "acquire_launch_mutex", lambda: pytest.fail("不应取锁"))
    assert win.main() == 0
    assert rec.opens == [f"http://localhost:{settings.ui_port}"]
    assert rec.started == 0


def test_cold_start_launches_then_opens(env, monkeypatch):
    settings, rec = env
    health = iter([False, True])
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: next(health))
    handle = _mutex(monkeypatch, already=False)
    assert win.main() == 0
    assert rec.started == 1
    assert rec.opens == [f"http://localhost:{settings.ui_port}"]
    assert rec.released == [handle]  # 启动阶段结束即释放锁
    assert rec.watches == [(settings.ui_port, settings.ui_idle_grace)]  # 转入守护


def test_cold_start_idle_grace_disabled(env, monkeypatch):
    """idle_grace<=0 → 不守护 (服务常驻)."""
    settings, rec = env
    settings.ui_idle_grace = 0
    health = iter([False, True])
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: next(health))
    _mutex(monkeypatch, already=False)
    assert win.main() == 0
    assert rec.opens and rec.watches == []


def test_second_launcher_waits_without_tab(env, monkeypatch):
    """并发双击: 未持锁者等就绪即退, 不启动 Streamlit 也不重复开标签页."""
    settings, rec = env
    health = iter([False, False, True])
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: next(health))
    _mutex(monkeypatch, already=True)
    assert win.main() == 0
    assert rec.started == 0
    assert rec.opens == []


def test_second_launcher_timeout_reports(env, monkeypatch):
    settings, rec = env
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: False)
    _mutex(monkeypatch, already=True)
    monkeypatch.setattr(win, "wait_ready", lambda *a, **k: False)
    assert win.main() == 1
    assert rec.errors and "超时" in rec.errors[0]
    assert rec.opens == []


def test_race_child_dies_but_other_instance_wins(env, monkeypatch):
    """端口竞争: 自家 Streamlit 退出 (端口被占) 但健康检查通过 → 照常开浏览器."""
    settings, rec = env
    health = iter([False, False, True])
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: next(health))
    _mutex(monkeypatch, already=False)
    monkeypatch.setattr(win, "start_streamlit", lambda s: _FakeProc(1))  # 立即退出
    assert win.main() == 0
    assert rec.opens == [f"http://localhost:{settings.ui_port}"]


def test_startup_failure_shows_error_and_releases(env, monkeypatch):
    settings, rec = env
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: False)
    handle = _mutex(monkeypatch, already=False)
    monkeypatch.setattr(win, "wait_ready", lambda *a, **k: False)
    assert win.main() == 1
    assert rec.errors and "启动失败" in rec.errors[0]
    assert rec.opens == []
    assert rec.released == [handle]


def test_ensure_db_exception_shows_error(env, monkeypatch):
    settings, rec = env
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: False)
    _mutex(monkeypatch, already=False)

    def boom(s):
        raise RuntimeError("disk full")

    monkeypatch.setattr(win, "ensure_db", boom)
    assert win.main() == 1
    assert rec.errors and "disk full" in rec.errors[0]


# ---------------------------------------------------------------- wait_ready

def test_wait_ready_timeout(monkeypatch):
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: False)
    assert win.wait_ready(8599, timeout=0.1, interval=0.02) is False


def test_wait_ready_becomes_healthy(monkeypatch):
    health = iter([False, False, True])
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: next(health))
    assert win.wait_ready(8599, timeout=2, interval=0.01) is True


def test_wait_ready_dead_child_early_fail(monkeypatch):
    """子进程已死且宽限内未就绪 → 提前失败, 不等满 timeout."""
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: False)
    assert win.wait_ready(8599, timeout=30, interval=0.01, proc=_FakeProc(1), grace=0.05) is False


def test_wait_ready_dead_child_grace_win(monkeypatch):
    """子进程死于端口竞争, 宽限内另一实例就绪 → True."""
    health = iter([False, False, True])
    monkeypatch.setattr(win, "health_ok", lambda port, timeout=1.0: next(health))
    assert win.wait_ready(8599, timeout=2, interval=0.01, proc=_FakeProc(1), grace=5) is True


# ---------------------------------------------------------------- health_ok

class _Resp:
    def __init__(self, status, text):
        self.status_code = status
        self.text = text


def test_health_ok_variants(monkeypatch):
    import requests

    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(200, "ok"))
    assert win.health_ok(8599) is True
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(200, "<html>"))
    assert win.health_ok(8599) is False  # 端口被非 Streamlit 程序占用
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(404, ""))
    assert win.health_ok(8599) is False

    def boom(*a, **k):
        raise ConnectionError("refused")

    monkeypatch.setattr(requests, "get", boom)
    assert win.health_ok(8599) is False


# ---------------------------------------------------------------- ensure_db

def test_ensure_db_creates_and_seeds(tmp_path):
    settings = Settings(data_dir=tmp_path / "data", ui_port=8599)
    assert not settings.db_path.exists()
    win.ensure_db(settings)
    assert settings.db_path.exists()
    from bizlens.storage.db import make_engine
    from bizlens.storage.repository import Repository

    from bizlens.charts.presets import BUILTIN_PRESETS

    repo = Repository(make_engine(settings.db_url))
    assert len(repo.preset_list()) == len(BUILTIN_PRESETS)  # 内置预设已播种
    repo.preset_save("我的模板", {"series": []})
    win.ensure_db(settings)  # OPEN-2: 库已存在也幂等播种 (不覆盖用户模板)
    assert len(repo.preset_list()) == len(BUILTIN_PRESETS) + 1
    assert repo.preset_get("我的模板") is not None


def test_ensure_db_upgrades_old_builtin_presets(tmp_path):
    """OPEN-2: 旧库 (只有迁移无播种 / 含废弃内置名) → ensure_db 自动升级内置模板."""
    settings = Settings(data_dir=tmp_path / "data", ui_port=8599)
    settings.data_dir.mkdir(parents=True)
    from bizlens.storage.db import make_engine
    from bizlens.storage.migrate import upgrade_to_head
    from bizlens.storage.repository import Repository

    upgrade_to_head(settings.db_url)  # 只建 schema, 不播种
    repo = Repository(make_engine(settings.db_url))
    repo.preset_save("价格vs营收(近8年)", {"range": "8y", "series": []}, builtin=True)
    assert len(repo.preset_list()) == 1
    win.ensure_db(settings)
    assert repo.preset_get("价格vs营收(近8年)") is None  # 废弃内置清理
    assert repo.preset_get("价格vs营收") is not None
    assert repo.preset_get("PB估值分析") is not None
    from bizlens.charts.presets import BUILTIN_PRESETS

    assert len(repo.preset_list()) == len(BUILTIN_PRESETS)


# ---------------------------------------------------------------- 连接探测解析

_NETSTAT_WIN = """
活动连接

  协议  本地地址          外部地址        状态           PID
  TCP    0.0.0.0:8501           0.0.0.0:0              LISTENING       4321
  TCP    127.0.0.1:8501         127.0.0.1:52344        ESTABLISHED     4321
  TCP    127.0.0.1:52344        127.0.0.1:8501         ESTABLISHED     9999
  TCP    127.0.0.1:8502         127.0.0.1:52345        ESTABLISHED     5555
"""


def test_parse_netstat_windows():
    assert win._parse_netstat_windows(_NETSTAT_WIN, 8501) is True
    assert win._parse_netstat_windows(_NETSTAT_WIN, 8502) is True
    assert win._parse_netstat_windows(_NETSTAT_WIN, 8503) is False  # 无连接端口
    # 仅 LISTENING (服务在但页面全关) → False
    listening_only = "  TCP    0.0.0.0:8501    0.0.0.0:0    LISTENING    4321\n"
    assert win._parse_netstat_windows(listening_only, 8501) is False
    # IPv6 本地地址
    v6 = "  TCP    [::1]:8501    [::1]:52344    ESTABLISHED    4321\n"
    assert win._parse_netstat_windows(v6, 8501) is True


_PROC_NET = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 00000000:2135 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 12345
   1: 0100007F:2135 0100007F:CC90 01 00000000:00000000 00:00000000 00000000  1000        0 12346
"""


def test_parse_proc_net():
    assert win._parse_proc_net(_PROC_NET, 8501) is True  # 0x2135 = 8501, st=01
    assert win._parse_proc_net(_PROC_NET, 8502) is False
    listening_only = _PROC_NET.replace("01 00000000", "0A 00000000")
    assert win._parse_proc_net(listening_only, 8501) is False  # 仅 LISTENING


def test_has_client_connections_probe_covers_ipv6(monkeypatch):
    """watchdog 探测必须覆盖 IPv6: 浏览器走 localhost 会连 [::1],
    netstat -p tcp 只能看到 IPv4 → 会误判无连接, 在长同步中途回收服务."""
    import subprocess

    monkeypatch.setattr(win.os, "name", "nt")
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = list(args)
        captured["kwargs"] = kwargs

        class R:
            stdout = "  TCP    [::1]:8501    [::1]:52344    ESTABLISHED    4321\n"

        return R()

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert win.has_client_connections(8501) is True
    assert captured["args"] == ["netstat", "-ano"]  # 不带 -p tcp (会漏 IPv6)
    # pythonw 下必须传 CREATE_NO_WINDOW, 否则每 2 秒探测都会闪一个控制台窗口
    assert captured["kwargs"].get("creationflags") == 0x08000000


def test_has_client_connections_probe_failure_conservative(monkeypatch):
    """探测失败 → 保守视为有连接 (不误杀正在看的页面)."""
    import subprocess

    monkeypatch.setattr(win.os, "name", "nt")

    def boom(*a, **k):
        raise OSError("netstat missing")

    monkeypatch.setattr(subprocess, "run", boom)
    assert win.has_client_connections(8501) is True


# ---------------------------------------------------------------- 守护 (页面全关自动回收)

def test_watch_kills_after_grace(monkeypatch):
    """从未有浏览器连上 → 超过启动宽限回收 (OPEN-7)."""
    monkeypatch.setattr(win, "has_client_connections", lambda port: False)
    proc = _WatchProc()
    win.watch_until_idle(8599, proc, idle_grace=0.05, interval=0.01, startup_grace=0.05)
    assert proc.terminated == 1 and proc.killed == 0


def test_watch_never_connected_within_startup_grace(monkeypatch):
    """OPEN-7: 浏览器还没连上 (启动慢) → 启动宽限内不回收刚起的服务."""
    monkeypatch.setattr(win, "has_client_connections", lambda port: False)

    class _DieAfter:
        def __init__(self, n):
            self.n = n
            self.terminated = 0

        def poll(self):
            self.n -= 1
            return None if self.n > 0 else 0

        def terminate(self):
            self.terminated += 1

    proc = _DieAfter(5)
    win.watch_until_idle(8599, proc, idle_grace=0.01, interval=0.001, startup_grace=300)
    assert proc.terminated == 0  # 服务自行退出, 守护未误杀


def test_watch_keeps_service_while_connected(monkeypatch):
    """连接存在 → 不回收; 连接断开后超过宽限 → 回收."""
    conns = iter([True, True] + [False] * 50)
    monkeypatch.setattr(win, "has_client_connections", lambda port: next(conns))
    proc = _WatchProc()
    win.watch_until_idle(8599, proc, idle_grace=0.03, interval=0.01)
    assert proc.terminated == 1


def test_watch_reconnect_resets_timer(monkeypatch):
    """宽限期内重开页面 → 计时重置, 不回收 (直到再次断开超宽限)."""
    conns = iter([False, True] + [False] * 50)
    monkeypatch.setattr(win, "has_client_connections", lambda port: next(conns))
    proc = _WatchProc()
    win.watch_until_idle(8599, proc, idle_grace=0.05, interval=0.01)
    assert proc.terminated == 1  # 重开后续命, 最终全关才回收


def test_watch_exits_when_service_dies(monkeypatch):
    monkeypatch.setattr(win, "has_client_connections", lambda port: pytest.fail("不应探测"))
    proc = _FakeProc(0)  # 服务已退出
    win.watch_until_idle(8599, proc, idle_grace=0.05, interval=0.01)  # 立即返回, 不 terminate


# ---------------------------------------------------------------- 配置

def test_config_ui_idle_grace(tmp_path):
    from bizlens.config import load_settings

    cfg = tmp_path / "config.toml"
    cfg.write_text("[ui]\nport = 8600\nidle_grace = 30\n", encoding="utf-8")
    s = load_settings(cfg)
    assert s.ui_port == 8600 and s.ui_idle_grace == 30.0
    cfg.write_text("[ui]\nport = 8600\n", encoding="utf-8")
    assert load_settings(cfg).ui_idle_grace == 60.0  # 缺省 60 秒