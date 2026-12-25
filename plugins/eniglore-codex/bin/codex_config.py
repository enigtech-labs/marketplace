"""eniglore-codex: edit the eniglore-server entry in Codex CLI's config.toml (called by setup.sh).

    python3 codex_config.py set HOME URL FORCE HELPER SECRET_SOURCE   (SECRET_SOURCE: a file, or - for stdin)
    python3 codex_config.py remove HOME

The entry is the [mcp_servers.eniglore-server] table, marked as setup's by the
comment line right above its header (Codex keeps a comment with the table it
precedes when it rewrites config.toml). Setup changes only that table's
`url` and `http_headers_helper` lines; keys and tables that Codex or the
user add elsewhere are kept. The result must parse and hold the expected
entry, or nothing is written (design section 22.2). The secret goes to HOME/eniglore-server/secret (0600) and is
never printed. Exit 0 done, 2 refused (nothing changed).
"""

import json
import os
import re
import stat
import sys
import tempfile
import tomllib
from urllib.parse import urlparse

MARKER = "# eniglore-codex: managed by bin/setup.sh (url and http_headers_helper; change them with setup.sh)"
MARKER_PREFIX = "# eniglore-codex:"
HEADER = re.compile(r"^[ \t]*\[\[?([^\]\n]*)\]\]?[ \t]*(?:#.*)?$")


def fail(message):
    print(f"setup: {message}", file=sys.stderr)
    sys.exit(2)


def warn(message):
    print(f"eniglore-codex: warning: {message}", file=sys.stderr)


def key_path(header):
    """['mcp_servers', 'eniglore-server', ...] for a table header's key, quotes removed."""
    parts = re.findall(r'"((?:[^"\\]|\\.)*)"|\'([^\']*)\'|([A-Za-z0-9_-]+)', header)
    return [a or b or c for a, b, c in parts]


def parse(text, path):
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        fail(f"{path} does not parse ({error}); nothing was changed")


def ragbitd_spans(lines):
    """(index of the [mcp_servers.eniglore-server] header or None, [(start, end)] of it and its sub-tables).

    A span runs from its header to the next table header, without the blank and
    comment lines just before that next header (they belong to it)."""
    main, spans, current = None, [], None
    for index, line in enumerate(lines + ["[end]\n"]):
        m = HEADER.match(line)
        if not m:
            continue
        if current is not None:
            stop = index
            while stop > current + 1 and (not lines[stop - 1].strip()
                                          or lines[stop - 1].lstrip().startswith("#")):
                stop -= 1
            spans.append((current, stop))
            current = None
        if index < len(lines) and key_path(m.group(1))[:2] == ["mcp_servers", "eniglore-server"]:
            current = index
            if key_path(m.group(1)) == ["mcp_servers", "eniglore-server"] and not line.lstrip().startswith("[["):
                main = index
    return main, spans


def drop(lines, spans):
    """Remove the spans, setup's marker lines and the blank line before a marker."""
    gone = {i for start, stop in spans for i in range(start, stop)}
    out = []
    for index, line in enumerate(lines):
        if index in gone:
            continue
        if line.startswith(MARKER_PREFIX):
            if out and not out[-1].strip():
                out.pop()
            continue
        out.append(line)
    return out


def write_atomic(path, data, mode):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".eniglore-codex-")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def read_secret(source):
    if source == "-":
        text = sys.stdin.read()
    else:
        try:
            info = os.stat(source)
        except OSError as error:
            fail(f"cannot read the secret file ({error.strerror})")
        if not stat.S_ISREG(info.st_mode):
            fail("the secret file is not a regular file")
        if info.st_uid != os.getuid():
            fail("the secret file must be owned by you")
        if info.st_mode & 0o077:
            fail("the secret file must have no group or other access (chmod 600)")
        with open(source, encoding="utf-8") as f:
            text = f.read()
    secret = text.strip()
    if not secret:
        fail("the secret is empty")
    if any(ord(c) < 32 or ord(c) == 127 for c in secret):
        fail("the secret must be one line of printable characters")
    return secret


def load_config(path):
    text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    data = parse(text, path)
    lines = text.splitlines(keepends=True)
    main, spans = ragbitd_spans(lines)
    exists = "eniglore-server" in (data.get("mcp_servers") or {})
    if exists and main is None:
        fail("config.toml defines eniglore-server as an inline table or dotted keys; "
             "edit it by hand, then run setup again")
    managed = main is not None and main > 0 and lines[main - 1].startswith(MARKER_PREFIX)
    return data, lines, main, spans, exists, managed


def set_key(lines, start, stop, key, value):
    """Replace the KEY = ... line of the table at lines[start:stop], or add it after the header."""
    pattern = re.compile(r"^[ \t]*" + re.escape(key) + r"[ \t]*=")
    line = f"{key} = {json.dumps(value)}\n"
    for index in range(start + 1, stop):
        if pattern.match(lines[index]):
            lines[index] = line
            return lines
    lines.insert(start + 1, line)
    return lines


def leftovers(home, data):
    for name, server in sorted((data.get("mcp_servers") or {}).items()):
        if name == "eniglore-server" or not isinstance(server, dict):
            continue
        host = urlparse(str(server.get("url", ""))).hostname or ""
        if "ragbit" in host or "ragbit" in name.lower():
            warn(f"[mcp_servers.{name}] in config.toml looks like an older Ragbit connection; "
                 "remove it to avoid two sets of notebook tools")
    for name in ("AGENTS.md", "AGENTS.override.md"):
        path = os.path.join(home, name)
        try:
            text = open(path, encoding="utf-8", errors="replace").read().lower()
        except OSError:
            continue
        if "ragbit" in text or "knowledge_search" in text:
            warn(f"{name} in CODEX_HOME mentions the EnigLore (Ragbit) notebook; the plugin's hook now gives "
                 "the policy, so remove that text to avoid two copies")


def without_ragbitd(data):
    data = json.loads(json.dumps(data, default=str))
    servers = data.get("mcp_servers")
    if isinstance(servers, dict):
        servers.pop("eniglore-server", None)
        if not servers:
            data.pop("mcp_servers")
    return data


def remove_dir(folder):
    if not os.path.isdir(folder):
        return False
    secret = os.path.join(folder, "secret")
    if os.path.isfile(secret):
        size = os.path.getsize(secret)
        with open(secret, "r+b") as f:
            f.write(b"\0" * size)
            f.flush()
            os.fsync(f.fileno())
    for name in os.listdir(folder):
        os.unlink(os.path.join(folder, name))
    os.rmdir(folder)
    return True


def cmd_set(home, url, force, helper_src, source):
    home = os.path.abspath(home)
    path = os.path.join(home, "config.toml")
    data, lines, main, spans, exists, managed = load_config(path)
    if exists and not managed and not force:
        fail("config.toml has an eniglore-server entry that setup did not write; "
             "run setup with --force to replace it")
    secret = read_secret(source)
    leftovers(home, data)

    folder = os.path.join(home, "eniglore-server")
    helper = f"sh '{folder}/headers.sh'"
    expected = {"url": url, "http_headers_helper": helper}
    if exists and managed:
        start, stop = next(span for span in spans if span[0] == main)
        lines = set_key(lines, start, stop, "http_headers_helper", helper)
        lines = set_key(lines, start, stop, "url", url)
        new = "".join(line for line in lines if not line.startswith("# eniglore-codex:end"))
        old_entry = dict(data["mcp_servers"]["eniglore-server"])
        old_entry.update(expected)
        expected = old_entry
    else:
        rest = "".join(drop(lines, spans if exists else []))
        block = f"{MARKER}\n[mcp_servers.eniglore-server]\nurl = {json.dumps(url)}\nhttp_headers_helper = {json.dumps(helper)}\n"
        if rest.strip():
            new = rest + ("" if rest.endswith("\n") else "\n") + "\n" + block
        else:
            new = block
    result = parse(new, path)
    if (json.loads(json.dumps(result.get("mcp_servers", {}).get("eniglore-server"), default=str))
            != json.loads(json.dumps(expected, default=str))
            or without_ragbitd(result) != without_ragbitd(data)):
        fail("the edited config.toml would not hold the expected entry; nothing was changed")

    old_umask = os.umask(0o077)
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        os.chmod(folder, 0o700)
        write_atomic(os.path.join(folder, "secret"), (secret + "\n").encode("utf-8"), 0o600)
        with open(helper_src, "rb") as f:
            write_atomic(os.path.join(folder, "headers.sh"), f.read(), 0o700)
        write_atomic(path, new.encode("utf-8"), 0o600)
    finally:
        os.umask(old_umask)
    print(f"eniglore-server: {'replaced' if exists else 'added'} {url}")
    print(f"eniglore-server: the secret is in {folder}/secret (0600); config.toml names only the helper")
    print("Next: start codex, open /hooks and trust the eniglore-codex SessionStart hook; trust it again after every plugin update.")
    return 0


def cmd_remove(home):
    home = os.path.abspath(home)
    path = os.path.join(home, "config.toml")
    data, lines, main, spans, exists, managed = load_config(path)
    if exists and not managed:
        fail("config.toml has an eniglore-server entry that setup did not write; remove it by hand")
    changed = False
    if exists or any(line.startswith(MARKER_PREFIX) for line in lines):
        new = "".join(drop(lines, spans))
        result = parse(new, path)
        if "eniglore-server" in (result.get("mcp_servers") or {}) or without_ragbitd(result) != without_ragbitd(data):
            fail("the edited config.toml would not be as expected; nothing was changed")
        write_atomic(path, new.encode("utf-8"), 0o600)
        changed = True
    changed = remove_dir(os.path.join(home, "eniglore-server")) or changed
    print("eniglore-server: removed" if changed else "eniglore-server: not set up")
    return 0


def main(argv):
    if len(argv) == 6 and argv[0] == "set":
        return cmd_set(argv[1], argv[2], argv[3] == "1", argv[4], argv[5])
    if len(argv) == 2 and argv[0] == "remove":
        return cmd_remove(argv[1])
    fail("usage: codex_config.py set HOME URL FORCE HELPER SOURCE | remove HOME")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
