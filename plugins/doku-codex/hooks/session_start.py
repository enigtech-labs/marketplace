#!/usr/bin/env python3
"""doku-codex: session hook. It gives the model the notebook policy.

When the plugin eniglore-codex is active, it gives one sentence instead, so that a session has
one default notebook. It only reads files, uses no network and always succeeds.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def settings():
    try:
        import tomllib  # Python 3.11
        return tomllib.loads(read(os.path.join(HOME, "config.toml")))
    except (ImportError, ValueError):
        return {}


def table(name):
    value = settings().get(name)
    return value if isinstance(value, dict) else {}


def other_is_active():
    return any(re.match(r"eniglore-codex@", name) and isinstance(plugin, dict) and plugin.get("enabled") is True
               for name, plugin in table("plugins").items())


def connected():
    entry = table("mcp_servers").get("eniglore-dokuwiki")
    return isinstance(entry, dict) and "http_headers_helper" in entry


if other_is_active():
    text = ("The plugin doku-codex also connects a DokuWiki notebook (MCP server eniglore-dokuwiki). It is not the default "
            "notebook: use it only when the user asks for the wiki or for a skill of doku-codex.")
else:
    text = read(os.path.join(ROOT, "policy", "notebook-policy.md")).strip()
if not connected():
    text += ("\n\nTell the user at the start of your first reply: the plugin doku-codex has no connection to a wiki yet. "
             "Run in a terminal: python3 '%s' --wiki https://WIKI-ADDRESS and then restart Codex."
             % os.path.join(ROOT, "bin", "setup.py"))
json.dump({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}, sys.stdout)
