"""The folder-sync client uses the
running agent's own RagbitD secret and URL with --agent.

Same harness as test_folder_sync_client.py: the script runs as a child process
with HOME in tmp_path against the local fake server. Synthetic secrets only.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from test_folder_sync_client import SECRET, SCRIPT, Env, basic  # noqa: F401  (fixtures below)
from fake_sync_server import FakeSync

WRONG = "wrong-" + "cd" * 20


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


@pytest.fixture
def fake():
    with FakeSync(SECRET) as f:
        yield f


def secret_file(path: pathlib.Path, text: str, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)
    return path


def claude_data(home: pathlib.Path, url: str | None, secret=SECRET, name="eniglore-claude-enigtech",
                config_dir: pathlib.Path | None = None, mode=0o600):
    folder = (config_dir or home / ".claude") / "plugins" / "data" / name
    secret_file(folder / "client-secret", secret + "\n", mode)
    if url is not None:
        (folder / "client-url").write_text(url + "\n")
    return folder


def copilot_config(home: pathlib.Path, url: str | None, secret=SECRET, mode=0o600, raw=None,
                   copilot_home: pathlib.Path | None = None):
    path = (copilot_home or home / ".copilot") / "mcp-config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if raw is None:
        entry = {"type": "http", "headers": {"X-Ragbit-Secret": secret}, "tools": ["*"]}
        if url is not None:
            entry["url"] = url
        raw = json.dumps({"mcpServers": {"other": {"type": "http", "url": "https://other.invalid/mcp",
                                                   "headers": {"X-Other": "other-" + "ef" * 20}},
                                         "eniglore-server": entry}, "theme": "dark"})
    path.write_text(raw)
    path.chmod(mode)
    return path


def config_files(home: pathlib.Path, url: str, secret=SECRET):
    secret_file(home / ".config" / "ragbitd" / "client-secret", secret + "\n")
    (home / ".config" / "ragbitd" / "client-url").write_text(url + "\n")


def secrets_seen(fake):
    return {r["headers"].get("x-ragbit-secret") for r in fake.requests}


def no_leak(r, *values):
    out = r.stdout + r.stderr
    for v in values:
        assert v not in out


# ---agent claude-code ----------------------------------------------------------

def test_claude_copy_is_used(env, fake):
    basic(env)
    claude_data(env.home, fake.url)
    r = env.run("--dry-run", "--agent", "claude-code", secret=False)
    assert r.rc == 0, r.stderr
    assert secrets_seen(fake) == {SECRET}
    no_leak(r, SECRET)


def test_claude_config_dir(env, fake):
    basic(env)
    cfg = env.tmp / "claude-cfg"
    claude_data(env.home, fake.url, config_dir=cfg)
    r = env.run("--dry-run", "--agent", "claude-code", secret=False, env={"CLAUDE_CONFIG_DIR": str(cfg)})
    assert r.rc == 0, r.stderr
    # under CLAUDE_CONFIG_DIR the default ~/.claude is not looked at
    claude_data(env.home, fake.url, secret=WRONG)
    r = env.run("--dry-run", "--agent", "claude-code", secret=False, env={"CLAUDE_CONFIG_DIR": str(cfg)})
    assert r.rc == 0, r.stderr
    assert secrets_seen(fake) == {SECRET}


def test_tc227_explicit_sources_win_and_agent_beats_config(env, fake):
    basic(env)
    claude_data(env.home, "https://wrong.invalid/mcp", secret=WRONG)
    # --secret-file and --url win over the agent
    r = env.run("--dry-run", "--agent", "claude-code", url=fake.url)
    assert r.rc == 0, r.stderr
    # RAGBIT_SECRET_FILE and RAGBIT_URL win over the agent
    r = env.run("--dry-run", "--agent", "claude-code", secret=False,
                env={"RAGBIT_SECRET_FILE": str(env.secret_file), "RAGBIT_URL": fake.url})
    assert r.rc == 0, r.stderr
    assert secrets_seen(fake) == {SECRET}
    # the agent's copy wins over ~/.config/ragbitd/
    claude_data(env.home, fake.url)
    config_files(env.home, "https://wrong.invalid/mcp", secret=WRONG)
    r = env.run("--dry-run", "--agent", "claude-code", secret=False)
    assert r.rc == 0, r.stderr
    assert secrets_seen(fake) == {SECRET}


def test_falls_through_to_config_files(env, fake):
    basic(env)
    config_files(env.home, fake.url)
    r = env.run("--dry-run", "--agent", "claude-code", secret=False)
    assert r.rc == 0, r.stderr
    # a copy without client-url takes the URL from the next source
    claude_data(env.home, None)
    (env.home / ".config" / "ragbitd" / "client-secret").write_text(WRONG + "\n")
    r = env.run("--dry-run", "--agent", "claude-code", secret=False)
    assert r.rc == 0, r.stderr
    assert secrets_seen(fake) == {SECRET}


def test_nothing_anywhere_names_the_plugin_setting(env, fake):
    basic(env)
    r = env.run("--dry-run", "--agent", "claude-code", secret=False, url=fake.url)
    assert r.rc == 2 and fake.requests == []
    assert "claude plugin configure" in r.stderr and "client-secret" in r.stderr


def test_two_data_folders_refused(env, fake):
    basic(env)
    claude_data(env.home, fake.url, name="eniglore-claude-enigtech")
    claude_data(env.home, fake.url, name="eniglore-claude-other")
    r = env.run("--dry-run", "--agent", "claude-code", secret=False)
    assert r.rc == 2 and fake.requests == []
    assert "eniglore-claude-enigtech" in r.stderr and "eniglore-claude-other" in r.stderr
    assert "--secret-file" in r.stderr
    no_leak(r, SECRET)


@pytest.mark.parametrize("problem", ["mode", "empty", "two_lines"])
def test_bad_copy_refused(env, fake, problem):
    basic(env)
    if problem == "mode":
        claude_data(env.home, fake.url, mode=0o640)
    elif problem == "empty":
        claude_data(env.home, fake.url, secret="  ")
    else:
        claude_data(env.home, fake.url, secret=SECRET + "\nsecond")
    config_files(env.home, fake.url)  # a working fallback must not hide the problem
    r = env.run("--dry-run", "--agent", "claude-code", secret=False)
    assert r.rc == 2 and fake.requests == []
    no_leak(r, SECRET)


# ---agent copilot-cli ------------------------------------------------------------

def test_copilot_entry_is_used(env, fake):
    basic(env)
    copilot_config(env.home, fake.url)
    r = env.run("--dry-run", "--agent", "copilot-cli", secret=False)
    assert r.rc == 0, r.stderr
    assert secrets_seen(fake) == {SECRET}
    no_leak(r, SECRET, "other-" + "ef" * 20, "other.invalid")


def test_copilot_home(env, fake):
    basic(env)
    ch = env.tmp / "copilot-home"
    copilot_config(env.home, fake.url, copilot_home=ch)
    copilot_config(env.home, "https://wrong.invalid/mcp", secret=WRONG)
    r = env.run("--dry-run", "--agent", "copilot-cli", secret=False, env={"COPILOT_HOME": str(ch)})
    assert r.rc == 0, r.stderr
    assert secrets_seen(fake) == {SECRET}


def test_tc228_explicit_sources_win_and_agent_beats_config(env, fake):
    basic(env)
    copilot_config(env.home, "https://wrong.invalid/mcp", secret=WRONG)
    r = env.run("--dry-run", "--agent", "copilot-cli", url=fake.url)
    assert r.rc == 0, r.stderr
    r = env.run("--dry-run", "--agent", "copilot-cli", secret=False,
                env={"RAGBIT_SECRET_FILE": str(env.secret_file), "RAGBIT_URL": fake.url})
    assert r.rc == 0, r.stderr
    copilot_config(env.home, fake.url)
    config_files(env.home, "https://wrong.invalid/mcp", secret=WRONG)
    r = env.run("--dry-run", "--agent", "copilot-cli", secret=False)
    assert r.rc == 0, r.stderr
    assert secrets_seen(fake) == {SECRET}


@pytest.mark.parametrize("raw", [
    None,                                         # no file
    "not json",
    json.dumps({"mcpServers": {"other": {}}}),
    json.dumps({"mcpServers": {"eniglore-server": {"url": "https://wrong.invalid/mcp", "headers": {}}}}),
    json.dumps({"mcpServers": {"eniglore-server": {"headers": {"X-Ragbit-Secret": ""}}}}),
    json.dumps({"mcpServers": {"eniglore-server": {"headers": {"X-Ragbit-Secret": "a\nb"}}}}),
    json.dumps({"mcpServers": []}),
])
def test_unusable_entry_falls_through(env, fake, raw):
    basic(env)
    if raw is not None:
        copilot_config(env.home, None, raw=raw)
    config_files(env.home, fake.url)
    r = env.run("--dry-run", "--agent", "copilot-cli", secret=False)
    assert r.rc == 0, (raw, r.stderr)
    assert secrets_seen(fake) == {SECRET}


def test_entry_without_url_uses_next_url(env, fake):
    basic(env)
    copilot_config(env.home, None)
    r = env.run("--dry-run", "--agent", "copilot-cli", secret=False, env={"RAGBIT_URL": fake.url})
    assert r.rc == 0, r.stderr
    r = env.run("--dry-run", "--agent", "copilot-cli", secret=False)
    assert r.rc == 2 and "client-url" in r.stderr


def test_group_readable_config_refused(env, fake):
    basic(env)
    path = copilot_config(env.home, fake.url, mode=0o644)
    config_files(env.home, fake.url)
    r = env.run("--dry-run", "--agent", "copilot-cli", secret=False)
    assert r.rc == 2 and fake.requests == []
    assert str(path) in r.stderr and "chmod 600" in r.stderr
    no_leak(r, SECRET)


def test_bad_scheme_refused(env, fake):
    basic(env)
    copilot_config(env.home, "http://example.com/mcp")
    r = env.run("--dry-run", "--agent", "copilot-cli", secret=False)
    assert r.rc == 2 and fake.requests == []


def test_nothing_anywhere_names_the_setup(env, fake):
    basic(env)
    r = env.run("--dry-run", "--agent", "copilot-cli", secret=False, url=fake.url)
    assert r.rc == 2 and fake.requests == []
    assert "setup" in r.stderr and "mcp-config.json" in r.stderr


# without --agent, unknown agent, no leaks ----------------------------------------

def test_without_agent_no_agent_file_is_read(env, fake):
    basic(env)
    claude_data(env.home, fake.url)
    copilot_config(env.home, fake.url)
    r = env.run("--dry-run", secret=False, url=fake.url)
    assert r.rc == 2 and fake.requests == []
    assert "client-secret" in r.stderr


def test_unknown_agent(env, fake):
    basic(env)
    r = env.run("--dry-run", "--agent", "codex", url=fake.url)
    assert r.rc == 2 and fake.requests == []


@pytest.mark.parametrize("agent", ["claude-code", "copilot-cli"])
def test_apply_and_json_never_show_the_secret(env, fake, agent):
    basic(env)
    if agent == "claude-code":
        claude_data(env.home, fake.url)
    else:
        copilot_config(env.home, fake.url)
    r = env.run("--agent", agent, secret=False)
    assert r.rc == 0, r.stderr
    assert r.report["outcome"] == "applied"
    no_leak(r, SECRET, "other-" + "ef" * 20)
    for req in fake.requests:
        assert req["headers"]["x-ragbit-secret"] == SECRET
        assert SECRET not in json.dumps(req["args"] or {})
