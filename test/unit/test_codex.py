"""the Codex CLI plugin eniglore-codex.

Offline: no network, no real secret, no Codex call. setup.sh runs against
fixture config.toml files in a temporary CODEX_HOME.
Needs the `jsonschema` package (Draft 2020-12) and Python >= 3.11 (tomllib).
"""

import json
import os
import re
import shutil
import stat
import subprocess
import tomllib

import jsonschema
import pytest

from pluginkit import MARKETPLACE, PLUGIN, fill_policy

CODEX = MARKETPLACE / "plugins" / "eniglore-codex"
HOOK = CODEX / "hooks" / "session-start.sh"
SETUP = CODEX / "bin" / "setup.sh"
HEADERS = CODEX / "bin" / "headers.sh"
SCHEMAS = MARKETPLACE / "test" / "unit" / "schemas" / "agent-plugins-1.0.0"
CODEX_SKILLS = {"search": "eniglore-codex:search", "contribute": "eniglore-codex:contribute"}
DEV_URL = "https://eniglore.example.com/mcp"
SECRET = "fixture-Secret_0123456789+/=abc"  # test value, not a real secret
MARKER = "# eniglore-codex: managed by bin/setup.sh"

BASE_CONFIG = """\
# my settings
model = "gpt-5"
approval_policy = "on-request"

[features]
apps = false

[mcp_servers.other]
command = "other-server"

[plugins."eniglore-codex@enigtech"]
enabled = true
"""


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


# package ---------------------------------------------------------------------

def test_manifest_schema_and_fields():
    manifest = load(CODEX / "plugin.json")
    jsonschema.Draft202012Validator(load(SCHEMAS / "plugin.schema.json")).validate(manifest)
    assert manifest["$schema"].startswith("https://agent-plugins.org/schemas/1.0.0/")
    assert manifest["name"] == "eniglore-codex"
    assert manifest["version"] == "1.0.2"
    assert manifest["license"] == "MIT"
    hooks = manifest["extensions"]["com.openai"]["hooks"]
    assert hooks == "./hooks/hooks.json"
    assert (CODEX / hooks).is_file()


def test_no_mcp_file_and_shared_licence():
    for rel in ("mcp.json", ".mcp.json", ".claude-plugin", ".codex-plugin"):
        assert not (CODEX / rel).exists(), rel
    assert (CODEX / "LICENSE").read_bytes() == (PLUGIN / "LICENSE").read_bytes()
    for rel in ("hooks/session-start.sh", "bin/setup.sh", "bin/headers.sh", "README.md"):
        assert (CODEX / rel).is_file(), rel


# hook ------------------------------------------------------------------------

def run_hook(tmp_path, config=None):
    home = tmp_path / "codex-home"
    home.mkdir(exist_ok=True)
    if config is not None:
        (home / "config.toml").write_text(config)
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "CODEX_HOME": str(home)}
    proc = subprocess.run(["sh", str(HOOK)], input='{"hook_event_name":"SessionStart"}',
                          capture_output=True, text=True, env=env, timeout=10)
    return proc


def test_hooks_json():
    data = load(CODEX / "hooks" / "hooks.json")
    entries = data["hooks"]["SessionStart"]
    assert len(entries) == 1 and len(entries[0]["hooks"]) == 1
    hook = entries[0]["hooks"][0]
    assert hook["type"] == "command"
    assert hook["command"] == 'sh "${PLUGIN_ROOT}/hooks/session-start.sh"'
    assert set(data["hooks"]) == {"SessionStart"}


def test_policy_with_connection(tmp_path):
    config = BASE_CONFIG + f'\n{MARKER}\n[mcp_servers.eniglore-server]\nurl = "{DEV_URL}"\n'
    proc = run_hook(tmp_path, config)
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert set(data) == {"hookSpecificOutput"}
    out = data["hookSpecificOutput"]
    assert out["hookEventName"] == "SessionStart"
    policy = (CODEX / "policy" / "notebook-policy.md").read_text()
    assert out["additionalContext"] == fill_policy(policy, "codex-cli", CODEX_SKILLS)
    assert "{{" not in out["additionalContext"]
    assert "role `codex-cli`" in out["additionalContext"]
    assert "`codex-cli/<topic-slug>`" in out["additionalContext"]


@pytest.mark.parametrize("config", [None, "", BASE_CONFIG])
def test_notice_without_connection(tmp_path, config):
    proc = run_hook(tmp_path, config)
    assert proc.returncode == 0, proc.stderr
    context = json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "no eniglore-server entry is set up" in context
    assert "bin/setup.sh" in context


def test_prints_no_config_values(tmp_path):
    config = (BASE_CONFIG + f'\n{MARKER}\n[mcp_servers.eniglore-server]\nurl = "https://h.example/mcp"\n'
              'http_headers_helper = "sh \'/x/marker-helper-path.sh\'"\n')
    proc = run_hook(tmp_path, config)
    assert "h.example" not in proc.stdout
    assert "marker-helper-path" not in proc.stdout
    assert "gpt-5" not in proc.stdout


# skills ----------------------------------------------------------------------

def test_skills_are_claudes():
    skills = sorted(p.name for p in (CODEX / "skills").iterdir())
    assert skills == ["contribute", "search"]
    for name in skills:
        assert ((CODEX / "skills" / name / "SKILL.md").read_bytes()
                == (PLUGIN / "skills" / name / "SKILL.md").read_bytes())


# setup ---------------------------------------------------------------

class Setup:
    """A temporary CODEX_HOME, a secret file and a python3 shim that records argv and env."""

    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.home = tmp_path / "codex-home"
        self.home.mkdir()
        self.secret_file = tmp_path / "secret.txt"
        self.secret_file.write_text(SECRET + "\n")
        self.secret_file.chmod(0o600)
        shim = tmp_path / "shim"
        shim.mkdir()
        self.log = tmp_path / "python3-calls.log"
        real = shutil.which("python3")
        (shim / "python3").write_text(
            "#!/bin/sh\n"
            f"{{ printf 'ARGV:'; printf ' %s' \"$@\"; printf '\\n'; env; }} >> '{self.log}'\n"
            f"exec '{real}' \"$@\"\n")
        (shim / "python3").chmod(0o755)
        self.path = f"{shim}:{os.environ['PATH']}"

    @property
    def config(self):
        return self.home / "config.toml"

    def write_config(self, text):
        self.config.write_text(text)
        self.config.chmod(0o600)

    def run(self, *args, stdin=None, home=None):
        env = {"PATH": self.path, "HOME": str(self.tmp), "CODEX_HOME": str(home or self.home)}
        return subprocess.run(["sh", str(SETUP), *args], capture_output=True, text=True,
                              env=env, timeout=30,
                              input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL)

    def add(self, *extra, server=DEV_URL.removeprefix("https://")):
        # setup has no default server: tests always pass one
        args = ["--secret-file", str(self.secret_file), *extra]
        if server:
            args = ["--server", server, *args]
        return self.run(*args)

    def parsed(self):
        return tomllib.loads(self.config.read_text())

    def state(self):
        files = {}
        for path in sorted(self.home.rglob("*")):
            if path.is_file():
                files[str(path.relative_to(self.home))] = (path.read_bytes(),
                                                           stat.S_IMODE(path.stat().st_mode))
        return files


@pytest.fixture
def setup(tmp_path):
    return Setup(tmp_path)


def outside_block(text):
    """The text without setup's marker line (and the blank line before it) and the eniglore-server tables."""
    out, skipping = [], False
    for line in text.splitlines(keepends=True):
        if line.startswith("# eniglore-codex:"):
            if out and out[-1] == "\n":
                out.pop()
            continue
        header = re.match(r"^\s*\[\[?\s*([^\]]*)\]", line)
        if header:
            skipping = re.sub(r"[\s\"']", "", header.group(1)).split(".")[:2] == ["mcp_servers", "eniglore-server"]
        if not skipping:
            out.append(line)
    return "".join(out)


CODEX_HOOK_STATE = """
[hooks.state]

[hooks.state."eniglore-codex@enigtech:hooks/hooks.json:session_start:0:0"]
trusted_hash = "sha256:aaaa"
trusted_content_hash = "sha256:bbbb"
"""


def codex_rewrites(setup):
    """What Codex itself does to config.toml after setup: a key
    added to the eniglore-server table (tool approval) and hook-trust tables appended at the end."""
    text = setup.config.read_text()
    text = re.sub(r"(http_headers_helper = [^\n]*\n)", r'\1default_tools_approval_mode = "approve"\n', text)
    # Codex (toml_edit) appends new tables before the document's trailing comment lines
    lines = text.splitlines(keepends=True)
    cut = len(lines)
    while cut and lines[cut - 1].lstrip().startswith("#"):
        cut -= 1
    setup.write_config("".join(lines[:cut]) + CODEX_HOOK_STATE + "".join(lines[cut:]))


def assert_no_secret(setup, proc):
    assert SECRET not in proc.stdout and SECRET not in proc.stderr
    if setup.config.exists():
        assert SECRET not in setup.config.read_text()
    if setup.log.exists():
        assert SECRET not in setup.log.read_text()  # not in python3's argv or env


@pytest.mark.parametrize("initial", [None, "", BASE_CONFIG, "model = \"x\"\n# no newline at end"])
def test_add(setup, initial):
    if initial is not None:
        setup.write_config(initial)
    proc = setup.add()
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert f"eniglore-server: added {DEV_URL}" in proc.stdout
    assert "/hooks" in proc.stdout
    data = setup.parsed()
    helper = f"sh '{setup.home}/eniglore-server/headers.sh'"
    assert data["mcp_servers"]["eniglore-server"] == {"url": DEV_URL, "http_headers_helper": helper}
    text = setup.config.read_text()
    if initial:
        assert outside_block(text).rstrip("\n") == initial.rstrip("\n")
    assert stat.S_IMODE(setup.config.stat().st_mode) == 0o600
    folder = setup.home / "eniglore-server"
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert stat.S_IMODE((folder / "secret").stat().st_mode) == 0o600
    assert (folder / "secret").read_text().strip() == SECRET
    assert (folder / "headers.sh").read_bytes() == HEADERS.read_bytes()
    assert_no_secret(setup, proc)


def test_server_option(setup):
    proc = setup.add(server="ragbit.example.org:8443/mcp")
    assert proc.returncode == 0, proc.stderr
    assert setup.parsed()["mcp_servers"]["eniglore-server"]["url"] == "https://ragbit.example.org:8443/mcp"


def test_hidden_prompt_reads_stdin_tty_only(setup):
    proc = setup.run("--server", "eniglore.example.com/mcp", stdin=SECRET + "\n")  # stdin is not a terminal
    assert proc.returncode == 2
    assert "--secret-file" in proc.stderr
    assert not setup.config.exists()


def test_rerun_replaces(setup):
    setup.write_config(BASE_CONFIG)
    assert setup.add().returncode == 0
    proc = setup.add(server="other.example/mcp")
    assert proc.returncode == 0, proc.stderr
    assert "eniglore-server: replaced https://other.example/mcp" in proc.stdout
    text = setup.config.read_text()
    assert text.count(MARKER) == 1 and text.count("[mcp_servers.eniglore-server]") == 1
    assert setup.parsed()["mcp_servers"]["eniglore-server"]["url"] == "https://other.example/mcp"


UNMANAGED = BASE_CONFIG + """
[mcp_servers.eniglore-server]
url = "https://ragbitd.example.com/mcp"
http_headers = { "X-Ragbit-Secret" = "<hand-written-value>" }

[mcp_servers.eniglore-server.tools.knowledge_search]
approval_mode = "approve"

[profiles.work]
model = "y"
"""


def test_unmanaged_refused_then_forced(setup):
    setup.write_config(UNMANAGED)
    before = setup.state()
    proc = setup.add()
    assert proc.returncode == 2
    assert "--force" in proc.stderr
    assert "<hand-written-value>" not in proc.stdout + proc.stderr
    assert setup.state() == before
    proc = setup.add("--force")
    assert proc.returncode == 0, proc.stderr
    data = setup.parsed()
    assert data["mcp_servers"]["eniglore-server"]["url"] == DEV_URL
    assert "tools" not in data["mcp_servers"]["eniglore-server"]
    assert data["profiles"]["work"]["model"] == "y"
    assert data["mcp_servers"]["other"]["command"] == "other-server"
    assert "<hand-written-value>" not in setup.config.read_text()


@pytest.mark.parametrize("form", [
    '[mcp_servers]\neniglore-server = { url = "https://x.example/mcp" }\n',
    '[mcp_servers]\neniglore-server.url = "https://x.example/mcp"\n',
    'mcp_servers.eniglore-server.url = "https://x.example/mcp"\n',
])
def test_inline_forms_refused_even_forced(setup, form):
    setup.write_config(form)
    before = setup.state()
    for extra in ((), ("--force",)):
        proc = setup.add(*extra)
        assert proc.returncode == 2, proc.stdout + proc.stderr
        assert "by hand" in proc.stderr
    assert setup.state() == before


def test_rerun_keeps_codex_additions(setup):
    setup.write_config(BASE_CONFIG)
    assert setup.add().returncode == 0
    codex_rewrites(setup)
    proc = setup.add(server="other.example/mcp")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = setup.parsed()
    assert data["mcp_servers"]["eniglore-server"]["url"] == "https://other.example/mcp"
    assert data["mcp_servers"]["eniglore-server"]["default_tools_approval_mode"] == "approve"
    state = data["hooks"]["state"]["eniglore-codex@enigtech:hooks/hooks.json:session_start:0:0"]
    assert state == {"trusted_hash": "sha256:aaaa", "trusted_content_hash": "sha256:bbbb"}
    assert data["model"] == "gpt-5"


def test_remove_keeps_codex_additions(setup):
    setup.write_config(BASE_CONFIG)
    assert setup.add().returncode == 0
    codex_rewrites(setup)
    proc = setup.run("--remove")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = setup.parsed()
    assert "eniglore-server" not in data.get("mcp_servers", {})
    assert data["hooks"]["state"]["eniglore-codex@enigtech:hooks/hooks.json:session_start:0:0"]
    text = setup.config.read_text()
    assert "# eniglore-codex" not in text
    assert text == BASE_CONFIG + CODEX_HOOK_STATE


def test_remove(setup):
    setup.write_config(BASE_CONFIG)
    assert setup.add().returncode == 0
    proc = setup.run("--remove")
    assert proc.returncode == 0, proc.stderr
    assert "eniglore-server: removed" in proc.stdout
    assert setup.config.read_text() == BASE_CONFIG
    assert not (setup.home / "eniglore-server").exists()
    proc = setup.run("--remove")
    assert proc.returncode == 0
    assert "eniglore-server: not set up" in proc.stdout
    assert setup.config.read_text() == BASE_CONFIG


def test_remove_leaves_unmanaged_entry(setup):
    setup.write_config(UNMANAGED)
    before = setup.state()
    proc = setup.run("--remove")
    assert proc.returncode == 2
    assert setup.state() == before


@pytest.mark.parametrize("server", ["https://x.example/mcp", "x.example /mcp", "u@x.example/mcp",
                                    "x.example/mcp?a=1", "x.example/mcp#f", ""])
def test_bad_server(setup, server):
    setup.write_config(BASE_CONFIG)
    before = setup.state()
    proc = setup.run("--server", server, "--secret-file", str(setup.secret_file))
    assert proc.returncode == 2
    assert "without https://" in proc.stderr
    assert setup.state() == before


@pytest.mark.parametrize("mode", [0o640, 0o604, 0o644])
def test_secret_file_access(setup, mode):
    setup.secret_file.chmod(mode)
    proc = setup.add()
    assert proc.returncode == 2
    assert "group or other" in proc.stderr
    assert not setup.config.exists()


def test_empty_secret(setup):
    setup.secret_file.write_text("\n")
    proc = setup.add()
    assert proc.returncode == 2
    assert "empty" in proc.stderr
    assert not setup.config.exists()


def test_unparsable_config(setup):
    setup.write_config('model = "x\n[broken\n')
    before = setup.state()
    proc = setup.add()
    assert proc.returncode == 2
    assert "config.toml" in proc.stderr
    assert setup.state() == before


def test_quote_in_codex_home(setup, tmp_path):
    odd = tmp_path / "it's"
    odd.mkdir()
    proc = setup.run("--server", "eniglore.example.com/mcp", "--secret-file", str(setup.secret_file), home=odd)
    assert proc.returncode == 2
    assert "'" in proc.stderr
    assert not (odd / "config.toml").exists()


@pytest.mark.parametrize("args", [("--secret", SECRET), ("--bogus",), ("--remove", "--force")])
def test_unknown_or_bad_options(setup, args):
    proc = setup.run(*args)
    assert proc.returncode == 2
    assert SECRET not in proc.stdout + proc.stderr
    assert not setup.config.exists()


def test_leftover_warnings(setup):
    leftovers = BASE_CONFIG + """
[mcp_servers.ragbit]
url = "https://ragbit.example.com/mcp"
http_headers = { "X-Ragbit-Secret" = "<old-hand-value>" }
"""
    setup.write_config(leftovers)
    (setup.home / "AGENTS.md").write_text("Use knowledge_search before work.\n")
    proc = setup.add()
    assert proc.returncode == 0, proc.stderr
    assert "mcp_servers.ragbit" in proc.stderr
    assert "AGENTS.md" in proc.stderr
    for value in ("ragbit.example.com", "<old-hand-value>"):
        assert value not in proc.stdout + proc.stderr
    text = setup.config.read_text()
    assert outside_block(text).rstrip("\n") == leftovers.rstrip("\n")
    assert (setup.home / "AGENTS.md").read_text() == "Use knowledge_search before work.\n"


@pytest.mark.parametrize("secret", ['a"b\\c d', "plain-value", "x" * 200])
def test_headers_helper(tmp_path, secret):
    folder = tmp_path / "with space"
    folder.mkdir()
    shutil.copy(HEADERS, folder / "headers.sh")
    (folder / "secret").write_text(secret + "\n")
    proc = subprocess.run(["sh", "-c", f"sh '{folder}/headers.sh'"], capture_output=True,
                          text=True, timeout=10, cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == {"X-Ragbit-Secret": secret}


# docs ------------------------------------------------------------------------

def test_readme():
    text = (CODEX / "README.md").read_text()
    for word in ("0.179.0", "python3", "codex plugin marketplace add enigtech-labs/marketplace",
                 "codex plugin add eniglore-codex@enigtech", "bin/setup.sh", "--secret-file",
                 "/hooks", "codex plugin marketplace upgrade enigtech", "--remove",
                 "codex plugin remove eniglore-codex@enigtech", "<person>-cli", "sam-cli",
                 "default_tools_approval_mode", "ChatGPT", "apps", "codex-cli", "--force",
                 "AGENTS.md"):
        assert word in text, word
    assert re.search(r"not\s+(the\s+)?`full`", text)
    # hook as modified after every update and it must be trusted again each time
    assert re.search(r"after\s+every\s+update", text)
    assert "only if a later version changes the hook" not in text
    root = (MARKETPLACE / "README.md").read_text()
    assert "eniglore-codex" in root


# secrets ---------------------------------------------------------------------

def test_scan_covers_codex():
    from test_texts import SCAN_ROOTS
    assert any(root == MARKETPLACE or root in CODEX.parents for root in SCAN_ROOTS)
    for path in CODEX.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            assert "Bearer " not in text, path
            assert "client_secret" not in text, path
            assert SECRET not in text, path


# default server hardcoding the script"
def test_setup_requires_server(setup):
    proc = setup.add(server=None)
    assert proc.returncode == 2
    assert "--server" in proc.stderr
    assert not setup.config.exists()


def test_no_server_host_in_plugin_scripts():
    root = SETUP.parent.parent
    for path in [*sorted((root / "bin").iterdir()), root / "hooks" / "session-start.sh"]:
        text = path.read_text()
        assert "enigtech" not in text, path
        assert "ragbit-dev" not in text, path


def test_hook_notice_names_server_option():
    import json as _json
    env = {"PATH": os.environ["PATH"], "HOME": "/nonexistent", "CODEX_HOME": "/nonexistent/codex"}
    proc = subprocess.run(["sh", str(HOOK)], input='{"hook_event_name":"SessionStart"}',
                          capture_output=True, text=True, env=env, timeout=30)
    ctx = _json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "setup.sh --server" in ctx


def test_setup_next_step_says_trust_after_every_update(setup):
    proc = setup.add()
    assert proc.returncode == 0, proc.stderr
    assert "after every plugin update" in proc.stdout
    assert "hook once" not in proc.stdout


# the predecessor ragbit-codex is still active ----------

NEW_ENTRY = f'\n{MARKER}\n[mcp_servers.eniglore-server]\nurl = "{DEV_URL}"\n'
OLD_ENTRY = '\n[mcp_servers.ragbitd]\nurl = "https://h.example/mcp"\n'


def old_plugin(enabled):
    return f'\n[plugins."eniglore-codex@enigtech"]\nenabled = true\n\n[plugins."ragbit-codex@enigtech"]\nenabled = {enabled}\n'


@pytest.mark.parametrize("extra,parts", [
    (OLD_ENTRY, ["[mcp_servers.ragbitd]"]), (old_plugin("true"), ["codex plugin remove ragbit-codex@enigtech"]),
    (OLD_ENTRY + old_plugin("true"), ["[mcp_servers.ragbitd]", "codex plugin remove ragbit-codex@enigtech"]),
    (old_plugin("false") + '[features]\nenabled = true\n', []), ("", [])])
def test_older_connection_notice(tmp_path, extra, parts):
    context = json.loads(run_hook(tmp_path, BASE_CONFIG + NEW_ENTRY + extra).stdout)["hookSpecificOutput"]["additionalContext"]
    assert ("the older ragbit-codex connection is still active" in context) == bool(parts)
    for part in ("[mcp_servers.ragbitd]", "codex plugin remove ragbit-codex@enigtech"):
        assert (part in context) == (part in parts), part
    assert "h.example" not in context
