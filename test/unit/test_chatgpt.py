"""the ChatGPT plugin eniglore-chatgpt.

Offline: no network, no secret. Schemas are vendored copies of the Agent
Plugins 1.0.0 schemas, fetched 2026-12-19.
Needs the `jsonschema` package (Draft 2020-12).
"""

import json
import re
import shutil
import subprocess
import sys

import jsonschema
import pytest

from pluginkit import COPILOT, MARKETPLACE, PLUGIN, fill_policy

CHATGPT = MARKETPLACE / "plugins" / "eniglore-chatgpt-desktop"
SHARED = MARKETPLACE / "shared"
GENERATOR = MARKETPLACE / "script" / "generate.py"
SCHEMAS = MARKETPLACE / "test" / "unit" / "schemas" / "agent-plugins-1.0.0"
DEV_URL = "https://eniglore.example.com/mcp"
CHATGPT_SKILLS = {"search": "eniglore-search", "contribute": "eniglore-contribute"}
SKILL_NAMES = ["eniglore-contribute", "eniglore-notebook", "eniglore-search"]


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def schema(name):
    return load(SCHEMAS / f"{name}.schema.json")


def frontmatter(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, f"no frontmatter in {path}"
    fields = dict(line.split(": ", 1) for line in m.group(1).splitlines())
    return fields, text[m.end():]


# plugin.json ---------------------------------------------------------------

def test_manifest_schema_and_fields():
    manifest = load(CHATGPT / "plugin.json")
    jsonschema.Draft202012Validator(schema("plugin")).validate(manifest)
    assert manifest["name"] == "eniglore-chatgpt-desktop"
    assert manifest["version"] == "1.1.3"
    assert manifest["license"] == "MIT"
    onboarding = manifest["extensions"]["com.openai"]["onboardingSkill"]
    assert onboarding == "./skills/eniglore-notebook/SKILL.md"
    assert (CHATGPT / onboarding).is_file()


def test_no_hooks_and_shared_licence():
    assert not (CHATGPT / "hooks").exists()
    assert not (CHATGPT / ".claude-plugin").exists()
    assert (CHATGPT / "LICENSE").read_bytes() == (PLUGIN / "LICENSE").read_bytes()


# mcp.json ------------------------------------------------------------------

def test_mcp_schema_without_openai_extension():
    config = load(CHATGPT / "mcp.json")
    stripped = json.loads(json.dumps(config))
    for server in stripped["mcpServers"].values():
        server.pop("extensions", None)  # the 1.0.0 schema has no per-server extensions
    jsonschema.Draft202012Validator(schema("mcp")).validate(stripped)


def test_mcp_oauth_cimd_no_secret():
    config = load(CHATGPT / "mcp.json")
    assert list(config["mcpServers"]) == ["eniglore-server"]
    server = config["mcpServers"]["eniglore-server"]
    assert set(server) == {"type", "url", "extensions"}
    assert server["type"] == "streamable-http"
    assert server["url"] == "https://eniglore.example.com/mcp"  # filled in by build_chatgpt_zip.py
    assert list(server["extensions"]) == ["com.openai"]
    auth = server["extensions"]["com.openai"]["auth"]
    assert set(auth) == {"type", "authorizationUrl", "tokenUrl", "client"}
    assert auth["type"] == "oauth"
    assert auth["client"] == {"mode": "cimd"}
    origin = "https://eniglore.example.com/"
    assert auth["authorizationUrl"] == origin + "oauth/authorize"
    assert auth["tokenUrl"] == origin + "oauth/token"


# skills --------------------------------------------------------------------

def test_skill_set_and_frontmatter():
    names = sorted(p.name for p in (CHATGPT / "skills").iterdir())
    assert names == SKILL_NAMES
    for name in names:
        fields, body = frontmatter(CHATGPT / "skills" / name / "SKILL.md")
        assert set(fields) == {"name", "description"}, name
        assert fields["name"] == name
        assert "role `chatgpt`" in body, name
        assert "{{" not in body and "}}" not in body, name


# single source -------------------------------------------------------------

def run_generator(*args, root=None):
    cmd = [sys.executable, "-I", "-B", str(GENERATOR), *args]
    if root is not None:
        cmd += ["--root", str(root)]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=30)


def test_check_clean_on_tree():
    r = run_generator("--check")
    assert r.returncode == 0, r.stdout + r.stderr


def copy_marketplace(tmp_path):
    root = tmp_path / "plugins"
    shutil.copytree(MARKETPLACE, root, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    return root


def test_check_names_edited_copy(tmp_path):
    root = copy_marketplace(tmp_path)
    target = root / "plugins" / "eniglore-copilot" / "skills" / "eniglore-search" / "SKILL.md"
    target.write_text(target.read_text(encoding="utf-8") + "\nedited\n", encoding="utf-8")
    r = run_generator("--check", root=root)
    assert r.returncode == 1
    assert "plugins/eniglore-copilot/skills/eniglore-search/SKILL.md" in r.stdout + r.stderr


def test_generate_leaves_claude_and_copilot_unchanged(tmp_path):
    root = copy_marketplace(tmp_path)
    before = {p: p.read_bytes() for d in ("eniglore-claude", "eniglore-copilot")
              for p in (root / "plugins" / d).rglob("*") if p.is_file()}
    r = run_generator(root=root)
    assert r.returncode == 0, r.stdout + r.stderr
    after = {p: p.read_bytes() for p in before}
    assert before == after


# policy and write confirmation ---------------------------------------------

def test_notebook_skill_is_filled_policy():
    _, body = frontmatter(CHATGPT / "skills" / "eniglore-notebook" / "SKILL.md")
    policy = (SHARED / "texts" / "notebook-policy.md").read_text(encoding="utf-8")
    writes = (SHARED / "texts" / "chatgpt-writes.md").read_text(encoding="utf-8")
    shared, last = fill_policy(policy, "chatgpt", CHATGPT_SKILLS).split("- If EnigLore Server is unavailable")
    assert shared in body and last.strip()  # ChatGPT replaces only that last rule
    assert writes.strip() in body
    assert "`chatgpt/<topic-slug>`" in body


def test_contribute_has_write_paragraph():
    _, body = frontmatter(CHATGPT / "skills" / "eniglore-contribute" / "SKILL.md")
    writes = (SHARED / "texts" / "chatgpt-writes.md").read_text(encoding="utf-8")
    assert writes.strip() in body
    assert "<client>/<topic-slug>" in body
    assert re.search(r"confirm", body, re.I)


# catalog -------------------------------------------------------------------


def test_other_catalogs_do_not_list_chatgpt():
    for rel in (".claude-plugin/marketplace.json", ".github/plugin/marketplace.json", ".agents/plugins/marketplace.json"):
        names = [p["name"] for p in load(MARKETPLACE / rel)["plugins"]]
        assert not [n for n in names if "chatgpt" in n], rel


# docs ----------------------------------------------------------------------

def test_readme():
    text = (CHATGPT / "README.md").read_text(encoding="utf-8")
    for word in ("`mcp.json`", "authorizationUrl", "tokenUrl", "consent",
                 "Uninstall", "revoke", "OpenAI", "rag:*", "`full`",
                 "eniglore-notebook", "eniglore-search", "eniglore-contribute"):
        assert word in text, word
    root = (MARKETPLACE / "README.md").read_text(encoding="utf-8")
    assert "eniglore-chatgpt-desktop" in root and "eniglore-chatgpt-web" in root


# no secrets ----------------------------------------------------------------

def test_no_secret_material():
    for base in (CHATGPT,):
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            for word in ("X-Ragbit-Secret", "clientSecret", "Bearer "):
                assert word not in text, f"{word} in {path}"
            assert not re.search(r"client_secret(?!_(basic|post))", text), path
