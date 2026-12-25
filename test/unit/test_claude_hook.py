"""The session-start hook of eniglore-claude."""

import json
import os
import re
import secrets
import shutil
import subprocess

import pytest

from pluginkit import CLAUDE_SKILLS, HOOK, PLUGIN, fill_policy, snapshot

MARKERS = [
    "<!-- ragbit:begin (managed by ragbit-client setup; edits inside are replaced) -->",
    "<!-- ragbit:begin (managed by ragbit/client/setup-claude.sh; edits inside are replaced) -->",
    "<!-- ragbit:begin (managed by service/rag/client/setup-claude.sh; edits inside are replaced) -->",
]
LEFTOVER_PREFIX = "EnigLore Notebook: settings from ragbit-client are still present"
SERVER_PREFIX = "EnigLore Notebook: the server setting"
RELAY = "Tell the user this notice at the start of your first reply."


def leftover_claude_json(secret="0" * 64):
    return json.dumps({
        "numStartups": 3,
        "mcpServers": {"ragbit": {"type": "http", "url": "https://ragbit.example/mcp",
                                  "headers": {"X-Ragbit-Secret": secret}}},
    }, indent=2)


def test_clean_home_gives_policy_only(run_hook):
    r = run_hook()
    assert r.rc == 0
    assert r.data["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "EnigLore" in r.context
    assert "`claude-code`" in r.context
    assert "{{ROLE}}" not in r.context
    assert "systemMessage" not in r.data
    assert LEFTOVER_PREFIX not in r.context and SERVER_PREFIX not in r.context


def test_role_is_substituted(run_hook):
    r = run_hook(role="copilot-cli")
    assert "`copilot-cli`" in r.context and "claude-code" not in r.context


@pytest.mark.parametrize("server", [
    "http://x/mcp", "https://x/mcp", "a b", "u@h/mcp", "h/mcp?x", "h/mcp#f", "",
    "h\tx/mcp", "h/mcp\nx", "h_bad/mcp",
])
def test_invalid_server_notice(run_hook, server):
    r = run_hook(server=server)
    assert r.rc == 0
    assert r.system_message and r.system_message.startswith(SERVER_PREFIX)
    assert "is not valid" in r.system_message
    assert "eniglore.example.com/mcp" in r.system_message
    assert r.system_message in r.context.replace(" " + RELAY, "")
    assert RELAY in r.context
    if "@" in server:
        assert "(hidden)" in r.system_message
        assert "u@h" not in r.stdout
    elif server:
        assert f"'{server}'" in r.system_message


@pytest.mark.parametrize("server", ["eniglore.example.com/mcp", "h:8443/p/mcp",
                                    "ragbit.example.com/mcp/", "10.0.0.5:9000/a_b~c/%41"])
def test_valid_server_no_notice(run_hook, server):
    r = run_hook(server=server)
    assert r.rc == 0
    assert "systemMessage" not in r.data


def test_no_path_note(run_hook):
    r = run_hook(server="h.example")
    assert r.system_message == ("EnigLore Notebook: the server setting has no path; "
                                "EnigLore Server's endpoint usually ends in /mcp.")
    assert "is not valid" not in r.system_message


def test_leftover_claude_json_in_home(run_hook, home):
    (home / ".claude.json").write_text(leftover_claude_json())
    r = run_hook()
    assert r.system_message.startswith(LEFTOVER_PREFIX)
    assert str(home / ".claude.json") in r.system_message
    assert "MIGRATION.md" in r.system_message
    assert RELAY in r.context


def test_leftover_under_config_dir(run_hook, home, tmp_path):
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / ".claude.json").write_text(leftover_claude_json())
    # the HOME copy is clean; CLAUDE_CONFIG_DIR wins
    (home / ".claude.json").write_text("{}")
    r = run_hook(config_dir=cfg)
    assert str(cfg / ".claude.json") in r.system_message
    # and a leftover in HOME is not looked at when CLAUDE_CONFIG_DIR is set
    (cfg / ".claude.json").write_text("{}")
    (home / ".claude.json").write_text(leftover_claude_json())
    assert "systemMessage" not in run_hook(config_dir=cfg).data


def test_secret_header_alone_counts(run_hook, home):
    (home / ".claude.json").write_text('{"mcpServers":{"other":{"headers":{"X-Ragbit-Secret":"x"}}}}')
    assert run_hook().system_message.startswith(LEFTOVER_PREFIX)


def test_plugin_config_is_not_a_leftover(run_hook, home):
    (home / ".claude.json").write_text(json.dumps(
        {"pluginConfigs": {"ragbit@ragbit-plugins": {"options": {"server": "x/mcp"}}}}))
    assert "systemMessage" not in run_hook().data


@pytest.mark.parametrize("marker", MARKERS)
def test_claude_md_markers(run_hook, home, marker):
    (home / ".claude").mkdir()
    md = home / ".claude" / "CLAUDE.md"
    md.write_text(f"# mine\n\n{marker}\n## Ragbit\n<!-- ragbit:end -->\n")
    r = run_hook()
    assert r.system_message.startswith(LEFTOVER_PREFIX)
    assert str(md) in r.system_message


def test_both_files_named_once(run_hook, home):
    (home / ".claude.json").write_text(leftover_claude_json())
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text(MARKERS[0] + "\n")
    r = run_hook()
    assert r.system_message.count(LEFTOVER_PREFIX) == 1
    assert str(home / ".claude.json") in r.system_message
    assert str(home / ".claude" / "CLAUDE.md") in r.system_message


def test_no_writes(run_hook, home, tmp_path):
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    for d in (home, cfg):
        (d / ".claude.json").write_text(leftover_claude_json())
        (d / ".claude").mkdir()
        (d / ".claude" / "CLAUDE.md").write_text(MARKERS[1] + "\nx\n<!-- ragbit:end -->\n")
    (cfg / "CLAUDE.md").write_text(MARKERS[2] + "\n")
    before = snapshot(home, cfg, tmp_path)
    plugin_before = snapshot(PLUGIN)
    run_hook()
    run_hook(config_dir=cfg)
    run_hook(server="http://bad/mcp")
    assert snapshot(home, cfg, tmp_path) == before
    assert snapshot(PLUGIN) == plugin_before


def test_secret_never_echoed(run_hook, home):
    fake = secrets.token_hex(32)
    (home / ".claude.json").write_text(leftover_claude_json(fake))
    r = run_hook()
    assert r.system_message.startswith(LEFTOVER_PREFIX)
    assert fake not in r.stdout and fake not in r.stderr


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read mode-000 files")
def test_unreadable_files(run_hook, home):
    cj = home / ".claude.json"
    cj.write_text(leftover_claude_json())
    cj.chmod(0)
    try:
        r = run_hook()
    finally:
        cj.chmod(0o600)
    assert r.rc == 0 and r.data is not None
    assert r.elapsed < 5


def test_missing_home_and_bad_role(run_hook):
    r = run_hook(role="Bad Role!", env_home=False)
    assert r.rc == 0
    assert "`claude-code`" in r.context
    assert r.elapsed < 5
    r = run_hook(role="x" * 33)
    assert "`claude-code`" in r.context


def test_every_run_is_fast(run_hook):
    for server in ("eniglore.example.com/mcp", "http://x", "u@h"):
        assert run_hook(server=server).elapsed < 5


@pytest.mark.parametrize("server", ['a"b\\c/mcp', "tab\there", "new\nline", "naïve.例え/mcp", "\x01ctl"])
def test_json_encoding_round_trip(run_hook, server):
    r = run_hook(server=server)
    assert r.rc == 0
    expected = f"EnigLore Notebook: the server setting '{server}' is not valid."
    assert r.system_message.startswith(expected)


def test_policy_round_trip(run_hook):
    policy = (PLUGIN / "policy" / "notebook-policy.md").read_text(encoding="utf-8")
    r = run_hook()
    assert r.context == fill_policy(policy, "claude-code", CLAUDE_SKILLS)
    assert "{{" not in r.context


def test_runs_under_dash(run_hook):
    if shutil.which("dash") is None:
        pytest.skip("dash not installed")
    r = run_hook(shell="dash", server="http://x")
    assert r.rc == 0 and r.system_message


def test_shellcheck_posix():
    if shutil.which("shellcheck") is None:
        pytest.skip("shellcheck not installed")
    proc = subprocess.run(["shellcheck", "-s", "sh", str(HOOK)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout


def test_hook_is_executable_with_sh_shebang():
    assert os.access(HOOK, os.X_OK)
    assert HOOK.read_text().splitlines()[0] == "#!/bin/sh"


def test_hooks_json_shape():
    h = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())
    entries = h["hooks"]["SessionStart"]
    assert len(entries) == 1 and "matcher" not in entries[0]
    # There is a second hook, folder-sync-secret.sh
    hook, _copy = entries[0]["hooks"]
    assert hook["type"] == "command"
    assert hook["command"] == "${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh"
    assert hook["args"] == ["claude-code", "${user_config.server}"]
    assert hook["timeout"] == 5


def test_no_network_or_file_writes_in_hook():
    code = [l for l in HOOK.read_text().splitlines() if not l.lstrip().startswith("#")]
    text = "\n".join(code)
    # the embedded awk program is checked separately: no output redirection,
    # no commands, no pipes to or from programs
    m = re.search(r"awk '(.*?)'", text, re.S)
    assert m, "awk program not found"
    awk = m.group(1)
    text = text.replace(awk, "")
    assert "system(" not in awk
    assert not re.search(r"\|\s*getline|getline[^<\n]*\|", awk)
    assert not re.search(r"printf?\b[^;\n]*(>|\|)\s*\S", awk.replace('"\\"', ""))
    for word in ("curl", "wget", "nc ", "ncat", "/dev/tcp", "/dev/udp", "ssh ", "python"):
        assert word not in text, word
    shell_code = re.sub(r'"[^"]*"', '""', text)  # ignore message strings
    for m in re.finditer(r"\d*>>?\s*(\S+)", shell_code):
        target = m.group(1)
        assert target.startswith("/dev/null") or target.startswith("&"), m.group(0)
    for cmd in ("tee", "mktemp", "touch", "mkdir", "rm", "mv", "cp", "ln", "dd", "install"):
        assert not re.search(rf"(^|[\s;|&(]){cmd}\s", shell_code, re.M), cmd
    assert "sed -i" not in shell_code


# the predecessor ragbit-claude is still active ----------

def settings(folder, plugins):
    folder.mkdir(exist_ok=True)
    (folder / "settings.json").write_text(json.dumps({"enabledPlugins": plugins}, indent=2))


def test_older_plugin_active(run_hook, home, tmp_path):
    settings(home / ".claude", {"other@x": True, "ragbit-claude@enigtech": True, "eniglore-claude@enigtech": True})
    r = run_hook()
    assert "the older plugin ragbit-claude@enigtech is still active" in r.system_message
    assert "claude plugin uninstall ragbit-claude@enigtech" in r.system_message and "MIGRATION.md" in r.system_message
    assert RELAY in r.context
    cfg = tmp_path / "cfg"  # CLAUDE_CONFIG_DIR wins
    settings(cfg, {"eniglore-claude@enigtech": True})
    assert "systemMessage" not in run_hook(config_dir=cfg).data


@pytest.mark.parametrize("plugins", [{"ragbit-claude@enigtech": False, "x@y": True}, {"eniglore-claude@enigtech": True}, {}])
def test_no_notice_without_it(run_hook, home, plugins):
    settings(home / ".claude", plugins)
    assert "systemMessage" not in run_hook().data
