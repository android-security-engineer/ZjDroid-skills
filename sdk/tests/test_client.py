# sdk/tests/test_client.py
"""客户端行为测试：mock subprocess，不依赖真实设备。"""
import subprocess
import pytest
from zjdroid_agent.client import ZjDroidClient
from zjdroid_agent.commands import DumpDexInfo


class _DummyStream:
    """替代真实 logcat 流，避免起 adb 子进程。"""
    index = 0
    def start(self): pass
    def stop(self): pass
    def wait_for(self, *a, **k): return []


@pytest.fixture
def client(monkeypatch):
    c = ZjDroidClient.__new__(ZjDroidClient)   # 跳过 __init__ 里的 logcat 启动
    c.package = 'com.example.target'
    c.device = None
    c.stream = _DummyStream()
    return c


def _fake_run(stdout='', returncode=0):
    def run(cmd, *a, **k):
        # 复刻真实 subprocess.run 的 check 语义：check=True 且非零退出码抛异常。
        if k.get('check') and returncode != 0:
            raise subprocess.CalledProcessError(returncode, cmd)
        return subprocess.CompletedProcess(args=cmd, returncode=returncode, stdout=stdout)
    return run


def test_pidof_returns_none_when_process_absent(client, monkeypatch):
    # `adb shell pidof <pkg>` 对不存在的进程退出码 1、stdout 为空；
    # 修复前 check=True 会抛 CalledProcessError，走不到 RuntimeError 分支。
    monkeypatch.setattr(subprocess, 'run', _fake_run('', returncode=1))
    assert client.pidof() is None


def test_pidof_returns_int_when_running(client, monkeypatch):
    monkeypatch.setattr(subprocess, 'run', _fake_run('12345\n'))
    assert client.pidof() == 12345


def test_pidof_ignores_non_numeric_output(client, monkeypatch):
    monkeypatch.setattr(subprocess, 'run', _fake_run('error: device offline\n'))
    assert client.pidof() is None


def test_invoke_raises_runtime_error_when_process_absent(client, monkeypatch):
    monkeypatch.setattr(subprocess, 'run', _fake_run('', returncode=1))
    with pytest.raises(RuntimeError, match='未运行'):
        client.invoke(DumpDexInfo(), timeout=0.1)
