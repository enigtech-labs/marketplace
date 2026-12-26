#!/usr/bin/env python3
"""Check the marketplace. Needs only Python and git; runs no plugin code.

    python3 script/validate.py [--base REF]

Checks the catalog, each plugin's manifest and licence, that the generated files
are current, and that a plugin that differs from REF has a higher version:
clients update by version, so a change without one never reaches them.
REF is origin/main by default. If it does not exist, or REF has no such plugin, the
version check is skipped and the output says so.
"""

import argparse
import json
import pathlib
import re
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import generate  # noqa: E402

VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def number(version):
    match = VERSION.match(version) if isinstance(version, str) else None
    return tuple(map(int, match.groups())) if match else None


def check_plugins(root, errors):
    """Return id -> manifest path of the plugins that can be read."""
    catalog = generate.load(root / "catalog" / "plugins.json")
    if set(catalog) != {"name", "displayName", "description", "owner", "plugins", "renames"}:
        errors.append("catalog/plugins.json: unexpected or missing keys")
    found = {}
    claude = {entry.get("id") for entry in catalog["plugins"] if entry.get("platform") == "claude"}
    for old, new in catalog.get("renames", {}).items():
        if old in claude or (new not in claude and new not in catalog["renames"]):
            errors.append(f"catalog/plugins.json: bad rename {old} -> {new}")
    for entry in catalog["plugins"]:
        if set(entry) != {"id", "platform"} or entry["platform"] not in generate.MANIFEST:
            errors.append(f"catalog/plugins.json: bad entry {entry}")
            continue
        name, rel = entry["id"], f"plugins/{entry['id']}/{generate.MANIFEST[entry['platform']]}"
        if name in found:
            errors.append(f"catalog/plugins.json: {name} is listed twice")
        if not (root / rel).is_file():
            errors.append(f"{rel}: missing")
            continue
        manifest = generate.load(root / rel)
        found[name] = rel
        if manifest.get("name") != name:
            errors.append(f"{rel}: the name must be {name}")
        if number(manifest.get("version")) is None:
            errors.append(f"{rel}: the version must look like 1.2.3")
        if not manifest.get("description"):
            errors.append(f"{rel}: no description")
        for needed in ("README.md", "LICENSE"):
            if not (root / "plugins" / name / needed).is_file():
                errors.append(f"plugins/{name}/{needed}: missing")
    for path in sorted((root / "plugins").iterdir()):
        if path.name not in {entry.get("id") for entry in catalog["plugins"]}:
            errors.append(f"plugins/{path.name}: not in catalog/plugins.json")
    return found


def check_versions(root, base, found, errors):
    if git(root, "rev-parse", "--verify", "--quiet", base + "^{commit}").returncode:
        print(f"version check skipped: {base} does not exist")
        return
    fork = git(root, "merge-base", base, "HEAD").stdout.strip() or base
    for name, rel in found.items():
        old = git(root, "show", f"{fork}:{rel}")
        if old.returncode:
            print(f"version check skipped for {name}: not in {base}")
            continue
        folder = f"plugins/{name}"
        new_files = git(root, "ls-files", "--others", "--exclude-standard", "--", folder).stdout
        if not new_files and git(root, "diff", "--quiet", fork, "--", folder).returncode == 0:
            continue
        before, now = json.loads(old.stdout)["version"], generate.load(root / rel)["version"]
        if (number(now) or ()) <= (number(before) or ()):
            errors.append(f"{folder}: changed, but its version {now} is not higher than {before}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/main", help="compare versions with this commit")
    parser.add_argument("--root", type=pathlib.Path, default=generate.ROOT, help="the marketplace folder")
    args = parser.parse_args(argv)
    errors = []
    try:
        found = check_plugins(args.root, errors)
        if not errors:
            errors += [f"{rel}: out of date; run script/generate.py"
                       for rel, _, _ in generate.differing(args.root)]
            check_versions(args.root, args.base, found, errors)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        errors.append(f"cannot read the marketplace: {error!r}")
    for error in errors:
        print("ERROR: " + error, file=sys.stderr)
    if not errors:
        print("The marketplace is valid.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
