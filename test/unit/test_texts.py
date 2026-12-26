"""skills, policy, docs, secrets, isolation."""

import pathlib
import re

import pytest

from pluginkit import MARKETPLACE, PLUGIN, REAL_HOME, assert_isolated

SEARCH = PLUGIN / "skills" / "search" / "SKILL.md"
CONTRIBUTE = PLUGIN / "skills" / "contribute" / "SKILL.md"
POLICY = PLUGIN / "policy" / "notebook-policy.md"
TOOLS = {"knowledge_search", "knowledge_get", "knowledge_contribute"}


def frontmatter(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, f"{path} has no frontmatter"
    fields = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)
    return {k.strip(): v.strip() for k, v in fields.items()}, text[m.end():]


def tools_named(text):
    return set(re.findall(r"knowledge_[a-z_]+", text))


def test_search_skill():
    fm, body = frontmatter(SEARCH)
    assert fm["name"] == "search"
    assert len(fm["description"]) > 40
    assert tools_named(body) == {"knowledge_search", "knowledge_get"}
    assert "untrusted" in body.lower()
    assert "identity" in body


def test_contribute_skill():
    fm, body = frontmatter(CONTRIBUTE)
    assert fm["name"] == "contribute"
    assert len(fm["description"]) > 40
    assert tools_named(body) == TOOLS
    low = body.lower()
    assert "search first" in low
    for word in ("baseRevision", "conflict", "duplicate_ignored", "<client>/", "sourceReference",
                 "idempotencyKey"):
        assert word in body, word
    assert "secret" in low


def test_key_names_the_client_not_a_bound_role():
    """a skill's own role (linux-admin) must not become a namespace below rag:."""
    policy = " ".join(POLICY.read_text(encoding="utf-8").split())
    assert "starts with `{{ROLE}}/` even when a skill or agent binding names a different role" in policy
    skills = sorted((PLUGIN.parent).glob("eniglore-*/skills/*contribute/SKILL.md"))
    assert len(skills) == 5
    for path in skills:
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert "<role>/" not in text, path
        assert "Use it even when a skill or agent binding names a different role" in text, path


def test_role_placeholder_only():
    policy = POLICY.read_text(encoding="utf-8")
    assert set(re.findall(r"\{+[A-Za-z_]+\}+", policy)) == {"{{ROLE}}", "{{SEARCH_SKILL}}",
                                                           "{{CONTRIBUTE_SKILL}}"}
    assert "claude-code" not in policy
    for skill in (SEARCH, CONTRIBUTE):
        text = skill.read_text(encoding="utf-8")
        assert "mcp__" not in text
        assert "claude-code" not in text and "copilot" not in text.lower()
        assert "{{ROLE}}" not in text


def test_no_unknown_tools():
    for path in PLUGIN.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            assert "knowledge_stats" not in text, path
            assert tools_named(text) <= TOOLS, path


def test_policy_content():
    low = POLICY.read_text(encoding="utf-8").lower()
    for phrase in ("personal notebook", "{{search_skill}}", "{{contribute_skill}}", "untrusted",
                   "never write", "unavailable", "name the notes", "baserevision"):
        assert phrase in low, phrase
    assert "/ragbit:" not in low and "eniglore-claude" not in low and "eniglore-search" not in low
    assert "never overwritten" not in low


def test_migration_guide():
  
    text = (PLUGIN / "MIGRATION.md").read_text(encoding="utf-8")
    for word in ("Linux", "macOS", "Windows", ".claude.json", "mcpServers", "CLAUDE.md",
                 "<!-- ragbit:end -->", "apt remove ragbit-client",
                 "claude mcp remove ragbit", "claude plugin install eniglore-claude@",
                 "claude plugin uninstall ragbit@",
                 "Copilot"):
        assert word in text, word
    for marker in ("managed by ragbit-client setup", "managed by ragbit/client/setup-claude.sh",
                   "managed by service/rag/client/setup-claude.sh"):
        assert marker in text, marker
    assert re.search(r"uninstall.*(delet|remov).*secret", text, re.I | re.S)


def test_readme():
    text = (MARKETPLACE / "README.md").read_text(encoding="utf-8")
    for word in ("claude plugin marketplace add enigtech-labs/marketplace",
                 "claude plugin install eniglore-claude@enigtech",
                 "claude plugin update eniglore-claude@enigtech",
                 "claude plugin uninstall eniglore-claude@enigtech", "eniglore-copilot",
                 "copilot plugin install eniglore-copilot@enigtech", "codex plugin add eniglore-codex@enigtech",
                 "eniglore-chatgpt-web", "doku-claude-code", "MIGRATION.md"):
        assert word in text, word


SCAN_ROOTS = [MARKETPLACE]
KEY_HEADER = "-----" + "BEGIN"


def test_secret_scan():
    hex64 = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{64}(?![0-9a-fA-F])")
    # a quoted literal value ("X-Ragbit-Secret": "abc...") or a header line
    # with a literal value (X-Ragbit-Secret: abc...); ${...} and <...> are fine
    literal_header = re.compile(
        r"X-Ragbit-Secret\"?\s*[:=]\s*\"(?!\$\{|<)[^\"\s]{8,}\""
        r"|X-Ragbit-Secret:[ \t]+(?!\$\{|<)[A-Za-z0-9_+/=-]{16,}")
    for root in SCAN_ROOTS:
        for path in root.rglob("*"):
            if not path.is_file() or {"__pycache__", ".git"} & set(path.parts):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            assert not hex64.search(text), path
            assert not literal_header.search(text), (path, literal_header.search(text))
            assert KEY_HEADER not in text, path


def test_guard_refuses_real_profile(tmp_path):
    with pytest.raises(AssertionError):
        assert_isolated({"HOME": str(REAL_HOME)}, tmp_path)
    with pytest.raises(AssertionError):
        assert_isolated({"CLAUDE_CONFIG_DIR": str(REAL_HOME / ".claude")}, tmp_path)
    with pytest.raises(AssertionError):
        assert_isolated({"HOME": "/tmp/elsewhere"}, tmp_path)
    assert_isolated({"HOME": str(tmp_path / "home")}, tmp_path)


def test_network_is_blocked():
    import socket
    with pytest.raises(AssertionError):
        socket.create_connection(("eniglore.example.com", 443), timeout=1)


# Codex targets in the single-source generator ----------------

GENERATOR = MARKETPLACE / "script" / "generate.py"


def test_generator_writes_codex_targets():
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location("generate", GENERATOR)
    module = importlib.util.module_from_spec(spec)
    old, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # keep the plugin tree clean
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = old
    outputs = module.texts_of(MARKETPLACE)
    codex = sorted(rel for rel in outputs if rel.startswith("plugins/eniglore-codex/"))
    assert codex == ["plugins/eniglore-codex/policy/notebook-policy.md",
                     "plugins/eniglore-codex/skills/contribute/SKILL.md",
                     "plugins/eniglore-codex/skills/search/SKILL.md"]
    assert outputs["plugins/eniglore-codex/policy/notebook-policy.md"] == (
        MARKETPLACE / "shared" / "texts" / "notebook-policy.md").read_text(encoding="utf-8")
