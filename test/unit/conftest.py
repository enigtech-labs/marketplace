"""Fixtures of the offline tests.

The suite runs without network or secrets:
- every Python socket connection attempt fails the test;
- the hook and the Claude Code CLI only ever run with HOME and
  CLAUDE_CONFIG_DIR inside pytest's tmp_path, never the real profile.
"""

import os
import socket
import subprocess
import time

import pytest

from pluginkit import HOOK, HookResult, assert_isolated  # noqa: E402


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """any socket connection from the test process is a failure."""

    def refuse(*args, **kwargs):
        raise AssertionError("network access attempted in the offline suite")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    h.mkdir()
    return h


@pytest.fixture
def run_hook(tmp_path, home):
    """Run session-start.sh the way Claude Code does (exec form, args)."""

    def run(role="claude-code", server="eniglore.example.com/mcp",
            config_dir=None, env_home=True, shell=None):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8"}
        if env_home:
            env["HOME"] = str(home)
        if config_dir is not None:
            env["CLAUDE_CONFIG_DIR"] = str(config_dir)
        assert_isolated(env, tmp_path)
        cmd = ([shell, str(HOOK)] if shell else [str(HOOK)]) + [role, server]
        start = time.monotonic()
        proc = subprocess.run(cmd, env=env, input='{"hook_event_name":"SessionStart"}',
                              capture_output=True, text=True, timeout=10,
                              cwd=str(tmp_path))
        return HookResult(proc, time.monotonic() - start)

    return run
