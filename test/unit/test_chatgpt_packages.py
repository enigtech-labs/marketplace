"""two ChatGPT packages, desktop and web.

Offline: no network, no secret.
"""

import json
import re
import subprocess
import sys

import jsonschema
import pytest

from pluginkit import MARKETPLACE

PLUGINS = MARKETPLACE / "plugins"
DESKTOP = PLUGINS / "eniglore-chatgpt-desktop"
WEB = PLUGINS / "eniglore-chatgpt-web"
SCHEMA = (MARKETPLACE / "test" / "unit" / "schemas" / "agent-plugins-1.0.0"
          / "plugin.schema.json")
SKILLS = [f"skills/{n}/SKILL.md" for n in ("eniglore-contribute", "eniglore-notebook", "eniglore-search")]


def files(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


@pytest.mark.parametrize("folder", [DESKTOP, WEB], ids=lambda p: p.name)
def test_manifests(folder):
    manifest = json.loads((folder / "plugin.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8"))).validate(manifest)
    assert manifest["name"] == folder.name
    assert manifest["version"] == "1.1.3"
    openai = manifest["extensions"]["com.openai"]
    assert (folder / openai["onboardingSkill"]).is_file()
    surface = {"eniglore-chatgpt-desktop": "desktop app", "eniglore-chatgpt-web": "chatgpt.com"}[folder.name]
    assert surface in manifest["description"]


def test_display_names_differ_and_old_folder_is_gone():
    names = [json.loads((d / "plugin.json").read_text())["extensions"]["com.openai"]["interface"]["displayName"]
             for d in (DESKTOP, WEB)]
    assert names == ["EnigLore Notebook (Desktop)", "EnigLore Notebook (Web)"]
    assert not (PLUGINS / "eniglore-chatgpt").exists()


def test_web_package_declares_no_server_or_app():
    assert files(WEB) == sorted(["LICENSE", "README.md", "plugin.json", *SKILLS])
    openai = json.loads((WEB / "plugin.json").read_text())["extensions"]["com.openai"]
    assert set(openai) == {"onboardingSkill", "interface"}  # no apps, no requires_local_executor
    for path in WEB.rglob("*"):
        if path.is_file():
            assert not re.search(r"asdk_app_[0-9a-z]|connector_[0-9a-f]{8}", path.read_text(encoding="utf-8")), path


def test_skills_identical_and_generated():
    for name in SKILLS:
        assert (WEB / name).read_bytes() == (DESKTOP / name).read_bytes(), name
    r = subprocess.run([sys.executable, "-I", "-B", "-c",
                        "import runpy,pathlib,sys; m=runpy.run_path(sys.argv[1]);"
                        "print('\\n'.join(m['outputs'](pathlib.Path(sys.argv[2]))))",
                        str(MARKETPLACE / "script" / "generate.py"), str(MARKETPLACE)],
                       capture_output=True, text=True, check=True)
    for folder in (DESKTOP, WEB):
        for name in SKILLS:
            assert f"plugins/{folder.name}/{name}" in r.stdout.split()


def test_desktop_readme_states_its_limits():
    text = " ".join((DESKTOP / "README.md").read_text(encoding="utf-8").split())
    for phrase in ("ChatGPT desktop app", "Open in desktop app", "eniglore-chatgpt-web",
                   "This application is not allowed to connect", "Not verified"):
        assert phrase in text, phrase
    assert "tested on chatgpt.com" not in text


def test_web_readme_gives_the_steps():
    text = " ".join((WEB / "README.md").read_text(encoding="utf-8").split())
    order = [text.index(s) for s in ("Add custom MCP server", "Name: `eniglore-server`", "plugins/eniglore-chatgpt-web/skills")]
    assert order == sorted(order)
    for phrase in ("Change only the skills", "Verified 2026-12-23", "Not verified", "Uninstall", "revoke",
                   "Troubleshooting", "OpenAI", "rag:*", "`full`", "eniglore-chatgpt-desktop",
                   "formerly RagbitD"):
        assert phrase in text, phrase


@pytest.mark.parametrize("folder", [DESKTOP, WEB], ids=lambda p: p.name)
@pytest.mark.parametrize("name", SKILLS)
def test_missing_server_is_told_to_the_user(folder, name):
    """tell the user when the server is not set up or was removed; never fail silently."""
    text = " ".join((folder / name).read_text(encoding="utf-8").split())
    for phrase in ("tell the user", "never skip it silently", "not set up or was removed", "Add custom MCP server",
                   "`eniglore-server`", "sign in", "call fails", "Never answer as if you had searched"):
        assert phrase in text, phrase
    for silent in ("skip it and continue", "say so briefly and continue"):
        assert silent not in text, silent


def test_other_plugins_keep_their_text():
    for path in ("eniglore-claude/policy/notebook-policy.md", "eniglore-copilot/skills/eniglore-search/SKILL.md"):
        assert "never skip it silently" not in (PLUGINS / path).read_text(encoding="utf-8")
