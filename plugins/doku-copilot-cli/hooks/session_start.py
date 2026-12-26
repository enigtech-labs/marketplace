#!/usr/bin/env python3
"""doku-copilot-cli: session hook. It gives the model the notebook policy.

When the plugin eniglore-copilot is active, it gives one sentence instead, so that a session has
one default notebook. It only reads files, uses no network and always succeeds.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.environ.get("COPILOT_HOME") or os.path.expanduser("~/.copilot")


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def other_is_active():
    # settings.json may have comments, so it is not read as JSON
    return re.search(r'"eniglore-copilot@[\w.-]+"\s*:\s*true', read(os.path.join(HOME, "settings.json")))


def connected():
    try:
        return "url" in json.loads(read(os.path.join(HOME, "mcp-config.json")))["mcpServers"]["eniglore-dokuwiki"]
    except (ValueError, KeyError, TypeError):
        return False


if other_is_active():
    text = ("The plugin doku-copilot-cli also connects a DokuWiki notebook (MCP server eniglore-dokuwiki). It is not the default "
            "notebook: use it only when the user asks for the wiki or for a skill of doku-copilot-cli.")
else:
    text = read(os.path.join(ROOT, "policy", "notebook-policy.md")).strip()
if not connected():
    text += ("\n\nTell the user at the start of your first reply: the plugin doku-copilot-cli has no connection to a wiki yet. "
             "Run in a terminal: python3 '%s' --wiki https://WIKI-ADDRESS and then restart Copilot CLI."
             % os.path.join(ROOT, "bin", "setup.py"))
json.dump({"additionalContext": text}, sys.stdout)
