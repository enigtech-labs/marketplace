#!/usr/bin/env python3
"""Write every generated file of the marketplace.

    python3 script/generate.py            # write the files that differ
    python3 script/generate.py --check    # change nothing; exit 1 if one differs

From catalog/plugins.json: the list each client reads. A client is offered only
its own plugins:
    .claude-plugin/marketplace.json    Claude Code
    .github/plugin/marketplace.json    GitHub Copilot CLI
    .agents/plugins/marketplace.json   OpenAI Codex
    .cursor-plugin/marketplace.json    Cursor
ChatGPT, Antigravity and Qwen Code read no list; the README of each plugin says how to add it.
From shared/: the policy, skills and folder-sync client inside the eniglore-*
plugins, and the skill of the People Registry plugin. A plugin is installed alone, so each one needs its own copy.
"""

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = {"claude": ".claude-plugin/plugin.json", "copilot": "plugin.json",
            "codex": "plugin.json", "chatgpt": "plugin.json", "antigravity": "plugin.json",
            "qwen": "qwen-extension.json", "cursor": ".cursor-plugin/plugin.json"}
LISTS = {"claude": ".claude-plugin/marketplace.json", "copilot": ".github/plugin/marketplace.json",
         "codex": ".agents/plugins/marketplace.json", "cursor": ".cursor-plugin/marketplace.json"}
SYNC = "shared/folder-sync/eniglore-folder-sync.py"
SYNC_COPIES = ("plugins/eniglore-claude/skills/folder-sync/scripts/eniglore-folder-sync.py",
               "plugins/eniglore-copilot/skills/eniglore-folder-sync/scripts/eniglore-folder-sync.py")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def lists_of(root):
    """Relative path -> text of each client's list. Version and description come from the plugin."""
    catalog = load(root / "catalog" / "plugins.json")
    out = {}
    for platform, rel in LISTS.items():
        ids = sorted(entry["id"] for entry in catalog["plugins"] if entry["platform"] == platform)
        if platform == "codex":
            data = {"name": catalog["name"], "interface": {"displayName": catalog["displayName"]},
                    "plugins": [{"name": i, "source": {"source": "local", "path": f"./plugins/{i}"},
                                 "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                                 "category": "Productivity"} for i in ids]}
        else:
            plugins = []
            for i in ids:
                manifest = load(root / "plugins" / i / MANIFEST[platform])
                plugins.append({"name": i, "source": f"./plugins/{i}",
                                "description": manifest["description"], "version": manifest["version"]})
            data = {"name": catalog["name"], "owner": {"name": catalog["owner"]},
                    "metadata": {"description": catalog["description"]}, "plugins": plugins}
            if platform == "claude":  # Claude Code moves users of an old name; Copilot CLI cannot
                data["renames"] = catalog["renames"]
        out[rel] = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    return out


def read(texts, name):
    return (texts / name).read_text(encoding="utf-8")


def fill_policy(policy, role, search, contribute):
    return (policy.replace("{{ROLE}}", role)
            .replace("{{SEARCH_SKILL}}", search)
            .replace("{{CONTRIBUTE_SKILL}}", contribute))


def skill(texts, which, name, rule):
    return (read(texts, f"skills/{which}.md")
            .replace("{{SKILL_NAME}}", name)
            .replace("{{ROLE_RULE}}", rule))


def swap_ending(text, start, ending):
    """ChatGPT only: replace the shared rule about a missing server, from `start` to the end."""
    if text.count(start) != 1:
        sys.exit(f"generate: expected exactly one {start!r} in the shared text")
    return text[:text.index(start)].rstrip() + "\n\n" + ending


def texts_of(root):
    """Relative path -> expected text, for every generated copy."""
    texts = root / "shared" / "texts"
    policy = read(texts, "notebook-policy.md")
    rule = read(texts, "role-rule.md").rstrip("\n")
    chatgpt_rule = read(texts, "role-rule-chatgpt.md").rstrip("\n")
    writes = read(texts, "chatgpt-writes.md").rstrip("\n")
    # ChatGPT has no hook that checks the connection, so its skills must tell the user
    unavailable = read(texts, "chatgpt-unavailable.md").rstrip("\n")
    out = {}
    for plugin in ("eniglore-claude", "eniglore-copilot", "eniglore-codex"):
        out[f"plugins/{plugin}/policy/notebook-policy.md"] = policy
    for which in ("search", "contribute"):
        out[f"plugins/eniglore-claude/skills/{which}/SKILL.md"] = skill(texts, which, which, rule)
        # Codex (role from its hook): same bodies as Claude's
        out[f"plugins/eniglore-codex/skills/{which}/SKILL.md"] = skill(texts, which, which, rule)
        out[f"plugins/eniglore-copilot/skills/eniglore-{which}/SKILL.md"] = skill(
            texts, which, f"eniglore-{which}", rule)
    for package in ("eniglore-chatgpt-desktop", "eniglore-chatgpt-web"):  # the same skills
        chatgpt = f"plugins/{package}/skills"
        out[f"{chatgpt}/eniglore-search/SKILL.md"] = swap_ending(
            skill(texts, "search", "eniglore-search", chatgpt_rule),
            "If the `eniglore-server` tools", unavailable + "\n")
        out[f"{chatgpt}/eniglore-contribute/SKILL.md"] = swap_ending(
            skill(texts, "contribute", "eniglore-contribute", chatgpt_rule + "\n\n" + writes),
            "If the\n`eniglore-server` tools", unavailable + "\n")
        out[f"{chatgpt}/eniglore-notebook/SKILL.md"] = (
            read(texts, "notebook-skill-head.md")
            + swap_ending(fill_policy(policy, "chatgpt", "eniglore-search", "eniglore-contribute"),
                          "- If EnigLore Server is unavailable", unavailable)
            + "\n\n" + writes + "\n")
    # The rules are the same for every client; only the part about the connection differs
    out["plugins/people-registry-claude-code/skills/families/SKILL.md"] = read(texts, "skills/families.md").replace(
        "{{CONNECT}}", read(texts, "people-registry-connect-claude-code.md").rstrip("\n"))
    return out


def outputs(root):
    """Relative path -> (bytes, executable) for every generated file."""
    out = {rel: (text.encode(), False) for rel, text in {**lists_of(root), **texts_of(root)}.items()}
    client = (root / SYNC).read_bytes()
    out.update({rel: (client, True) for rel in SYNC_COPIES})
    return out


def differing(root):
    for rel, (data, executable) in sorted(outputs(root).items()):
        path = root / rel
        if not path.is_file() or path.read_bytes() != data or (executable and not path.stat().st_mode & 0o100):
            yield rel, data, executable


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 if a file differs")
    parser.add_argument("--root", type=pathlib.Path, default=ROOT, help="the marketplace folder")
    args = parser.parse_args(argv)
    found = False
    for rel, data, executable in list(differing(args.root)):
        found = True
        print(("differs: " if args.check else "wrote: ") + rel)
        if not args.check:
            path = args.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o755 if executable else 0o644)
    return 1 if args.check and found else 0


if __name__ == "__main__":
    sys.exit(main())
