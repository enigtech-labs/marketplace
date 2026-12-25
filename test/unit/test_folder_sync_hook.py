"""The eniglore-claude hook that keeps a
copy of the plugin's own secret and URL for the folder-sync script. Synthetic secrets only."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess

import pytest

from pluginkit import HOOK, PLUGIN

COPY_HOOK = PLUGIN / "hooks" / "folder-sync-secret.sh"
SECRET = "s3cr3t-" + "ab" * 20
OTHER = "n3w-" + "cd" * 20
SERVER = "eniglore.example.com/mcp"


def run(data, secret=SECRET, server=SERVER, shell="sh", extra=None):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8"}
    if data is not None:
        env["CLAUDE_PLUGIN_DATA"] = str(data)
    if secret is not None:
        env["CLAUDE_PLUGIN_OPTION_SECRET"] = secret
    if server is not None:
        env["CLAUDE_PLUGIN_OPTION_SERVER"] = server
    env.update(extra or {})
    return subprocess.run([shell, str(COPY_HOOK)], env=env, capture_output=True, text=True, timeout=10)


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_writes_both_files_private(tmp_path):
    data = tmp_path / "data" / "eniglore-claude-enigtech"
    r = run(data)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""
    assert (data / "client-secret").read_text() == SECRET + "\n"
    assert (data / "client-url").read_text() == "https://" + SERVER + "\n"
    assert mode(data) == 0o700
    assert mode(data / "client-secret") == 0o600 and mode(data / "client-url") == 0o600
    assert sorted(p.name for p in data.iterdir()) == ["client-secret", "client-url"]  # no temp left


def test_existing_folder_is_made_private(tmp_path):
    data = tmp_path / "data"
    data.mkdir(mode=0o755)
    data.chmod(0o755)
    assert run(data).returncode == 0
    assert mode(data) == 0o700


def test_unchanged_values_are_not_rewritten(tmp_path):
    data = tmp_path / "data"
    run(data)
    before = {n: (data / n).stat() for n in ("client-secret", "client-url")}
    os.utime(data / "client-secret", (1, 1))
    os.utime(data / "client-url", (1, 1))
    assert run(data).returncode == 0
    for n, st in before.items():
        now = (data / n).stat()
        assert now.st_ino == st.st_ino and now.st_mtime == 1, n


def test_new_secret_and_server_replace_the_copy(tmp_path):
    data = tmp_path / "data"
    run(data)
    assert run(data, secret=OTHER, server="other.example.org:8443/x/mcp").returncode == 0
    assert (data / "client-secret").read_text() == OTHER + "\n"
    assert (data / "client-url").read_text() == "https://other.example.org:8443/x/mcp\n"
    assert mode(data / "client-secret") == 0o600


@pytest.mark.parametrize("server", ["", "https://x.example/mcp", "a b/mcp", "user@x/mcp", "x/mcp?q", None])
def test_invalid_server_removes_url(tmp_path, server):
    data = tmp_path / "data"
    run(data)
    r = run(data, server=server)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""
    assert not (data / "client-url").exists()
    assert (data / "client-secret").read_text() == SECRET + "\n"


@pytest.mark.parametrize("secret", ["", "a\tb", "a\rb", None])
def test_unusable_secret_removes_copy(tmp_path, secret):
    data = tmp_path / "data"
    run(data)
    r = run(data, secret=secret)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""
    assert not (data / "client-secret").exists()
    assert (data / "client-url").exists()


def test_no_data_folder_writes_nothing(tmp_path):
    r = run(None, extra={"HOME": str(tmp_path)})
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""
    assert list(tmp_path.iterdir()) == []


def test_unwritable_folder_still_exits_0(tmp_path):
    parent = tmp_path / "ro"
    parent.mkdir()
    parent.chmod(0o500)
    try:
        r = run(parent / "data")
        assert r.returncode == 0 and r.stdout == "" and r.stderr == ""
    finally:
        parent.chmod(0o700)


def test_secret_only_through_printf_builtin():
    code = "\n".join(l for l in COPY_HOOK.read_text().splitlines() if not l.lstrip().startswith("#"))
    uses = [l.strip() for l in code.splitlines() if "CLAUDE_PLUGIN_OPTION_SECRET" in l or "$secret" in l
            or "${secret" in l]
    assert uses, "the hook does not read the secret"
    for line in uses:
        if "CLAUDE_PLUGIN_OPTION_SECRET" in line:
            assert re.fullmatch(r"secret=\$\{CLAUDE_PLUGIN_OPTION_SECRET-\}", line), line
            continue
        # every other use is a test ([ ], case) or printf, both shell builtins
        assert re.match(r"(printf |case |\[ |if |elif |\*)", line) or "printf '%s" in line, line
    for word in ("curl", "wget", "python", "echo \"$secret", "set -x"):
        assert word not in code, word


def test_shell_shape():
    assert os.access(COPY_HOOK, os.X_OK)
    assert COPY_HOOK.read_text().splitlines()[0] == "#!/bin/sh"


def test_runs_under_dash(tmp_path):
    if shutil.which("dash") is None:
        pytest.skip("dash not installed")
    data = tmp_path / "data"
    r = run(data, shell="dash")
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""
    assert (data / "client-secret").read_text() == SECRET + "\n"


def test_shellcheck():
    if shutil.which("shellcheck") is None:
        pytest.skip("shellcheck not installed")
    proc = subprocess.run(["shellcheck", "-s", "sh", str(COPY_HOOK)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout


def test_hooks_json_lists_both_hooks():
    h = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())
    (entry,) = h["hooks"]["SessionStart"]
    notebook, copy = entry["hooks"]
    assert notebook["command"] == "${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh"
    assert copy == {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/folder-sync-secret.sh",
                    "timeout": 5}


def test_notebook_hook_unchanged_in_role():
    # the notebook hook keeps its read-only contract; the copy lives elsewhere
    assert "client-secret" not in HOOK.read_text()
    assert "CLAUDE_PLUGIN_OPTION" not in HOOK.read_text()
