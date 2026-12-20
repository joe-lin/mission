"""Landlock ABI v4 脚本沙箱测试。

真实沙箱用例只在 Linux 且 Landlock ABI >= 4 时运行；其余平台验证常量、
结构体布局与 fail-closed 判定，保证逻辑在任意环境可 import。
"""
import ctypes
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from agent.runtime import landlock_guard as lg

# 真实沙箱用例依赖具体内核 / 权限 / seccomp，GitHub 托管 runner 与生产容器环境
# 不同，不应进 CI 门禁（CI 只跑跨平台逻辑用例）。在部署环境显式 opt-in 才运行：
#   MISSION_LANDLOCK_TEST=1 python3 -m pytest tests/test_landlock_guard.py -q
_NEED_LANDLOCK = pytest.mark.skipif(
    os.environ.get("MISSION_LANDLOCK_TEST") != "1"
    or platform.system() != "Linux"
    or lg.abi_version() < 4,
    reason="需显式 MISSION_LANDLOCK_TEST=1 且 Linux Landlock ABI >= 4",
)


def test_uapi_struct_layout():
    assert ctypes.sizeof(lg._RulesetAttr) == 16
    assert ctypes.sizeof(lg._PathBeneathAttr) == 12  # packed: u64 + s32
    # 仅校验关键 bit，防止常量被误改
    assert lg._FS_WRITE_FILE == 1 << 1
    assert lg._FS_REMOVE_FILE == 1 << 5
    assert lg._NET_CONNECT_TCP == 1 << 1


def test_abi_version_is_int():
    assert isinstance(lg.abi_version(), int)


def test_available_matches_abi():
    assert lg.available() == (lg.abi_version() >= 4)


def test_fail_closed_when_unavailable(monkeypatch):
    monkeypatch.setattr(lg, "available", lambda: False)
    with tempfile.TemporaryDirectory() as d:
        with pytest.raises(RuntimeError, match="ABI < 4"):
            lg.restrict_self(d)


def test_script_handler_fail_closed_when_sandbox_on_but_unavailable(monkeypatch, tmp_path):
    """开关开启但内核不支持时，live 脚本节点必须拒绝执行（不降级裸奔）。"""
    import asyncio

    import settings
    from agent.runtime import landlock_guard, workflow_engine

    monkeypatch.setattr(settings, "agent_live_enabled", True)
    monkeypatch.setattr(settings, "agent_script_sandbox_enabled", True)
    monkeypatch.setattr(settings, "agent_script_scratch_dir", str(tmp_path))
    monkeypatch.setattr(landlock_guard, "available", lambda: False)

    meta = {"script": "print('x')", "_ctx": {"mode": "live"}}

    async def _call():
        return await workflow_engine._script_handler({"x": "hi"}, meta)

    with pytest.raises(RuntimeError, match="fail-closed"):
        asyncio.run(_call())


def _diagnosable_apply(fn):
    """preexec_fn 里抛异常会被 subprocess 吞成 SubprocessError，丢失 errno；
    这里把异常写进子进程 stdout，便于失败时看到具体 Landlock/OSError 原因。"""
    def _wrapped():
        try:
            fn()
        except BaseException as exc:  # noqa: BLE001 - 测试诊断用
            os.write(1, f"PREEXEC_FAIL {type(exc).__name__}: {exc}\n".encode())
            os._exit(97)
    return _wrapped


@_NEED_LANDLOCK
def test_sandbox_blocks_delete_outside_scratch_and_allows_write_inside():
    with tempfile.TemporaryDirectory() as root:
        root = Path(root)
        scratch = root / "scratch"
        scratch.mkdir()
        victim = root / "victim.txt"          # 沙箱外：不可删
        victim.write_text("do not delete", encoding="utf-8")

        apply = _diagnosable_apply(lambda: lg.restrict_self(str(scratch)))

        # 子进程尝试删除沙箱外文件 —— 必须失败
        script = (
            "import os,sys\n"
            f"p={str(victim)!r}\n"
            "try:\n"
            "    os.remove(p)\n"
            "    print('DELETED')\n"
            "except OSError:\n"
            "    print('BLOCKED')\n"
        )
        proc = subprocess.Popen(
            [sys.executable, "-c", script],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, preexec_fn=apply,
        )
        out, err = proc.communicate(timeout=15)
        assert proc.returncode == 0, f"stdout={out!r} stderr={err!r}"
        assert out.strip() == "BLOCKED"
        assert victim.exists(), "沙箱外文件不应被删除"

        # 子进程尝试在 scratch 内写文件 —— 必须成功
        script2 = (
            "from pathlib import Path\n"
            f"p=Path({str(scratch / 'out.txt')!r})\n"
            "p.write_text('ok', encoding='utf-8')\n"
            "print('WROTE')\n"
        )
        proc2 = subprocess.Popen(
            [sys.executable, "-c", script2],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, preexec_fn=apply,
        )
        out2, err2 = proc2.communicate(timeout=15)
        assert proc2.returncode == 0, f"stdout={out2!r} stderr={err2!r}"
        assert out2.strip() == "WROTE"
        assert (scratch / "out.txt").read_text(encoding="utf-8") == "ok"


@_NEED_LANDLOCK
def test_sandbox_blocks_network_when_disabled():
    apply = _diagnosable_apply(lambda: lg.restrict_self(tempfile.gettempdir(), allow_net=False))

    script = (
        "import socket\n"
        "s=socket.socket()\n"
        "try:\n"
        "    s.connect(('127.0.0.1', 1))\n"
        "    print('CONNECTED')\n"
        "except OSError:\n"
        "    print('BLOCKED')\n"
        "finally:\n"
        "    s.close()\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", script],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, preexec_fn=apply,
    )
    out, err = proc.communicate(timeout=15)
    assert proc.returncode == 0, f"stdout={out!r} stderr={err!r}"
    assert out.strip() == "BLOCKED"
