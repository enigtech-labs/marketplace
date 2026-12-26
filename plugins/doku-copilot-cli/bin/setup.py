#!/usr/bin/env python3
"""doku-copilot-cli: connect Copilot CLI to a DokuWiki that has the plugin EnigLore for DokuWiki.

    python3 setup.py --wiki https://wiki.example.org [--token-file FILE]
    python3 setup.py --remove

It writes the MCP server eniglore-dokuwiki with its token into mcp-config.json in Copilot
CLI's settings folder (COPILOT_HOME, normally ~/.copilot). Copilot CLI has no other place
for a token. Everything else in that file stays as it is. No network is used.
"""

import argparse
import getpass
import json
import os
import re
import stat
import sys
import tempfile

NAME = "eniglore-dokuwiki"
TOOLS = ["plugin_eniglore_search", "plugin_eniglore_get", "plugin_eniglore_contribute"]
ADDRESS = re.compile(r"(https://[A-Za-z0-9.-]+|http://(localhost|127\.0\.0\.1|\[::1\]))(:[0-9]{1,5})?(/[A-Za-z0-9._~%-]+)*")
HOME = os.path.abspath(os.environ.get("COPILOT_HOME") or os.path.expanduser("~/.copilot"))
CONFIG = os.path.join(HOME, "mcp-config.json")


def fail(message):
    print("setup: %s Nothing was changed." % message, file=sys.stderr)
    sys.exit(2)


def endpoint(wiki):
    # The address is not repeated: a wrong one could contain a password.
    if not ADDRESS.fullmatch(wiki) or wiki.endswith(".php"):
        fail("The wiki address must start with https:// and have no slash, page or .php file at the end, for "
             "example https://wiki.example.org. http:// is accepted only for this computer.")
    return wiki + "/lib/plugins/mcp/mcp.php"


def read_token(path):
    if path:
        try:
            with open(path, encoding="utf-8") as handle:
                info = os.fstat(handle.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                    fail("The token file must be a normal file of your own that nobody else can read (chmod 600).")
                token = handle.read(9999)
        except (OSError, UnicodeDecodeError):
            fail("The token file cannot be read.")
    elif sys.stdin.isatty():
        token = getpass.getpass("Wiki token (not shown): ")
    else:
        fail("There is no terminal to ask for the token. Use --token-file.")
    token = token.strip()
    if not re.fullmatch(r"[A-Za-z0-9._~+/=-]+", token):
        fail("The token is empty or has characters that a wiki token cannot have.")
    return token


def write(path, text):
    """Replace the file in one step, readable only by the user. A link stays a link."""
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    handle, new = tempfile.mkstemp(dir=os.path.dirname(path))  # mode 0600
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(new, path)
    except BaseException:
        os.unlink(new)
        raise


def load():
    try:
        with open(CONFIG, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError):
        fail(CONFIG + " cannot be read as JSON.")
    servers = data.setdefault("mcpServers", {}) if isinstance(data, dict) else None
    if not isinstance(servers, dict) or not isinstance(servers.get(NAME, {}), dict):
        fail(CONFIG + " does not have the expected form.")
    return data, servers


def save(data):
    write(CONFIG, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def add(url, token):
    data, servers = load()
    # tools and anything else that the user changed in the entry stay
    servers[NAME] = {"type": "http", "tools": TOOLS, **servers.get(NAME, {}),
                     "url": url, "headers": {"Authorization": "Bearer " + token}}
    save(data)
    print("%s is set to %s in %s. Restart Copilot CLI." % (NAME, url, CONFIG))


def remove():
    data, servers = load()
    if servers.pop(NAME, None) is None:
        print("%s is not in %s." % (NAME, CONFIG))
        return
    save(data)
    print("%s and its token are removed from %s." % (NAME, CONFIG))


def main():
    parser = argparse.ArgumentParser(description="Connect Copilot CLI to your DokuWiki notebook.", allow_abbrev=False)
    parser.add_argument("--wiki", metavar="ADDRESS", help="for example https://wiki.example.org; there is no default")
    parser.add_argument("--token-file", metavar="FILE", help="read the wiki token from FILE instead of asking for it")
    parser.add_argument("--remove", action="store_true", help="remove the connection and its token")
    # argparse would repeat an unknown argument, which could be the token
    args, unknown = parser.parse_known_args()
    if unknown:
        fail("Unknown argument; see --help. The token is never an argument.")
    if args.remove == (args.wiki is not None) or args.remove and args.token_file:
        fail("Use either --wiki ADDRESS, with or without --token-file, or --remove alone.")
    if args.remove:
        remove()
    else:
        add(endpoint(args.wiki), read_token(args.token_file))


if __name__ == "__main__":
    main()
