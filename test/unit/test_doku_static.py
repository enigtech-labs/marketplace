"""doku-antigravity, doku-chatgpt, doku-claude-web, doku-cursor and doku-qwen: plugins without code. Offline."""

import json
import re

import pytest

from pluginkit import MARKETPLACE

PLUGINS = MARKETPLACE / "plugins"
TOOLS = ["plugin_eniglore_search", "plugin_eniglore_get", "plugin_eniglore_contribute"]
ENDPOINT = "/lib/plugins/mcp/mcp.php"
#          plugin: (name in keys, manifest, policy, skill folder prefix, prefix in texts)
ALL = {"doku-antigravity": ("antigravity", "plugin.json", "rules/AGENTS.md", "doku-", "doku-"),
       "doku-chatgpt": ("chatgpt", "plugin.json", "skills/doku-notebook/SKILL.md", "doku-", "doku-"),
       "doku-claude-web": ("claude-web", ".claude-plugin/plugin.json", "skills/notebook/SKILL.md", "",
                           "doku-claude-web:"),
       "doku-cursor": ("cursor", ".cursor-plugin/plugin.json", "rules/notebook-policy.mdc", "doku-", "doku-"),
       "doku-qwen": ("qwen-code", "qwen-extension.json", "QWEN.md", "", "doku-qwen:")}
each = pytest.mark.parametrize("plugin", ALL)


def read(plugin, rel):
    return (PLUGINS / plugin / rel).read_text(encoding="utf-8")


def load(plugin, rel):
    return json.loads(read(plugin, rel))


def split(text):
    """(front matter as a dict, body)"""
    if not text.startswith("---\n"):
        return {}, text
    head, body = text[4:].split("\n---\n", 1)
    return dict(line.split(": ", 1) for line in head.splitlines()), body


def words(text, agent, prefix):
    """The body without the client's own names and without the hint on how to repair the token."""
    text = " ".join(text.split())
    text = re.sub(r"tell the user that .*? If the tools", "REPAIR If the tools", text)
    for skill in ("search", "contribute"):
        text = text.replace(f"`{prefix}{skill}`", f"`{skill.upper()}`")
    return text.replace(agent, "AGENT")


@each
def test_same_words_as_doku_claude(plugin):
    agent, _, policy, folder, prefix = ALL[plugin]
    pairs = [(policy, "policy/notebook-policy.md")]
    pairs += [(f"skills/{folder}{s}/SKILL.md", f"skills/{s}/SKILL.md") for s in ("search", "contribute")]
    for ours, theirs in pairs:
        assert (words(split(read(plugin, ours))[1], agent, prefix)
                == words(split(read("doku-claude-code", theirs))[1], "claude-code", "/doku-claude-code:")), ours


@each
def test_skills(plugin):
    folders = sorted((PLUGINS / plugin / "skills").iterdir())
    assert len(folders) == (3 if plugin in ("doku-chatgpt", "doku-claude-web") else 2)
    for folder in folders:
        head, _ = split((folder / "SKILL.md").read_text(encoding="utf-8"))
        assert head["name"] == folder.name and 40 < len(head["description"]) <= 1024
    prefix = ALL[plugin][3]
    for skill in ("search", "contribute"):
        assert (split(read(plugin, f"skills/{prefix}{skill}/SKILL.md"))[0]["description"]
                == split(read("doku-claude-code", f"skills/{skill}/SKILL.md"))[0]["description"])


@each
def test_names_licence_and_no_private_words(plugin):
    assert load(plugin, ALL[plugin][1])["name"] == plugin
    assert read(plugin, "LICENSE") == read("doku-claude-code", "LICENSE")
    for path in (PLUGINS / plugin).rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8").replace("enigtech-labs/marketplace", "")
            assert not re.search(r"enigtech|/home/|copilot|codex", text, re.I), path


@pytest.mark.parametrize("plugin,label", [("doku-antigravity", "Not yet tested"), ("doku-cursor", "Not yet tested"),
                                          ("doku-claude-web", "Not yet tested"),
                                          ("doku-chatgpt", "Not yet usable"), ("doku-qwen", "Partly tested")])
def test_the_missing_verification_is_said(plugin, label):
    """Remove a label only after a run in the real client."""
    assert f"> **{label}" in read(plugin, "README.md")
    row = next(line for line in (MARKETPLACE / "README.md").read_text().splitlines() if f"| `{plugin}` |" in line)
    assert label.lower() in row
    if plugin != "doku-qwen":
        assert load(plugin, ALL[plugin][1])["description"].startswith(label)


def test_antigravity_server_and_rule():
    config = load("doku-antigravity", "mcp_config.json")
    server = config["mcpServers"]["eniglore-dokuwiki"]
    assert list(config["mcpServers"]) == ["eniglore-dokuwiki"] and server["enabledTools"] == TOOLS
    assert server["url"] == "${DOKU_WIKI}" + ENDPOINT
    assert server["headers"] == {"Authorization": "Bearer ${DOKU_TOKEN}"}
    assert [v["name"] for v in server["variables"]] == ["DOKU_WIKI", "DOKU_TOKEN"]
    assert not any("default" in v for v in server["variables"])
    # fields of https://antigravity.google/schemas/v1/plugin.json, which allows no others
    assert set(load("doku-antigravity", "plugin.json")) <= {
        "$schema", "name", "displayName", "description", "version", "disabled", "logo", "suggestedPrompts",
        "skills", "author", "homepage", "repository", "license", "keywords", "extensions"}


def test_qwen_server_and_context():
    manifest = load("doku-qwen", "qwen-extension.json")
    server = manifest["mcpServers"]["eniglore-dokuwiki"]
    assert server["httpUrl"] == "${DOKU_QWEN_WIKI}" + ENDPOINT and "url" not in server  # url would mean SSE
    assert server["headers"] == {"Authorization": "Bearer ${DOKU_QWEN_TOKEN}"}
    assert server["includeTools"] == TOOLS and "trust" not in server
    assert manifest["contextFileName"] == "QWEN.md"
    assert "settings" not in manifest  # Qwen Code would ask for them and then not use them


def test_cursor_rule_and_no_server():
    head, _ = split(read("doku-cursor", "rules/notebook-policy.mdc"))
    assert head["alwaysApply"] == "true"
    assert not (PLUGINS / "doku-cursor" / "mcp.json").exists()
    example = json.loads(re.search(r"```json\n(.*?)```", read("doku-cursor", "README.md"), re.S)[1])
    assert example["mcpServers"]["eniglore-dokuwiki"]["url"].endswith(ENDPOINT)


def test_chat_declares_no_server():
    names = {p.name for p in (PLUGINS / "doku-chatgpt").rglob("*") if p.is_file()}
    assert names == {"LICENSE", "README.md", "SKILL.md", "plugin.json"}
    manifest = load("doku-chatgpt", "plugin.json")
    onboarding = manifest["extensions"]["com.openai"]["onboardingSkill"]
    assert (PLUGINS / "doku-chatgpt" / onboarding).is_file() and "apps" not in json.dumps(manifest)


def test_claude_web_leaves_the_server_to_the_user():
    """claude.ai ignores a server whose address comes from the plugin's settings."""
    names = {p.name for p in (PLUGINS / "doku-claude-web").rglob("*") if p.is_file()}
    assert names == {"LICENSE", "README.md", "SKILL.md", "plugin.json"}
    readme = read("doku-claude-web", "README.md")
    assert ENDPOINT in readme and all(tool in readme for tool in TOOLS)
