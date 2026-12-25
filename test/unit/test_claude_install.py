"""Self-contained plugin folder and install-aware messages."""

import json
import os
import re
import shutil
import subprocess

import pytest

from pluginkit import MARKETPLACE, PLUGIN, HookResult, assert_isolated

LEFTOVER = {"mcpServers": {"ragbit": {"type": "http", "url": "https://x.example/mcp"}}}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


# ---

def test_plugin_folder_is_self_contained():
    for name in ("LICENSE", "README.md", "MIGRATION.md"):
        assert (PLUGIN / name).is_file(), name
    licence = (PLUGIN / "LICENSE").read_text(encoding="utf-8")
    assert licence.startswith("MIT License\n")
    assert "Copyright (c) 2026 Alvin Yang" in licence
    assert (MARKETPLACE / "LICENSE").read_text(encoding="utf-8") == licence


def test_root_links_to_plugin_migration_guide():
    assert not (MARKETPLACE / "MIGRATION.md").exists()
    readme = (MARKETPLACE / "README.md").read_text(encoding="utf-8")
    assert "plugins/eniglore-claude/MIGRATION.md" in readme
    assert "](MIGRATION.md)" not in readme


def test_version():
  
    assert load(PLUGIN / ".claude-plugin" / "plugin.json")["version"] == "1.0.2"
    entry, = [p for p in load(MARKETPLACE / ".claude-plugin" / "marketplace.json")["plugins"] if p["name"] == PLUGIN.name]
    assert entry["version"] == "1.0.2"


def test_plugin_readme():
    text = (PLUGIN / "README.md").read_text(encoding="utf-8")
    for word in ("claude plugin configure eniglore-claude@", "claude plugin list", "--values-stdin",
                 "read -rs", "/mcp", "Not listed", "failed", "without https://",
                 "MIGRATION.md"):
        assert word in text, word


# ---

@pytest.fixture
def installed(tmp_path):
    """Copy the plugin to where Claude Code installs it and run that copy's hook."""

    def make(marketplace="enigtech", parent=None):
        base = parent if parent is not None else tmp_path / "cfg"
        root = base / "plugins" / "cache" / marketplace / "eniglore-claude" / "0.3.0"
        shutil.copytree(PLUGIN, root)
        return root

    return make


def run_copied_hook(root, tmp_path, server="eniglore.example.com/mcp", home=None,
                    config_dir=None):
    home = home or tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8", "HOME": str(home)}
    if config_dir is not None:
        env["CLAUDE_CONFIG_DIR"] = str(config_dir)
    assert_isolated(env, tmp_path)
    proc = subprocess.run([str(root / "hooks" / "session-start.sh"), "claude-code", server],
                          env=env, input='{"hook_event_name":"SessionStart"}',
                          capture_output=True, text=True, timeout=10, cwd=str(tmp_path))
    return HookResult(proc, 0)


def test_configure_hint_names_installed_marketplace(installed, tmp_path):
    r = run_copied_hook(installed("enigtech"), tmp_path, server="http://bad/mcp")
    assert r.rc == 0
    assert "claude plugin configure eniglore-claude@enigtech)" in r.system_message
    assert "ragbit-plugins" not in r.system_message


def test_other_marketplace_name(installed, tmp_path):
    r = run_copied_hook(installed("ragbit-plugins"), tmp_path, server="http://bad/mcp")
    assert "claude plugin configure eniglore-claude@ragbit-plugins)" in r.system_message


def test_fallback_outside_plugin_cache(tmp_path):
    root = tmp_path / "checkout" / "eniglore-claude"
    shutil.copytree(PLUGIN, root)
    r = run_copied_hook(root, tmp_path, server="http://bad/mcp")
    assert "claude plugin configure eniglore-claude@<marketplace>" in r.system_message
    assert "claude plugin list" in r.system_message


@pytest.mark.parametrize("name", ['we ird', 'a"b', "x" * 65])
def test_unsafe_marketplace_name_uses_fallback(installed, tmp_path, name):
    r = run_copied_hook(installed(name), tmp_path, server="http://bad/mcp")
    assert r.data is not None
    assert "claude plugin configure eniglore-claude@<marketplace>" in r.system_message


def installed_record(config_dir, *ids):
    """Write plugins/installed_plugins.json the way Claude Code 2.1.347 does."""
    path = config_dir / "plugins" / "installed_plugins.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 2, "plugins": {
        i: [{"scope": "user", "installPath": f"/x/cache/{i.split('@')[1]}/eniglore-claude/0.3.0",
             "version": "0.3.0"}] for i in ids}}, indent=1))


def test_local_path_marketplace_uses_installed_record(tmp_path):
    """A local-path marketplace runs the plugin from its source folder."""
    root = tmp_path / "stem" / "plugins" / "marketplace" / "plugins" / "eniglore-claude"
    shutil.copytree(PLUGIN, root)
    cfg = tmp_path / "cfg"
    installed_record(cfg, "eniglore-claude@enigtech", "other@enigtech")
    r = run_copied_hook(root, tmp_path, server="http://bad/mcp", config_dir=cfg)
    assert "claude plugin configure eniglore-claude@enigtech)" in r.system_message


def test_installed_record_under_home(tmp_path):
    root = tmp_path / "src" / "eniglore-claude"
    shutil.copytree(PLUGIN, root)
    home = tmp_path / "home"
    installed_record(home / ".claude", "eniglore-claude@enigtech")
    r = run_copied_hook(root, tmp_path, server="http://bad/mcp", home=home)
    assert "claude plugin configure eniglore-claude@enigtech)" in r.system_message


def test_two_installs_fall_back_to_path(installed, tmp_path):
    root = installed("enigtech")
    cfg = tmp_path / "cfg2"
    installed_record(cfg, "eniglore-claude@enigtech", "eniglore-claude@ragbit-plugins")
    r = run_copied_hook(root, tmp_path, server="http://bad/mcp", config_dir=cfg)
    assert "claude plugin configure eniglore-claude@enigtech)" in r.system_message
    outside = tmp_path / "plain" / "eniglore-claude"
    shutil.copytree(PLUGIN, outside)
    r = run_copied_hook(outside, tmp_path, server="http://bad/mcp", config_dir=cfg)
    assert "claude plugin configure eniglore-claude@<marketplace>" in r.system_message


def test_leftover_notice_names_installed_migration_guide(installed, tmp_path):
    root = installed("enigtech")
    home = tmp_path / "home"
    home.mkdir()
    (home / ".claude.json").write_text(json.dumps(LEFTOVER))
    r = run_copied_hook(root, tmp_path, home=home)
    assert f"{root}/MIGRATION.md" in r.system_message
    assert "https://github.com" not in r.system_message
    assert (root / "MIGRATION.md").is_file()


def test_path_with_space_and_quote_is_json_safe(installed, tmp_path):
    parent = tmp_path / 'odd dir "q"' / "cfg"
    root = installed("enigtech", parent=parent)
    home = tmp_path / "home"
    home.mkdir()
    (home / ".claude.json").write_text(json.dumps(LEFTOVER))
    r = run_copied_hook(root, tmp_path, home=home)
    assert r.data is not None
    assert f"{root}/MIGRATION.md" in r.system_message
    assert f"{root}/MIGRATION.md" in r.context


def test_no_github_urls_in_hook():
    text = (PLUGIN / "hooks" / "session-start.sh").read_text(encoding="utf-8")
    assert not re.search(r"https://github\.com", text)
