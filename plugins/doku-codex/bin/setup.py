#!/usr/bin/env python3
"""doku-codex: connect Codex to a DokuWiki that has the plugin EnigLore for DokuWiki.

    python3 setup.py --wiki https://wiki.example.org [--token-file FILE]
    python3 setup.py --remove

It writes the MCP server eniglore-dokuwiki into config.toml in Codex's settings folder
(CODEX_HOME, normally ~/.codex) and the token into the file eniglore-dokuwiki/token there.
Codex gets the token from the script headers.sh next to it. Everything else in config.toml
stays as it is. No network is used.
"""

import argparse
import getpass
import json
import os
import re
import shlex
import stat
import sys
import tempfile
import tomllib

NAME = "eniglore-dokuwiki"
TOOLS = ["plugin_eniglore_search", "plugin_eniglore_get", "plugin_eniglore_contribute"]
ADDRESS = re.compile(r"(https://[A-Za-z0-9.-]+|http://(localhost|127\.0\.0\.1|\[::1\]))(:[0-9]{1,5})?(/[A-Za-z0-9._~%-]+)*")
HOME = os.path.abspath(os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex"))
CONFIG = os.path.join(HOME, "config.toml")
FOLDER = os.path.join(HOME, NAME)
TOKEN = os.path.join(FOLDER, "token")
HEADERS = os.path.join(FOLDER, "headers.sh")
HELPER = "sh " + shlex.quote(HEADERS)
TABLE = re.compile(r"\s*\[")
OURS = re.compile(r"\s*\[\s*mcp_servers\s*\.\s*[\"']?%s[\"']?\s*([.\]])" % NAME)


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


def parse(text):
    try:
        data = tomllib.loads(text)
        servers = data.get("mcp_servers", {})
        return data, servers.get(NAME), {**data, "mcp_servers": {k: v for k, v in servers.items() if k != NAME}}
    except (tomllib.TOMLDecodeError, AttributeError):
        fail(CONFIG + " cannot be read as Codex settings.")


def load():
    try:
        with open(CONFIG, encoding="utf-8", newline="") as handle:
            text = handle.read()
    except FileNotFoundError:
        text = ""
    except (OSError, UnicodeDecodeError):
        fail(CONFIG + " cannot be read.")
    _, entry, others = parse(text)
    if entry is not None and (not isinstance(entry, dict) or entry.get("http_headers_helper") != HELPER):
        fail("%s already has an entry %s that this setup did not write. Remove it by hand first." % (CONFIG, NAME))
    return text, entry, others


def check(text, entry, others):
    """Refuse a new text for config.toml that is not exactly the expected entry and all other settings."""
    _, new_entry, new_others = parse(text)
    if (new_entry, new_others) != (entry, others):
        fail("The entry %s in %s has a form that this setup cannot change. Change it by hand." % (NAME, CONFIG))


def add(url, token):
    text, entry, others = load()
    line = "url = %s\n" % json.dumps(url)
    if entry is None:
        text += "" if text.endswith("\n") or not text else "\n"
        text += "\n" if text else ""
        text += "[mcp_servers.%s]\n%shttp_headers_helper = %s\nenabled_tools = %s\n" % (
            NAME, line, json.dumps(HELPER, ensure_ascii=False), json.dumps(TOOLS))
        entry = {"http_headers_helper": HELPER, "enabled_tools": TOOLS}
    else:
        lines, inside = text.splitlines(keepends=True), False
        for number, old in enumerate(lines):
            if TABLE.match(old):
                inside = bool(OURS.match(old)) and OURS.match(old)[1] == "]"
            elif inside and re.match(r"\s*url\s*=", old):
                lines[number] = line
        text = "".join(lines)
    check(text, {**entry, "url": url}, others)
    write(TOKEN, token + "\n")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "headers.sh"), encoding="utf-8") as handle:
        write(HEADERS, handle.read())
    write(CONFIG, text)
    print("%s is set to %s in %s. The token is in %s." % (NAME, url, CONFIG, TOKEN))
    print("Now start codex, open /hooks and trust the hook of doku-codex. Do this again after each update.")


def remove():
    text, entry, others = load()
    if entry is not None:
        keep, held, inside = [], [], False
        for line in text.splitlines(keepends=True):
            if TABLE.match(line):
                keep += held if inside else []
                held, inside = [], bool(OURS.match(line))
            if not inside:
                keep.append(line)
            elif not line.strip() or line.lstrip().startswith("#"):
                held.append(line)  # comments before the next table belong to that table
            else:
                held = []
        text = "".join(keep + held)
        check(text, None, others)
        write(CONFIG, text)
    for path in (TOKEN, HEADERS):
        if os.path.exists(path):
            os.unlink(path)
    if os.path.isdir(FOLDER) and not os.listdir(FOLDER):
        os.rmdir(FOLDER)
    print("%s and its token are removed." % NAME if entry else "%s is not in %s." % (NAME, CONFIG))


def main():
    parser = argparse.ArgumentParser(description="Connect Codex to your DokuWiki notebook.", allow_abbrev=False)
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
