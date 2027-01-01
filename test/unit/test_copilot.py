"""the rename to eniglore-claude and the
Copilot CLI plugin eniglore-copilot.

Offline: the hook and setup run with HOME and COPILOT_HOME inside pytest's
tmp_path, never the real profile, and with fake secrets only.
"""

import json
import os
import re
import shutil
import stat
import subprocess
import time

import pytest

from pluginkit import (CLAUDE_SKILLS, COPILOT, COPILOT_HOOK, COPILOT_SKILLS, MARKETPLACE, PLUGIN,
                       SETUP, assert_isolated, fill_policy, snapshot)

FAKE_SECRET = "fake-test-secret-" + "0123456789abcdef"
DEV = "eniglore.example.com/mcp"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def entry(url=f"https://{DEV}", secret=FAKE_SECRET):
    return {"type": "http", "url": url, "headers": {"X-Ragbit-Secret": secret}, "tools": ["*"]}


# rename -----------------------------------------------------

def test_renamed_folder_and_manifests():
    assert PLUGIN.name == "eniglore-claude" and PLUGIN.is_dir()
    assert not (MARKETPLACE / "plugins" / "ragbit").exists()
    p = load(PLUGIN / ".claude-plugin" / "plugin.json")
    assert p["name"] == "eniglore-claude" and p["version"] == "1.1.0"
    assert "/eniglore-claude:search" in p["description"]
    m = load(MARKETPLACE / ".claude-plugin" / "marketplace.json")
    assert [(e["name"], e["source"], e["version"]) for e in m["plugins"]] == [
        ("doku-claude-code", "./plugins/doku-claude-code", "0.2.0"),
        ("doku-claude-web", "./plugins/doku-claude-web", "0.1.0"),
        ("eniglore-claude", "./plugins/eniglore-claude", "1.1.0"),
        ("people-registry-claude-code", "./plugins/people-registry-claude-code", "0.1.0")]
    assert load(PLUGIN / ".mcp.json")["mcpServers"].keys() == {"eniglore-server"}


def run_claude_hook(root, tmp_path, config_dir):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8",
           "HOME": str(tmp_path / "home"), "CLAUDE_CONFIG_DIR": str(config_dir)}
    (tmp_path / "home").mkdir(exist_ok=True)
    assert_isolated(env, tmp_path)
    proc = subprocess.run([str(root / "hooks" / "session-start.sh"), "claude-code", "http://bad"],
                          env=env, input="{}", capture_output=True, text=True, timeout=10)
    return json.loads(proc.stdout)


def test_old_ragbit_record_does_not_count(tmp_path):
    root = tmp_path / "src" / "eniglore-claude"
    shutil.copytree(PLUGIN, root)
    cfg = tmp_path / "cfg"
    rec = cfg / "plugins" / "installed_plugins.json"
    rec.parent.mkdir(parents=True)
    rec.write_text(json.dumps({"version": 2, "plugins": {"ragbit@enigtech": [{}]}}))
    out = run_claude_hook(root, tmp_path, cfg)
    assert "eniglore-claude@<marketplace>" in out["systemMessage"]
    rec.write_text(json.dumps({"version": 2, "plugins": {"eniglore-claude@enigtech": [{}],
                                                          "ragbit@enigtech": [{}]}}))
    out = run_claude_hook(root, tmp_path, cfg)
    assert "claude plugin configure eniglore-claude@enigtech)" in out["systemMessage"]


# policy placeholders -------------------------------------------------

def test_policy_placeholders_and_claude_names(run_hook):
    policy = (PLUGIN / "policy" / "notebook-policy.md").read_text(encoding="utf-8")
    assert "{{SEARCH_SKILL}}" in policy and "{{CONTRIBUTE_SKILL}}" in policy
    ctx = run_hook().context
    assert "/eniglore-claude:search" in ctx and "/eniglore-claude:contribute" in ctx
    assert "{{" not in ctx


# Copilot manifests ---------------------------------------------

def test_copilot_plugin_manifest():
    p = load(COPILOT / "plugin.json")
    assert p["name"] == "eniglore-copilot" and p["version"] == "1.1.0"
    assert p["license"] == "MIT"
    assert p["hooks"] == "hooks/hooks.json"
    assert "$schema" not in p  # legacy format, not Agent Plugins 1.0
    assert "mcpServers" not in p
    assert len(p["description"]) > 40
    for absent in (".mcp.json", "mcp.json", ".claude-plugin", ".github"):
        assert not (COPILOT / absent).exists(), absent


def test_copilot_catalog_lists_only_copilot():
    m = load(MARKETPLACE / ".github" / "plugin" / "marketplace.json")
    assert m["name"] == "enigtech"
    assert m["owner"]["name"] == "Alvin Yang"
    assert [(e["name"], e["source"]) for e in m["plugins"]] == [
        ("doku-copilot-cli", "./plugins/doku-copilot-cli"),
        ("eniglore-copilot", "./plugins/eniglore-copilot")]
    assert m["plugins"][1]["version"] == load(COPILOT / "plugin.json")["version"]


def test_hooks_json_shape():
    h = load(COPILOT / "hooks" / "hooks.json")
    assert h["version"] == 1
    assert list(h["hooks"]) == ["sessionStart"]
    (hook,) = h["hooks"]["sessionStart"]
    assert hook["type"] == "command"
    assert hook["bash"] == 'sh "${PLUGIN_ROOT}/hooks/session-start.sh" copilot-cli'
    ps = hook["powershell"]
    assert "-NoProfile" in ps and "-ExecutionPolicy Bypass" in ps and "-File" in ps
    assert ps.rstrip().endswith('session-start.ps1" copilot-cli')
    assert "${PLUGIN_ROOT}" in ps
    assert hook["timeoutSec"] == 5


# Copilot session-start hook -------------------------------------

class CopilotRun:
    def __init__(self, proc, elapsed):
        self.rc = proc.returncode
        self.stdout = proc.stdout
        self.stderr = proc.stderr
        self.elapsed = elapsed
        lines = [line for line in proc.stdout.splitlines() if line.strip()]
        self.data = json.loads(lines[-1]) if lines else None
        self.progress = [json.loads(line) for line in lines[:-1]]

    @property
    def context(self):
        return self.data["additionalContext"]

    @property
    def notices(self):
        return [p["message"] for p in self.progress]


@pytest.fixture
def copilot_home(tmp_path):
    h = tmp_path / "home"
    h.mkdir(exist_ok=True)
    c = h / ".copilot"
    c.mkdir()
    return c


@pytest.fixture
def run_copilot_hook(tmp_path):
    def run(copilot_home=None, root=COPILOT, shell="sh", use_copilot_home=True):
        home = tmp_path / "home"
        home.mkdir(exist_ok=True)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8",
               "HOME": str(home)}
        if use_copilot_home and copilot_home is not None:
            env["COPILOT_HOME"] = str(copilot_home)
        assert_isolated(env, tmp_path)
        start = time.monotonic()
        proc = subprocess.run([shell, str(root / "hooks" / "session-start.sh"), "copilot-cli"],
                              env=env, capture_output=True, text=True, timeout=10, cwd=str(root),
                              input='{"sessionId":"s","timestamp":1,"cwd":"/x","source":"startup"}')
        return CopilotRun(proc, time.monotonic() - start)

    return run


def write_config(copilot_home, servers):
    path = copilot_home / "mcp-config.json"
    path.write_text(json.dumps({"mcpServers": servers}, indent=2))
    return path


def test_clean_config_gives_policy_only(run_copilot_hook, copilot_home):
    write_config(copilot_home, {"eniglore-server": entry(), "other": {"type": "http", "url": "https://o"}})
    r = run_copilot_hook(copilot_home)
    assert r.rc == 0, r.stderr
    policy = (COPILOT / "policy" / "notebook-policy.md").read_text(encoding="utf-8")
    assert r.context == fill_policy(policy, "copilot-cli", COPILOT_SKILLS)
    assert "`copilot-cli`" in r.context and "claude" not in r.context.lower()
    assert r.progress == []
    assert r.elapsed < 5


def test_runs_under_dash(run_copilot_hook, copilot_home):
    if shutil.which("dash") is None:
        pytest.skip("dash not installed")
    r = run_copilot_hook(copilot_home, shell="dash")
    assert r.rc == 0 and r.data is not None


def test_shellcheck_posix():
    if shutil.which("shellcheck") is None:
        pytest.skip("shellcheck not installed")
    for script in (COPILOT_HOOK, SETUP):
        proc = subprocess.run(["shellcheck", "-s", "sh", str(script)], capture_output=True,
                              text=True)
        assert proc.returncode == 0, proc.stdout


def test_scripts_have_sh_shebang_and_are_executable():
    for script in (COPILOT_HOOK, SETUP):
        assert os.access(script, os.X_OK), script
        assert script.read_text().splitlines()[0] == "#!/bin/sh"


def test_no_config_file_gives_setup_notice(run_copilot_hook, copilot_home):
    r = run_copilot_hook(copilot_home)
    assert r.rc == 0
    (notice,) = r.notices
    assert notice.startswith("EnigLore Notebook: Copilot has no eniglore-server MCP server yet.")
    assert f"{COPILOT}/bin/setup.sh" in notice and "setup.ps1" in notice
    assert notice in r.context
    assert "Tell the user this notice" in r.context


def test_no_ragbitd_entry_gives_setup_notice(run_copilot_hook, copilot_home):
    write_config(copilot_home, {"other": {"type": "http", "url": "https://o/mcp"}})
    r = run_copilot_hook(copilot_home)
    assert len(r.notices) == 1 and "no eniglore-server MCP server" in r.notices[0]


@pytest.mark.parametrize("url,shown", [
    ("http://eniglore.example.com/mcp", "http://eniglore.example.com/mcp"),
    ("https://u:p@host/mcp", "(hidden)"),
    ("https://host/mcp?x=1", "https://host/mcp?x=1"),
    ("eniglore.example.com/mcp", "eniglore.example.com/mcp"),
])
def test_bad_url_notice(run_copilot_hook, copilot_home, url, shown):
    write_config(copilot_home, {"eniglore-server": entry(url=url)})
    r = run_copilot_hook(copilot_home)
    (notice,) = r.notices
    assert notice.startswith(f"EnigLore Notebook: the eniglore-server URL '{shown}'")
    assert "--server HOST/PATH" in notice
    if shown == "(hidden)":
        assert "u:p" not in r.stdout


@pytest.mark.parametrize("url", ["https://eniglore.example.com/mcp", "https://h:8443/a/b",
                                 "https://host"])
def test_good_url_no_notice(run_copilot_hook, copilot_home, url):
    write_config(copilot_home, {"eniglore-server": entry(url=url)})
    assert run_copilot_hook(copilot_home).notices == []


def test_leftover_notice(run_copilot_hook, copilot_home):
    write_config(copilot_home, {"eniglore-server": entry(),
                                "ragbit": {"type": "http", "url": "https://x/mcp"}})
    r = run_copilot_hook(copilot_home)
    (notice,) = r.notices
    assert "'ragbit'" in notice and f"{COPILOT}/MIGRATION.md" in notice


def test_home_dot_copilot_without_copilot_home(run_copilot_hook, copilot_home):
    write_config(copilot_home, {"eniglore-server": entry(url="http://x/mcp")})
    r = run_copilot_hook(copilot_home, use_copilot_home=False)
    assert len(r.notices) == 1 and "eniglore-server URL" in r.notices[0]


def test_no_writes_and_no_secret_in_output(run_copilot_hook, copilot_home):
    write_config(copilot_home, {"eniglore-server": entry(url="http://x/mcp"),
                                "ragbit": {"headers": {"X-Ragbit-Secret": FAKE_SECRET}}})
    before = snapshot(copilot_home.parent, COPILOT)
    r = run_copilot_hook(copilot_home)
    assert snapshot(copilot_home.parent, COPILOT) == before
    assert FAKE_SECRET not in r.stdout + r.stderr


@pytest.mark.parametrize("content", ["{not json", "[]", '{"mcpServers": 3}', ""])
def test_bad_config_still_valid_output(run_copilot_hook, copilot_home, content):
    (copilot_home / "mcp-config.json").write_text(content)
    r = run_copilot_hook(copilot_home)
    assert r.rc == 0 and isinstance(r.context, str) and r.context


def test_unreadable_config(run_copilot_hook, copilot_home):
    if os.geteuid() == 0:
        pytest.skip("root reads everything")
    path = write_config(copilot_home, {"eniglore-server": entry()})
    path.chmod(0)
    try:
        r = run_copilot_hook(copilot_home)
    finally:
        path.chmod(0o600)
    assert r.rc == 0 and "no eniglore-server MCP server" in r.notices[0]


def test_odd_path_is_json_safe(run_copilot_hook, tmp_path, copilot_home):
    root = tmp_path / 'odd dir "q"\\x' / "eniglore-copilot"
    shutil.copytree(COPILOT, root)
    r = run_copilot_hook(copilot_home, root=root)
    assert r.data is not None
    assert f"{root}/bin/setup.sh" in r.notices[0]


def test_no_network_or_writes_in_hook_source():
    text = COPILOT_HOOK.read_text()
    code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
    for word in ("curl", "wget", "/dev/tcp", "python", "ssh "):
        assert word not in code, word
    shell_code = re.sub(r'"[^"]*"', '""', code)
    shell_code = re.sub(r"'[^']*'", "''", shell_code)
    for m in re.finditer(r"\d*>>?\s*(\S+)", shell_code):
        assert m.group(1).startswith("/dev/null") or m.group(1).startswith("&"), m.group(0)
    for cmd in ("tee", "mktemp", "touch", "mkdir", "rm", "mv", "cp", "ln", "dd"):
        assert not re.search(rf"(^|[\s;|&(]){cmd}\s", shell_code, re.M), cmd


# setup.sh ------------------------------------------------------------------

@pytest.fixture
def secret_file(tmp_path):
    path = tmp_path / "secret"
    path.write_text(FAKE_SECRET + "\n")
    path.chmod(0o600)
    return path


@pytest.fixture
def run_setup(tmp_path):
    def run(*args, copilot_home=None, stdin=subprocess.DEVNULL):
        home = tmp_path / "home"
        home.mkdir(exist_ok=True)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8",
               "HOME": str(home)}
        if copilot_home is not None:
            env["COPILOT_HOME"] = str(copilot_home)
        assert_isolated(env, tmp_path)
        proc = subprocess.run(["sh", str(SETUP), *map(str, args)], env=env, stdin=stdin,
                              capture_output=True, text=True, timeout=30)
        assert FAKE_SECRET not in proc.stdout + proc.stderr
        return proc

    return run


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_creates_folder_and_file(run_setup, tmp_path, secret_file):
    target = tmp_path / "newhome" / "cop"
    p = run_setup("--server", DEV, "--secret-file", secret_file, copilot_home=target)
    assert p.returncode == 0, p.stderr
    assert mode(target) == 0o700
    cfg = target / "mcp-config.json"
    assert mode(cfg) == 0o600
    assert load(cfg) == {"mcpServers": {"eniglore-server": entry()}}
    assert f"https://{DEV}" in p.stdout and "Restart Copilot CLI" in p.stdout


def test_default_is_home_dot_copilot(run_setup, tmp_path, secret_file):
    p = run_setup("--server", DEV, "--secret-file", secret_file)
    assert p.returncode == 0, p.stderr
    assert load(tmp_path / "home" / ".copilot" / "mcp-config.json")["mcpServers"]["eniglore-server"]


def test_keeps_other_servers_and_replaces_ragbitd(run_setup, copilot_home, secret_file):
    other = {"type": "stdio", "command": "x", "args": ["y"]}
    cfg = write_config(copilot_home, {"other": other, "eniglore-server": entry(url="http://old")})
    raw = json.loads(cfg.read_text())
    raw["extra"] = {"keep": True}
    cfg.write_text(json.dumps(raw))
    p = run_setup("--secret-file", secret_file, "--server", "h.example:8443/x/mcp",
                  copilot_home=copilot_home)
    assert p.returncode == 0, p.stderr
    data = load(cfg)
    assert data["extra"] == {"keep": True}
    assert data["mcpServers"]["other"] == other
    assert data["mcpServers"]["eniglore-server"] == entry(url="https://h.example:8443/x/mcp")
    assert mode(cfg) == 0o600


@pytest.mark.parametrize("server", ["https://h/mcp", "h b/mcp", "u@h/mcp", "h/mcp?x", ""])
def test_bad_server_refused(run_setup, copilot_home, secret_file, server):
    cfg = write_config(copilot_home, {"other": {}})
    before = cfg.read_bytes()
    p = run_setup("--secret-file", secret_file, "--server", server, copilot_home=copilot_home)
    assert p.returncode == 2
    assert cfg.read_bytes() == before


def test_secret_file_rules(run_setup, tmp_path, copilot_home, secret_file):
    loose = tmp_path / "loose"
    loose.write_text(FAKE_SECRET)
    loose.chmod(0o644)
    link = tmp_path / "link"
    link.symlink_to(secret_file)
    empty = tmp_path / "empty"
    empty.write_text("\n")
    empty.chmod(0o600)
    ctl = tmp_path / "ctl"
    ctl.write_text("abc\x01def\n")
    ctl.chmod(0o600)
    for bad in (loose, link, empty, ctl, tmp_path / "missing"):
        p = run_setup("--server", DEV, "--secret-file", bad, copilot_home=copilot_home)
        assert p.returncode == 2, (bad, p.stdout, p.stderr)
    assert not (copilot_home / "mcp-config.json").exists()


@pytest.mark.parametrize("content", ["[]", "{not json", '{"mcpServers": []}'])
def test_bad_existing_file_refused(run_setup, copilot_home, secret_file, content):
    cfg = copilot_home / "mcp-config.json"
    cfg.write_text(content)
    p = run_setup("--server", DEV, "--secret-file", secret_file, copilot_home=copilot_home)
    assert p.returncode == 2
    assert cfg.read_text() == content


def test_no_terminal_and_no_file(run_setup, copilot_home):
    p = run_setup("--server", DEV, copilot_home=copilot_home)
    assert p.returncode == 2
    assert not (copilot_home / "mcp-config.json").exists()


def test_remove(run_setup, copilot_home):
    cfg = write_config(copilot_home, {"other": {"url": "https://o"}, "eniglore-server": entry()})
    p = run_setup("--remove", copilot_home=copilot_home)
    assert p.returncode == 0, p.stderr
    assert load(cfg) == {"mcpServers": {"other": {"url": "https://o"}}}
    assert "removed" in p.stdout
    p = run_setup("--remove", copilot_home=copilot_home)
    assert p.returncode == 0 and "no eniglore-server entry" in p.stdout


def test_usage(run_setup, copilot_home):
    assert run_setup("--help", copilot_home=copilot_home).returncode == 0
    assert run_setup("--bogus", copilot_home=copilot_home).returncode == 2


def test_secret_not_passed_as_argument_or_environment():
    code = "\n".join(l for l in SETUP.read_text().splitlines() if not l.lstrip().startswith("#"))
    # the secret travels to python on stdin only
    assert re.search(r"python3[^\n]*<<|printf[^\n]*\|\s*python3|\|\s*\"?\$py", code) or \
        "secret_to_python" in code
    for m in re.finditer(r"python3[^\n]*", code):
        assert not re.search(r"\$\{?secret\}?(?![_A-Za-z0-9])", m.group(0)), m.group(0)
    assert not re.search(r"export\s+\w*SECRET", code, re.I)


# shared texts --------------------------------------------------------------

def strip_name(path):
    text = path.read_text(encoding="utf-8")
    return re.sub(r"^name: .*$", "name: X", text, count=1, flags=re.M)


@pytest.mark.parametrize("skill", ["search", "contribute"])
def test_skills_equal_except_name(skill):
    claude = PLUGIN / "skills" / skill / "SKILL.md"
    copilot = COPILOT / "skills" / f"eniglore-{skill}" / "SKILL.md"
    assert re.search(rf"^name: eniglore-{skill}$", copilot.read_text(), re.M)
    assert strip_name(claude) == strip_name(copilot)


def test_policy_and_licence_identical():
    for rel in ("policy/notebook-policy.md", "LICENSE"):
        assert (PLUGIN / rel).read_bytes() == (COPILOT / rel).read_bytes(), rel
    assert sorted(p.name for p in (COPILOT / "skills").iterdir()) == [
        "eniglore-contribute", "eniglore-folder-sync", "eniglore-search"]


# docs and PowerShell twins ------------------------------------------------------

def test_copilot_readme():
    text = (COPILOT / "README.md").read_text(encoding="utf-8")
    for word in ("copilot plugin marketplace add", "copilot plugin install eniglore-copilot@",
                 "bin/setup.sh", "setup.ps1", "--secret-file", "copilot mcp list",
                 "copilot plugin update eniglore-copilot", "--remove",
                 "copilot plugin uninstall eniglore-copilot", "mcp-config.json", "0600",
                 "eniglore-search", "eniglore-contribute", "MIGRATION.md"):
        assert word in text, word


def test_copilot_migration():
    text = (COPILOT / "MIGRATION.md").read_text(encoding="utf-8")
    for word in ("Linux", "macOS", "Windows", "apt remove ragbit-client",
                 "copilot mcp remove ragbit", "mcp-config.json", "setup.sh", "setup.ps1"):
        assert word in text, word


def test_claude_migration_covers_rename():
    text = (PLUGIN / "MIGRATION.md").read_text(encoding="utf-8")
    for word in ("claude plugin uninstall ragbit@", "claude plugin install eniglore-claude@",
                 "/eniglore-claude:search"):
        assert word in text, word


def test_powershell_twins_match():
    hook = (COPILOT / "hooks" / "session-start.ps1").read_text(encoding="utf-8")
    sh_hook = COPILOT_HOOK.read_text(encoding="utf-8")
    for text in ("Copilot has no eniglore-server MCP server yet", "the eniglore-server URL",
                 "ragbit-client server 'ragbit'", "Tell the user this notice",
                 "{{ROLE}}", "{{SEARCH_SKILL}}", "{{CONTRIBUTE_SKILL}}",
                 "eniglore-search", "eniglore-contribute", "additionalContext", "progress"):
        assert text in hook, text
        assert text in sh_hook, text
    setup = (COPILOT / "bin" / "setup.ps1").read_text(encoding="utf-8")
    for text in ("-Server", "-SecretFile", "-Remove", "Read-Host -AsSecureString",
                 "ConvertFrom-Json", "X-Ragbit-Secret", "eniglore.example.com/mcp",
                 "COPILOT_HOME", "Restart Copilot CLI"):
        assert text in setup, text


# secret scan and self-containment over both plugins --------------------------------

def test_no_secret_and_known_tools_only_in_copilot_plugin():
    for path in COPILOT.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            assert "knowledge_stats" not in text, path
            assert set(re.findall(r"knowledge_[a-z_]+", text)) <= {
                "knowledge_search", "knowledge_get", "knowledge_contribute"}, path
            assert not re.search(r"X-Ragbit-Secret\"?\s*:\s*\"[A-Za-z0-9]", text), path


# the predecessor ragbit-copilot is still active ----------

@pytest.mark.parametrize("plugin,server", [(True, False), (False, True), (True, True)])
def test_older_connection_notice(run_copilot_hook, copilot_home, plugin, server):
    secret = "old-secret-value-1"
    old = {"ragbitd": entry(url="https://h.example/mcp") | {"headers": {"X-Ragbit-Secret": secret}}} if server else {}
    write_config(copilot_home, {"eniglore-server": entry(), **old})
    (copilot_home / "settings.json").write_text(json.dumps(
        {"enabledPlugins": {"ragbit-copilot@enigtech": plugin, "eniglore-copilot@enigtech": True}}))
    r = run_copilot_hook(copilot_home)
    (notice,) = r.notices
    assert "the older ragbit-copilot connection is still active" in notice and "MIGRATION.md" in notice
    assert ("copilot plugin uninstall ragbit-copilot@enigtech" in notice) == plugin
    assert ("copilot mcp remove ragbitd" in notice) == server
    assert secret not in r.stdout


def test_no_notice_without_it(run_copilot_hook, copilot_home):
    write_config(copilot_home, {"eniglore-server": entry()})
    (copilot_home / "settings.json").write_text('{"enabledPlugins": {"ragbit-copilot@enigtech": false}}')
    assert run_copilot_hook(copilot_home).notices == []


def test_windows_hook_has_the_same_notice():
    text = (COPILOT / "hooks" / "session-start.ps1").read_text(encoding="utf-8")
    for part in ("the older ragbit-copilot connection is still active", "copilot mcp remove ragbitd", "copilot plugin uninstall",
                 "settings.json"):
        assert part in text, part
    assert "$eniglore-" not in text  # not a PowerShell variable name
