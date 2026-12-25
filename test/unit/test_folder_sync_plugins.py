"""The build step that copies
the shared client into both plugins, the folder-sync skills, and the plugin
versions."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from pluginkit import COPILOT, MARKETPLACE, PLUGIN

SHARED = MARKETPLACE / "shared" / "folder-sync" / "eniglore-folder-sync.py"
BUILD = MARKETPLACE / "script" / "generate.py"
CLAUDE_SKILL = PLUGIN / "skills" / "folder-sync"
COPILOT_SKILL = COPILOT / "skills" / "eniglore-folder-sync"
COPIES = [CLAUDE_SKILL / "scripts" / "eniglore-folder-sync.py", COPILOT_SKILL / "scripts" / "eniglore-folder-sync.py"]
CLAUDE_VERSION, COPILOT_VERSION = "1.0.2", "1.0.2"


def build(*args, root=None):
    cmd = [sys.executable, str(BUILD), *args]
    if root is not None:
        cmd += ["--root", str(root)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60)


# build step ---------------------------------------------------------------

def test_copies_equal_shared_source_and_are_executable():
    for copy in COPIES:
        assert copy.read_bytes() == SHARED.read_bytes(), f"{copy} is stale: run script/generate.py"
        assert os.access(copy, os.X_OK), copy
    assert os.access(SHARED, os.X_OK)


def test_check_passes_on_the_tree():
    done = build("--check")
    assert done.returncode == 0, done.stdout + done.stderr


def test_check_finds_and_build_fixes_a_stale_copy(tmp_path):
    root = tmp_path / "marketplace"
    shutil.copytree(MARKETPLACE, root, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    stale = root / COPIES[1].relative_to(MARKETPLACE)
    stale.write_text("# old\n")
    done = build("--check", root=root)
    assert done.returncode == 1
    assert "eniglore-copilot" in done.stdout + done.stderr
    assert stale.read_text() == "# old\n"   # --check changes nothing
    done = build(root=root)
    assert done.returncode == 0, done.stderr
    assert stale.read_bytes() == SHARED.read_bytes()
    assert os.access(stale, os.X_OK)
    assert build("--check", root=root).returncode == 0
    # a missing copy is created
    missing = root / COPIES[0].relative_to(MARKETPLACE)
    shutil.rmtree(missing.parent.parent)
    assert build("--check", root=root).returncode == 1
    assert build(root=root).returncode == 0 and missing.read_bytes() == SHARED.read_bytes()


# skills ---------------------------------------------------------------------

def frontmatter(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, path
    fields = dict(line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)
    return {k.strip(): v.strip() for k, v in fields.items()}, text[m.end():]


AGENT_TEXT = {
    "claude": ("--agent claude-code", "claude plugin configure eniglore-claude@"),
    "copilot": ("--agent copilot-cli", "bin/setup.sh"),
}


def agent_neutral(text, agent):
    text = re.sub(r"^name: .*$", "name: X", text, count=1, flags=re.M)
    text = text.replace(AGENT_TEXT[agent][0], "--agent AGENT")
    return re.sub(r"^\*\*Setup for this agent\.\*\*.*?(?=^\*\*|\Z)", "SETUP\n\n", text, flags=re.M | re.S)


def test_skills_equal_except_name():
    claude = (CLAUDE_SKILL / "SKILL.md").read_text(encoding="utf-8")
    copilot = (COPILOT_SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert re.search(r"^name: folder-sync$", claude, re.M)
    assert re.search(r"^name: eniglore-folder-sync$", copilot, re.M)
    assert agent_neutral(claude, "claude") == agent_neutral(copilot, "copilot")
    assert sorted(p.name for p in (PLUGIN / "skills").iterdir()) == ["contribute", "folder-sync", "search"]
    assert sorted(p.name for p in (COPILOT / "skills").iterdir()) == [
        "eniglore-contribute", "eniglore-folder-sync", "eniglore-search"]


def test_skill_flow():
    fm, body = frontmatter(CLAUDE_SKILL / "SKILL.md")
    assert len(fm["description"]) > 80 and "rag:doc:" in fm["description"]
    for word in ("scripts/eniglore-folder-sync.py", "python3", "--dry-run", "--target", "--force", "--exclude",
                 "ask", "yes", "guard", "overwrite", "~/.config/ragbitd/client-secret", "chmod 600",
                 "~/.config/ragbitd/client-url", "RAGBIT_SECRET_FILE", "RAGBIT_URL", "folder-sync capability",
                 "exit"):
        assert word in body, word
    low = body.lower()
    assert "never" in low and "secret" in low
    # the dry run comes before the apply, and --force only on the user's request
    assert body.index("--dry-run") < body.index("without `--dry-run`")
    assert re.search(r"--force`? only (if|when) the user", body)


def test_skill_texts_are_neutral_and_safe():
    for skill in (CLAUDE_SKILL, COPILOT_SKILL):
        text = (skill / "SKILL.md").read_text(encoding="utf-8")
        assert "mcp__" not in text and "{{ROLE}}" not in text
        assert "/home/" not in text and not re.search(r"ragbitD/|eniglore-server/(deploy|doc|plugins|src|sync|test)/", text)
        assert not re.search(r"knowledge_[a-z]+", text)


@pytest.mark.parametrize("agent,skill", [("claude", CLAUDE_SKILL), ("copilot", COPILOT_SKILL)])
def test_skill_passes_its_agent(agent, skill):
  
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    flag, setup = AGENT_TEXT[agent]
    other = AGENT_TEXT["copilot" if agent == "claude" else "claude"]
    commands = re.findall(r"`(python3 [^`]*eniglore-folder-sync\.py[^`]*)`", text)
    assert commands and all(flag in c for c in commands), commands
    assert other[0] not in text and other[1] not in text
    assert setup in text and "**Setup for this agent.**" in text
    assert "same secret" in text


# versions -------------------------------------------------------------------

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def entry_of(path, plugin):
    entry, = [p for p in load(path)["plugins"] if p["name"] == plugin.name]
    return entry


def test_versions_and_catalogs():
    assert load(PLUGIN / ".claude-plugin" / "plugin.json")["version"] == CLAUDE_VERSION
    assert load(COPILOT / "plugin.json")["version"] == COPILOT_VERSION
    claude_entry = entry_of(MARKETPLACE / ".claude-plugin" / "marketplace.json", PLUGIN)
    copilot_entry = entry_of(MARKETPLACE / ".github" / "plugin" / "marketplace.json", COPILOT)
    assert claude_entry["version"] == CLAUDE_VERSION and copilot_entry["version"] == COPILOT_VERSION
    readme = (MARKETPLACE / "README.md").read_text(encoding="utf-8")
    assert "/eniglore-claude:folder-sync" in readme and "eniglore-folder-sync" in readme


def test_plugin_readmes_name_the_skill():
    claude = (PLUGIN / "README.md").read_text(encoding="utf-8")
    copilot = (COPILOT / "README.md").read_text(encoding="utf-8")
    assert "/eniglore-claude:folder-sync" in claude and "folder-sync capability" in claude
    assert "eniglore-folder-sync" in copilot and "folder-sync capability" in copilot
    for text in (claude, copilot):
        assert "~/.config/ragbitd/client-secret" in text and "client-url" in text


@pytest.mark.parametrize("descr_path", [MARKETPLACE / ".claude-plugin" / "marketplace.json",
                                        MARKETPLACE / ".github" / "plugin" / "marketplace.json"])
def test_catalog_descriptions_mention_folder_sync(descr_path):
    entry = entry_of(descr_path, PLUGIN if ".claude-plugin" in str(descr_path) else COPILOT)
    assert "folder" in entry["description"].lower()
