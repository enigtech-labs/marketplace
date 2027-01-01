"""marketplace and plugin manifests."""

import json
import os
import re
import shutil
import subprocess

import pytest

from pluginkit import MARKETPLACE, PLUGIN, assert_isolated

SEMVER = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_marketplace_manifest():
    m = load(MARKETPLACE / ".claude-plugin" / "marketplace.json")
    assert m["name"] == "enigtech"
    assert m["owner"]["name"] == "Alvin Yang"
    assert [p["name"] for p in m["plugins"]] == ["doku-claude-code", "doku-claude-web", "eniglore-claude",
                                                "people-registry-claude-code"]
    source = m["plugins"][2]["source"]
    assert isinstance(source, str) and source.startswith("./")
    assert ".." not in source
    target = (MARKETPLACE / source).resolve()
    assert MARKETPLACE.resolve() in target.parents
    assert target == PLUGIN.resolve()


def test_plugin_manifest():
    p = load(PLUGIN / ".claude-plugin" / "plugin.json")
    m = load(MARKETPLACE / ".claude-plugin" / "marketplace.json")
    assert p["name"] == "eniglore-claude"
    assert SEMVER.match(p["version"])
    assert p["version"] == m["plugins"][2]["version"]
    server = p["userConfig"]["server"]
    assert server["type"] == "string"
    assert "default" not in server  # owner 2026-12-21: no default server
    assert server["required"] is True
    secret = p["userConfig"]["secret"]
    assert secret["type"] == "string"
    assert secret["sensitive"] is True
    assert secret["required"] is True
    assert "default" not in secret
    assert set(p["userConfig"]) == {"server", "secret"}
    # the published repository is MIT-licensed
    assert p["license"] == "MIT"
    assert (MARKETPLACE / "LICENSE").read_text().startswith("MIT License\n")


def test_mcp_registration():
    m = load(PLUGIN / ".mcp.json")
    servers = m["mcpServers"]
    assert list(servers) == ["eniglore-server"]
    s = servers["eniglore-server"]
    assert s["type"] == "http"
    assert s["url"] == "https://${user_config.server}"
    assert s["headers"] == {"X-Ragbit-Secret": "${user_config.secret}"}


@pytest.mark.skipif(shutil.which("claude") is None, reason="Claude Code CLI not installed")
@pytest.mark.parametrize("target", [MARKETPLACE, PLUGIN], ids=["marketplace", "plugin"])
def test_claude_plugin_validate(tmp_path, target):
    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": os.environ["PATH"], "HOME": str(home),
           "CLAUDE_CONFIG_DIR": str(home / ".claude")}
    assert_isolated(env, tmp_path)
    proc = subprocess.run(["claude", "plugin", "validate", str(target), "--json"],
                          env=env, capture_output=True, text=True, timeout=60)
    report = json.loads(proc.stdout)
    assert report.get("success") is True, proc.stdout + proc.stderr
    assert not report.get("errors"), report


def test_plugins_are_self_contained():
    for path in (MARKETPLACE / "plugins").rglob("*"):
        rel = path.relative_to(MARKETPLACE)
        assert "__pycache__" not in rel.parts and not path.is_symlink(), rel
        if path.is_file():
            assert "/home/" not in path.read_text(encoding="utf-8", errors="replace"), rel
