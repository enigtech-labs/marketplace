"""No plugin names a real server and none has a default: the user always gives it."""

import json
import os
import subprocess

from pluginkit import COPILOT, MARKETPLACE, PLUGIN

PLUGINS = MARKETPLACE / "plugins"
CHATGPT = PLUGINS / "eniglore-chatgpt-desktop"
REAL_HOSTS = ("enigtech" + ".com", "ragbit-dev")
SECRET = "fake-secret-for-tests"


def shipped_files():
    for plugin in sorted(PLUGINS.iterdir()):
        for path in sorted(plugin.rglob("*")):
            if path.is_file() and path.suffix != ".md" and path.name != "LICENSE":
                yield path


def test_no_real_host_in_any_plugin_file():
    for path in shipped_files():
        text = path.read_text(encoding="utf-8")
        for host in REAL_HOSTS:
            assert host not in text, (path, host)


def test_no_real_server_in_readmes():
    for plugin in sorted(PLUGINS.iterdir()):
        text = (plugin / "README.md").read_text(encoding="utf-8")
        assert "enigtech" + ".com" not in text, plugin.name
        assert "default is `ragbit" not in text, plugin.name


# eniglore-claude ---------------------------------------------------------------------

def test_claude_server_setting_has_no_default():
    server = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["userConfig"]["server"]
    assert "default" not in server
    assert server["required"] is True


# eniglore-copilot --------------------------------------------------------------------

def run_copilot_setup(tmp_path, *args):
    secret = tmp_path / "secret"
    secret.write_text(SECRET + "\n")
    secret.chmod(0o600)
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "HOME": str(home),
           "COPILOT_HOME": str(tmp_path / "copilot")}
    return subprocess.run(["sh", str(COPILOT / "bin" / "setup.sh"), *args, "--secret-file", str(secret)],
                          env=env, capture_output=True, text=True, timeout=30,
                          stdin=subprocess.DEVNULL)


def test_copilot_setup_requires_server(tmp_path):
    proc = run_copilot_setup(tmp_path)
    assert proc.returncode == 2
    assert "--server" in proc.stderr and "no default" in proc.stderr
    assert not (tmp_path / "copilot" / "mcp-config.json").exists()


def test_copilot_setup_with_server(tmp_path):
    proc = run_copilot_setup(tmp_path, "--server", "eniglore.example.com/mcp")
    assert proc.returncode == 0, proc.stderr
    data = json.loads((tmp_path / "copilot" / "mcp-config.json").read_text())
    assert data["mcpServers"]["eniglore-server"]["url"] == "https://eniglore.example.com/mcp"


def test_copilot_ps1_server_is_mandatory():
    text = (COPILOT / "bin" / "setup.ps1").read_text(encoding="utf-8")
    assert "$Server = '" not in text
    assert "[Parameter(Mandatory = $true, ParameterSetName = 'Set')]" in text


def test_copilot_hook_notices_name_server_option():
    for name, option in (("session-start.sh", "--server HOST/PATH"), ("session-start.ps1", "-Server HOST/PATH")):
        text = (COPILOT / "hooks" / name).read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if "Copilot has no eniglore-server MCP server yet" in l)
        assert option in line, name


# eniglore-chatgpt --------------------------------------------------------------------

def test_chatgpt_source_has_placeholder_server():
    server = json.loads((CHATGPT / "mcp.json").read_text())["mcpServers"]["eniglore-server"]
    assert server["url"] == "https://eniglore.example.com/mcp"
