"""The generator and the validator of the marketplace."""

import json
import shutil
import subprocess
import sys

import pytest

from pluginkit import MARKETPLACE

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
COPILOT_MANIFEST = "plugins/eniglore-copilot/plugin.json"


def run(root, script, *args):
    done = subprocess.run([sys.executable, "-B", str(root / "script" / script), *args],
                          capture_output=True, text=True, timeout=60)
    return done.returncode, done.stdout + done.stderr


@pytest.fixture
def tree(tmp_path):
    """A copy of the marketplace with its state committed on the branch `base`."""
    root = tmp_path / "marketplace"
    shutil.copytree(MARKETPLACE, root, ignore=shutil.ignore_patterns(".git", "__pycache__", "test"))
    subprocess.run([*GIT, "init", "-q", "-b", "base", str(root)], check=True)
    subprocess.run([*GIT, "-C", str(root), "add", "-A"], check=True)
    subprocess.run([*GIT, "-C", str(root), "commit", "-q", "-m", "base"], check=True)
    return root


def edit(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def test_the_marketplace_is_valid(tree):
    assert run(tree, "validate.py", "--base", "base") == (0, "The marketplace is valid.\n")


def test_each_client_gets_only_its_plugins():
    wanted = {".claude-plugin": ["doku-claude-code", "doku-claude-web", "eniglore-claude",
                                 "people-registry-claude-code"], ".github/plugin": ["doku-copilot-cli", "eniglore-copilot"],
              ".agents/plugins": ["doku-codex", "eniglore-codex"], ".cursor-plugin": ["doku-cursor"]}
    for folder, names in wanted.items():
        data = json.loads((MARKETPLACE / folder / "marketplace.json").read_text(encoding="utf-8"))
        assert data["name"] == "enigtech"
        assert [p["name"] for p in data["plugins"]] == names


def test_an_edited_list_is_found_and_written_again(tree):
    path = tree / ".agents" / "plugins" / "marketplace.json"
    before = path.read_bytes()
    path.write_text("{}\n")
    code, text = run(tree, "validate.py", "--base", "base")
    assert code == 1 and "out of date" in text
    assert run(tree, "generate.py", "--check")[0] == 1 and path.read_text() == "{}\n"
    assert run(tree, "generate.py")[0] == 0 and path.read_bytes() == before
    assert run(tree, "generate.py", "--check") == (0, "")


@pytest.mark.parametrize("version,ok", [("1.1.0", False), ("1.0.9", False), ("1.1.10", True), ("2.0.0", True)])
def test_a_changed_plugin_needs_a_higher_version(tree, version, ok):
    with open(tree / "plugins" / "eniglore-copilot" / "README.md", "a", encoding="utf-8") as handle:
        handle.write("more\n")
    edit(tree / COPILOT_MANIFEST, lambda data: data.update(version=version))
    run(tree, "generate.py")
    code, text = run(tree, "validate.py", "--base", "base")
    assert (code == 0) == ok, text
    assert ok or "not higher than 1.1.0" in text


def test_a_new_file_counts_as_a_change(tree):
    (tree / "plugins" / "doku-codex" / "new.txt").write_text("new\n")
    code, text = run(tree, "validate.py", "--base", "base")
    assert code == 1 and "plugins/doku-codex: changed" in text and "eniglore" not in text


def test_a_skipped_version_check_is_said(tree):
    code, text = run(tree, "validate.py", "--base", "missing")
    assert code == 0 and "version check skipped: missing does not exist" in text


@pytest.mark.parametrize("change,message", [
    (lambda r: shutil.copytree(r / "plugins/doku-codex", r / "plugins/other"), "plugins/other: not in catalog"),
    (lambda r: (r / "plugins/doku-codex/LICENSE").unlink(), "plugins/doku-codex/LICENSE: missing"),
    (lambda r: (r / COPILOT_MANIFEST).unlink(), "plugin.json: missing"),
    (lambda r: edit(r / COPILOT_MANIFEST, lambda d: d.update(name="x")), "the name must be eniglore-copilot"),
    (lambda r: edit(r / COPILOT_MANIFEST, lambda d: d.update(version="1.0")), "must look like 1.2.3"),
    (lambda r: edit(r / "catalog/plugins.json", lambda d: d["plugins"][0].update(platform="x")), "bad entry"),
    (lambda r: (r / "catalog/plugins.json").write_text("{"), "cannot read the marketplace"),
])
def test_mistakes_are_named(tree, change, message):
    change(tree)
    code, text = run(tree, "validate.py", "--base", "base")
    assert code == 1 and message in text, text


def test_old_name_of_the_claude_code_plugin():
    """An installed doku-claude finds its new name; entries of this list are never removed."""
    data = json.loads((MARKETPLACE / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    assert data["renames"]["doku-claude"] == "doku-claude-code"
