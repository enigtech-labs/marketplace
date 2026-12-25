#!/usr/bin/env python3
"""eniglore-folder-sync: mirror a folder of Markdown and text files into a
EnigLore Server namespace below rag:doc:, through EnigLore Server's folder-sync tools
(folder_sync_plan, folder_sync_put, folder_sync_delete).

    python3 eniglore-folder-sync.py SOURCE_DIR --target rag:doc:NAME[:SUB...]
            [--dry-run] [--force] [--source ID] [--exclude GLOB]... [--batch-files N]
            [--url URL] [--secret-file PATH] [--agent claude-code|copilot-cli]
            [--role ROLE] [--json]

New files become pages, changed files update their pages, and pages whose
files are gone are deleted (the wiki keeps their history). The server keeps
no state: each page carries a marker line naming the source and the file's
SHA-256. Pages without this source's marker are never touched.

Secret (the EnigLore Server client secret, sent only as the X-Ragbit-Secret
header): --secret-file, else $RAGBIT_SECRET_FILE, else the agent's own
secret when --agent is given, else ~/.config/ragbitd/client-secret. A
secret file must be readable by its owner only (chmod 600). Server: --url,
else $RAGBIT_URL, else the agent's URL (with the agent's secret), else the
first line of ~/.config/ragbitd/client-url.

--agent claude-code reads the copy that the eniglore-claude plugin's hook
keeps of the plugin's own settings: client-secret and client-url in
${CLAUDE_CONFIG_DIR:-~/.claude}/plugins/data/eniglore-claude-<marketplace>/.
--agent copilot-cli reads the eniglore-server entry of
${COPILOT_HOME:-~/.copilot}/mcp-config.json. Without --agent no agent's
configuration is read, so a person or cron runs the script the same way
from anywhere.

Files: .md, .markdown and .txt, recursively. Hidden files and folders,
symbolic links, files git ignores (inside a git work tree) and --exclude
globs are left out. Files that look like secrets, are not UTF-8 text or are
too large are never sent; they are reported by path and their existing pages
are kept.

A file over 128 KiB becomes an index page under its own name plus part pages
<name>/part-01, part-02, ... of at most 128 KiB each, cut at headings
(AIChat embeds a page in at most 100 chunks; a longer page overwrites the
next page's chunks). Each part is compared and sent on its own, so a small
edit re-sends one part.

Exit status: 0 done (a dry run too), 1 server or transport failure,
2 usage or configuration error (nothing sent), 3 the deletion guard refused
(nothing written; check the plan, then rerun with --force if intended).

Part of the eniglore-claude and eniglore-copilot plugins (skills folder-sync and
eniglore-folder-sync). Python 3.9 or later, standard library only. MIT License.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VERSION = "1.4.0"
PROTOCOL = "2025-06-18"
TYPES = (".md", ".markdown", ".txt")
MAX_FILES = 5000           # folder_sync_plan manifest bound
MAX_BATCH_FILES = 50       # folder_sync_put files per call (server bound)
BATCH_FILES = 10           # default files per put: a slow production wiki writes ~1 page/s, pool limit 35 s
MAX_BODY = 1024 * 1024     # RagbitD request body bound
BATCH_BODY = 320 * 1024    # put request bound: about two 128 KiB parts (~1.6 s a part on a fast host, ~6x on a slow one; pool 35 s)
SPLIT_BYTES = 128 * 1024   # larger files: index page + parts of at most this (AIChat <= 100 chunks a page)
MAX_PARTS = 99             # part-01 .. part-99; more is too_large
DELETE_PER_CALL = 10       # folder_sync_delete pages per call (server syncDeleteMax, 0.7.1)
MAX_DELETE_CALLS = 1000
TIMEOUT = 120
LIST_LIMIT = 50            # lines per list in the text report

TARGET = re.compile(r"\Arag:doc(?::[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?){1,6}\Z")
SECRET_NAMES = (".env*", "*.pem", "*.key", "id_*")  # key and env files; names like *secret* are often docs
CONTENT_RULES = (
    ("private_key", re.compile(r"-{5}BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-{5}")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})")),
    ("api_key", re.compile(r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20,}")),
    ("slack_token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
)
ASSIGNMENT = re.compile(
    r"(?i)(?<![A-Za-z0-9])(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|client[_-]?secret)"
    r"[\"']?[ \t]*[:=][ \t]*[\"']?([^\s\"'<>{}$%`]{12,})")
SECRET_DEFAULT = "~/.config/ragbitd/client-secret"
URL_DEFAULT = "~/.config/ragbitd/client-url"
AGENTS = ("claude-code", "copilot-cli")


class UsageError(Exception):
    """Exit 2: nothing was sent."""


class Failure(Exception):
    """Exit 1: a request failed or the server answered something unexpected."""


class GuardRefused(Exception):
    """Exit 3: the deletion guard refused; nothing was written."""


# -- options ---------------------------------------------------------------------

def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="eniglore-folder-sync",
        description="Mirror a folder of .md, .markdown and .txt files into an EnigLore Server namespace below rag:doc:.")
    p.add_argument("source_dir", metavar="SOURCE_DIR")
    p.add_argument("--target", required=True, help="namespace below rag:doc:, e.g. rag:doc:myproject")
    p.add_argument("--dry-run", action="store_true", help="only ask for the plan; change nothing")
    p.add_argument("--force", action="store_true", help="apply even when the deletion guard refuses")
    p.add_argument("--source", help="source id written into every page (default host:/absolute/path)")
    p.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                   help="leave out paths matching GLOB (relative path or any path segment); repeatable")
    p.add_argument("--url", help="EnigLore Server MCP endpoint (default $RAGBIT_URL, then " + URL_DEFAULT + ")")
    p.add_argument("--secret-file", help="client secret file (default $RAGBIT_SECRET_FILE, then "
                   + SECRET_DEFAULT + ")")
    p.add_argument("--agent", choices=AGENTS,
                   help="use this agent's own EnigLore Server secret and URL (after --secret-file and $RAGBIT_SECRET_FILE)")
    p.add_argument("--role", default="folder-sync", help="caller role sent with every call (default folder-sync)")
    p.add_argument("--json", action="store_true", help="print one JSON object instead of text")
    p.add_argument("--batch-files", type=int, default=BATCH_FILES, metavar="N",
                   help=f"files per put request, 1 to {MAX_BATCH_FILES} (default {BATCH_FILES})")
    p.add_argument("--version", action="version", version="%(prog)s " + VERSION)
    return p.parse_args(argv)


def check_options(a):
    root = Path(a.source_dir).expanduser()
    if not root.is_dir():
        raise UsageError(f"SOURCE_DIR is not a directory: {a.source_dir}")
    a.root = Path(os.path.realpath(root))
    if not TARGET.match(a.target) or "__" in a.target:
        raise UsageError("--target must be rag:doc: followed by 1 to 6 parts of a-z 0-9 . _ - "
                         "(each starting and ending with a letter or digit), e.g. rag:doc:myproject")
    if a.source is None:
        a.source = f"{socket.gethostname().split('.')[0]}:{a.root.as_posix()}"
    if not (1 <= len(a.source) <= 200) or not a.source.isprintable() or "`" in a.source or "\u00b7" in a.source:
        raise UsageError("--source must be 1 to 200 printable characters without ` or \u00b7")
    if not (1 <= a.batch_files <= MAX_BATCH_FILES):
        raise UsageError(f"--batch-files must be 1 to {MAX_BATCH_FILES}")
    a.role = a.role.strip()
    if not (1 <= len(a.role) <= 64):
        raise UsageError("--role must be 1 to 64 characters")
    agent_url = None
    path = a.secret_file or os.environ.get("RAGBIT_SECRET_FILE") or None
    if path is not None:
        a.secret = read_secret_file(path)
    else:
        agent_secret, agent_url, hint = agent_source(a.agent) if a.agent else (None, None, "")
        if agent_secret is not None:
            a.secret = agent_secret
        else:
            default = Path(SECRET_DEFAULT).expanduser()
            if not default.exists():
                raise UsageError("no client secret: " + hint + "pass --secret-file, set RAGBIT_SECRET_FILE, "
                                 "or create " + SECRET_DEFAULT + " (chmod 600)")
            a.secret = read_secret_file(str(default))
    a.url = resolve_url(a.url, agent_url)


def agent_source(agent):
    """(secret or None, url or None, setup hint) from the agent's own EnigLore Server settings.
    The only place that reads an agent's files."""
    if agent == "claude-code":
        hint = ("check the eniglore-claude plugin's server and secret (claude plugin configure "
                "eniglore-claude@<marketplace>) and start a new Claude Code session, or ")
        config = os.environ.get("CLAUDE_CONFIG_DIR") or str(Path("~/.claude").expanduser())
        data = Path(config) / "plugins" / "data"
        try:
            folders = sorted(d for d in data.glob("eniglore-claude-*") if (d / "client-secret").is_file())
        except OSError:
            folders = []
        if not folders:
            return None, None, hint
        if len(folders) > 1:
            raise UsageError("several eniglore-claude data folders: " + ", ".join(str(d) for d in folders)
                             + "; pass --secret-file")
        secret = read_secret_file(str(folders[0] / "client-secret"))
        try:
            url = (folders[0] / "client-url").read_text(encoding="utf-8").splitlines()[0].strip() or None
        except (OSError, IndexError, UnicodeDecodeError):
            url = None
        return secret, url, hint
    # copilot-cli
    home = os.environ.get("COPILOT_HOME") or str(Path("~/.copilot").expanduser())
    config = Path(home) / "mcp-config.json"
    hint = f"run the eniglore-copilot plugin's setup (bin/setup.sh or bin/setup.ps1), which writes {config}, or "
    try:
        if os.name == "posix" and config.stat().st_mode & 0o077:
            raise UsageError(f"{config} is readable by others; run: chmod 600 {config}")
        data = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None, hint
    entry = data.get("mcpServers") if isinstance(data, dict) else None
    entry = entry.get("eniglore-server") if isinstance(entry, dict) else None
    headers = entry.get("headers") if isinstance(entry, dict) else None
    secret = headers.get("X-Ragbit-Secret") if isinstance(headers, dict) else None
    if not isinstance(secret, str) or not secret.strip() or any(c in secret for c in "\r\n"):
        return None, None, hint
    url = entry.get("url")
    return secret.strip(), (url.strip() or None) if isinstance(url, str) else None, hint


def read_secret_file(path):
    p = Path(path).expanduser()
    try:
        if os.name == "posix" and p.stat().st_mode & 0o077:
            raise UsageError(f"the secret file {p} is readable by others; run: chmod 600 {p}")
        secret = p.read_text(encoding="utf-8").strip()
    except OSError:
        raise UsageError(f"cannot read the secret file {p}") from None
    except UnicodeDecodeError:
        raise UsageError(f"the secret file {p} is not text") from None
    if not secret or any(c in secret for c in "\r\n"):
        raise UsageError(f"the secret file {p} is empty or has more than one line")
    return secret


def resolve_url(option, agent_url=None):
    url = option or os.environ.get("RAGBIT_URL") or agent_url or None
    if url is None:
        default = Path(URL_DEFAULT).expanduser()
        try:
            url = default.read_text(encoding="utf-8").splitlines()[0].strip()
        except (OSError, IndexError, UnicodeDecodeError):
            raise UsageError("no server: pass --url, set RAGBIT_URL, or write the URL into "
                             + URL_DEFAULT) from None
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "https" and parts.hostname:
        return url
    if parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost"):
        return url
    raise UsageError("the server URL must start with https:// (http:// only for 127.0.0.1 or localhost)")


# -- files -----------------------------------------------------------------------

def git_files(root):
    """Paths git would track below root (tracked and untracked, not ignored), or None outside a work tree."""
    def git(*args):
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=300)
        if done.returncode != 0:
            raise OSError("git failed")
        return done.stdout
    try:
        if git("rev-parse", "--is-inside-work-tree").strip() != b"true":
            return None
        listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        ignored = git("ls-files", "-z", "--others", "--ignored", "--exclude-standard")
    except (OSError, subprocess.SubprocessError):
        return None
    split = lambda raw: sorted({p.decode("utf-8", "surrogateescape") for p in raw.split(b"\0") if p})
    return split(listed), split(ignored)


def walk_files(root):
    paths, hidden, links = [], 0, 0
    for here, dirs, files in os.walk(root, followlinks=False):
        rel = Path(here).relative_to(root).as_posix()
        keep = []
        for d in sorted(dirs):
            if os.path.islink(os.path.join(here, d)):
                links += 1
            elif d.startswith("."):
                hidden += 1
            else:
                keep.append(d)
        dirs[:] = keep
        for f in files:
            paths.append(f if rel == "." else f"{rel}/{f}")
    return sorted(paths), hidden, links


def excluded(path, globs):
    segments = path.split("/")
    return any(fnmatch.fnmatchcase(path, g) or any(fnmatch.fnmatchcase(s, g) for s in segments) for g in globs)


def list_files(root, globs):
    counts = {"manifest": 0, "hidden": 0, "excluded": 0, "ignored": 0, "other_type": 0, "symlinks": 0,
              "skipped": 0}
    from_git = git_files(root)
    if from_git is not None:
        candidates, ignored = from_git
        counts["ignored"] = sum(1 for p in ignored if not any(s.startswith(".") for s in p.split("/")))
    else:
        candidates, counts["hidden"], counts["symlinks"] = walk_files(root)
    kept = []
    for path in candidates:
        full = root / path
        if any(s.startswith(".") for s in path.split("/")):
            counts["hidden"] += 1
        elif excluded(path, globs):
            counts["excluded"] += 1
        elif os.path.islink(full):
            counts["symlinks"] += 1
        elif not full.is_file():
            continue
        elif not path.lower().endswith(TYPES):
            counts["other_type"] += 1
        else:
            kept.append(path)
    return kept, counts


def normalize(raw: bytes) -> bytes:
    return raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def screen_name(path):
    name = path.rsplit("/", 1)[-1].lower()
    stem = re.sub(r"\.(md|markdown|txt)\Z", "", name)
    for rule in SECRET_NAMES:
        if fnmatch.fnmatchcase(stem, rule) or fnmatch.fnmatchcase(name, rule):
            return "secret_name:" + rule
    return None


def screen_text(text):
    for rule, pattern in CONTENT_RULES:
        if pattern.search(text):
            return "secret_content:" + rule
    for m in ASSIGNMENT.finditer(text):
        value = m.group(1)
        if value[0] in "~/." or ":" in value or set(value.lower()) <= set("x*.-"):
            continue
        if not (re.search(r"[A-Za-z]", value) and re.search(r"[0-9]", value)):
            continue   # prose such as "Token: refreshed-automatically" (A-009)
        return "secret_content:assignment"
    return None


def read_file(root, path):
    """(digest, normalized text or None, skip reason or None). The text is returned for a
    skipped file too (never sent), so the pages of a split file can be kept."""
    norm = normalize((root / path).read_bytes())
    digest = hashlib.sha256(norm).hexdigest()
    try:
        text = norm.decode("utf-8")
    except UnicodeDecodeError:
        return digest, None, "not_text"
    if "\0" in text:
        return digest, None, "not_text"
    return digest, text, screen_name(path) or screen_text(text)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# -- large files: index page + parts -------------------------------------------------

HEADING = re.compile(r"#{1,6}(?:[ \t]|$)")
FENCE = re.compile(r"[ \t]{0,3}(```|~~~)")


def part_header(name, n, m):
    return f"# {name} (part {n} of {m})\n\n"


def pieces_of(text, budget):
    """[(text, bytes, heading, after_blank)]: the lines of `text`; a line over `budget` bytes
    is cut at UTF-8 character boundaries. `heading`: a Markdown heading outside a code fence;
    `after_blank`: the line before is blank. Both mark a good place to start a part."""
    out, fence, blank = [], False, False
    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\n")
        heading = not fence and bool(HEADING.match(bare))
        if FENCE.match(bare):
            fence = not fence
        data = line.encode("utf-8")
        first = True
        while data:
            cut = min(len(data), budget)
            while cut < len(data) and data[cut] & 0xC0 == 0x80:
                cut -= 1
            out.append((data[:cut].decode("utf-8"), cut, heading and first, blank and first))
            data, first = data[cut:], False
        blank = bare.strip() == ""
    return out


def split_text(text, name):
    """Part texts of at most SPLIT_BYTES each: a header line, then a slice of `text`; the
    slices joined give `text` back. A part ends before the last heading (outside code fences)
    that leaves it at least a quarter full, else before the last line after a blank line,
    else at the last line break, else inside a line."""
    budget = SPLIT_BYTES - len(part_header(name, MAX_PARTS, MAX_PARTS).encode("utf-8"))
    pieces = pieces_of(text, budget)
    bodies, start = [], 0
    while start < len(pieces):
        size, heading, blank, i = 0, None, None, start
        while i < len(pieces) and size + pieces[i][1] <= budget:
            if i > start and size >= budget // 4:
                heading = i if pieces[i][2] else heading
                blank = i if pieces[i][3] else blank
            size += pieces[i][1]
            i += 1
        end = len(pieces) if i == len(pieces) else (heading or blank or i)
        bodies.append("".join(p[0] for p in pieces[start:end]))
        start = end
    return [part_header(name, n, len(bodies)) + b for n, b in enumerate(bodies, 1)]


def index_text(name, size, parts):
    rows = []
    for n, part in enumerate(parts, 1):
        body = part.split("\n\n", 1)[1]
        first = next((ln.strip() for ln in body.splitlines() if ln.strip()), "")
        first = first[:100].replace("|", "\\|")
        rows.append(f"| part-{n:02} | {first} |\n")
    return (f"# {name}\n\nThis file is {size // 1024} KiB, more than the {SPLIT_BYTES // 1024} KiB "
            f"a synced page holds, so it is stored in {len(parts)} parts below this page, "
            f"cut at headings:\n\n| Part | Starts with |\n|---|---|\n" + "".join(rows))


def units_for(path, text):
    """[(page path, page text)] for one file: the file itself, or its index page and its
    parts <name>/part-NN<ext>; None when it needs more than MAX_PARTS parts."""
    size = len(text.encode("utf-8"))
    if size <= SPLIT_BYTES:
        return [(path, text)]
    name = path.rsplit("/", 1)[-1]
    stem, ext = os.path.splitext(name)
    parts = split_text(text, name)
    if len(parts) > MAX_PARTS:
        return None
    parent = path[: len(path) - len(name)]
    return [(path, index_text(name, size, parts))] + [
        (f"{parent}{stem}/part-{n:02}{ext}", part) for n, part in enumerate(parts, 1)]


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


# -- MCP -------------------------------------------------------------------------

class Session:
    """One MCP Streamable HTTP session with EnigLore Server."""

    def __init__(self, url, secret):
        self.url, self.secret, self.session, self.next_id = url, secret, None, 1
        self.context = ssl.create_default_context()

    def body(self, method, params):
        frame = {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params}
        return compact(frame).encode("utf-8")

    def post(self, data):
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "X-Ragbit-Secret": self.secret, "MCP-Protocol-Version": PROTOCOL,
                   "User-Agent": "eniglore-folder-sync/" + VERSION}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        request = urllib.request.Request(self.url, data=data, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT, context=self.context) as answer:
                return {k.lower(): v for k, v in answer.headers.items()}, answer.read()
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise Failure("unauthenticated: check the secret file") from None
            if error.code == 413:
                raise Failure("request too large (HTTP 413)") from None
            raise Failure(f"the server answered HTTP {error.code}") from None
        except (urllib.error.URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            raise Failure(f"cannot reach the server ({type(reason).__name__})") from None

    def rpc(self, method, params, data=None):
        data = data or self.body(method, params)
        if len(data) > MAX_BODY:
            raise Failure("request too large (over 1 MiB)")
        self.next_id += 1
        headers, raw = self.post(data)
        if method == "initialize":
            self.session = headers.get("mcp-session-id")
        frame = None
        try:
            if headers.get("content-type", "").startswith("text/event-stream"):
                for line in raw.decode("utf-8").splitlines():
                    if line.startswith("data:"):
                        candidate = json.loads(line[5:].strip())
                        if "id" in candidate:
                            frame = candidate
                            break
            else:
                frame = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            frame = None
        if not isinstance(frame, dict):
            raise Failure("the server's answer is not JSON-RPC")
        if "error" in frame:
            raise Failure("the server refused " + method)
        return frame.get("result") or {}

    def start(self):
        self.rpc("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                "clientInfo": {"name": "eniglore-folder-sync", "version": VERSION}})
        note = compact({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode()
        self.post(note)
        tools = self.rpc("tools/list", {}).get("tools", [])
        names = {t.get("name") for t in tools if isinstance(t, dict)}
        if "folder_sync_plan" not in names:
            raise Failure("the server offers no folder_sync tools to this secret: the binding lacks the "
                          "folder-sync capability, or the server is older than EnigLore Server 0.7.0")

    def call(self, name, arguments, data=None):
        result = self.rpc("tools/call", {"name": name, "arguments": arguments}, data)
        body = result.get("structuredContent")
        if not isinstance(body, dict):
            try:
                body = json.loads(result["content"][0]["text"])
            except (KeyError, IndexError, TypeError, ValueError):
                raise Failure(f"{name} gave no readable result") from None
        if not isinstance(body, dict) or "outcome" not in body:
            raise Failure(f"{name} gave no outcome")
        return body


# -- run -------------------------------------------------------------------------

def new_report(a):
    return {"outcome": None, "target": a.target, "source": a.source,
            "files": {}, "plan": {"counts": {}, "guard": None, "fingerprint": None},
            "changes": [], "deletions": [], "split": [], "put": {}, "deleted": [], "refused": [], "skipped": [],
            "requests": {"plan": 0, "put": 0, "delete": 0}, "putBatches": 0, "plannedDeleteCalls": 0,
            "seconds": {"walk": 0.0, "plan": 0.0, "put": 0.0, "delete": 0.0, "total": 0.0}, "error": None}


def put_frame(session, a, entries):
    args = {"role": a.role, "target": a.target, "source": a.source, "files": entries}
    return session.body("tools/call", {"name": "folder_sync_put", "arguments": args}), args


def pack(paths, sizes, base, limit=BATCH_FILES):
    """Greedy batches: at most `limit` files and a whole request of at most BATCH_BODY bytes
    (a single larger page goes alone; MAX_BODY is checked per page)."""
    batches, current, size = [], [], base
    for p in paths:
        extra = sizes[p] + (1 if current else 0)
        if current and (len(current) >= limit or size + extra > BATCH_BODY):
            batches.append(current)
            current, size, extra = [], base, sizes[p]
        current.append(p)
        size += extra
    if current:
        batches.append(current)
    return batches


def run(a, report):
    t0 = time.monotonic()
    paths, report["files"] = list_files(a.root, a.exclude)
    if len(paths) > MAX_FILES:
        raise UsageError(f"{len(paths)} files: at most {MAX_FILES} per target; split the folder or use --exclude")
    session = Session(a.url, a.secret)
    base = len(put_frame(session, a, [])[0]) + 16   # request bytes with no files, plus room for the id
    units, skip = {}, {}       # file -> [(page path, text or None, sha256)], file -> reason
    for path in paths:
        digest, text, reason = read_file(a.root, path)
        found = None if text is None else units_for(path, text)
        if found is None:
            reason = reason or "too_large"
            units[path] = [(path, None, digest)]
        else:
            units[path] = [(p, t, sha(t)) for p, t in found]
        if reason:
            skip[path] = reason
    real = {p.lower(): p for p in paths}
    for path, found in list(units.items()):    # a part name taken by a real file: send neither
        clash = [real[p.lower()] for p, _, _ in found[1:] if p.lower() in real]
        for other in clash + ([path] if clash else []):
            skip[other] = "collision"
            units[other] = units[other][:1]
    manifest, sizes, origin = [], {}, {}
    for path, found in units.items():
        for page_path, text, digest in found:
            manifest.append({"path": page_path, "sha256": digest})
            origin[page_path] = path
            if path not in skip and text is not None:
                sizes[page_path] = len(compact({"path": page_path, "sha256": digest,
                                                "content": text}).encode("utf-8"))
                if base + sizes[page_path] > MAX_BODY:
                    skip[path] = "too_large"
    for path in skip:
        for page_path, _, _ in units[path]:
            sizes.pop(page_path, None)
    if len(manifest) > MAX_FILES:
        raise UsageError(f"{len(manifest)} pages (large files are split): at most {MAX_FILES} per target; "
                         "split the folder or use --exclude")
    report["split"] = [{"path": p, "parts": len(u) - 1} for p, u in units.items() if len(u) > 1 and p not in skip]
    report["files"]["manifest"] = len(manifest)
    report["files"]["split"] = len(report["split"])
    report["files"]["skipped"] = len(skip)
    report["skipped"] = [{"path": p, "reason": r} for p, r in skip.items()]
    digests = {m["path"]: m["sha256"] for m in manifest}
    report["seconds"]["walk"] = round(time.monotonic() - t0, 3)

    common = {"role": a.role, "target": a.target, "source": a.source}
    plan_args = dict(common, files=manifest)
    if a.force:
        plan_args["force"] = True
    if len(session.body("tools/call", {"name": "folder_sync_plan", "arguments": plan_args})) > MAX_BODY - 16:
        raise UsageError("the file list is over 1 MiB; split the folder or use --exclude")

    t = time.monotonic()
    session.start()
    plan = session.call("folder_sync_plan", plan_args, session.body(
        "tools/call", {"name": "folder_sync_plan", "arguments": plan_args}))
    report["requests"]["plan"] += 1
    report["seconds"]["plan"] = round(time.monotonic() - t, 3)
    if plan["outcome"] != "success":
        raise Failure("folder_sync_plan answered " + str(plan["outcome"]))
    items = plan.get("items") or []
    report["plan"] = {"counts": plan.get("counts") or {}, "guard": plan.get("guard"),
                      "fingerprint": plan.get("fingerprint")}
    changes = [i for i in items if i.get("action") in ("create", "update", "overwrite")]
    report["changes"] = [{"path": i["path"], "action": i["action"]} for i in changes]
    report["refused"] = [{"path": i["path"], "reason": i.get("reason", "refused")}
                         for i in items if i.get("action") == "refused"]
    report["deletions"] = [{"path": d.get("path"), "page": d.get("page")} for d in plan.get("delete") or []]
    send = [i["path"] for i in changes if i["path"] in sizes]
    batches = pack(send, sizes, base, a.batch_files)
    report["putBatches"] = len(batches)
    report["plannedDeleteCalls"] = -(-len(report["deletions"]) // DELETE_PER_CALL)

    if a.dry_run:
        report["outcome"] = "dry_run"
        return 0
    if plan.get("guard") == "refused" and not a.force:
        raise GuardRefused("the plan's deletion guard refused; nothing was written")

    t = time.monotonic()
    sent = 0
    for batch in batches:
        entries, fresh = [], {}
        for path in batch:
            file = origin[path]
            if file not in fresh:   # read again: a file changed since the plan is not sent
                _, text, reason = read_file(a.root, file)
                found = units_for(file, text) if text is not None and reason is None else None
                fresh[file] = dict(found or [])
            text = fresh[file].get(path)
            if text is None or sha(text) != digests[path]:
                report["skipped"].append({"path": path, "reason": "changed_during_run"})
                continue
            entries.append({"path": path, "sha256": digests[path], "content": text})
        if not entries:
            continue
        data, args = put_frame(session, a, entries)
        answer = session.call("folder_sync_put", args, data)
        report["requests"]["put"] += 1
        sent += 1
        if answer["outcome"] != "success":
            raise Failure("folder_sync_put answered " + str(answer["outcome"]))
        for item in answer.get("items") or []:
            outcome = item.get("outcome", "unknown")
            report["put"][outcome] = report["put"].get(outcome, 0) + 1
            if outcome == "refused":
                report["refused"].append({"path": item.get("path"), "reason": item.get("reason", "refused")})
    report["putBatches"] = sent
    report["files"]["skipped"] = len(report["skipped"])
    report["seconds"]["put"] = round(time.monotonic() - t, 3)

    t = time.monotonic()
    if report["deletions"]:
        delete_args = dict(common, keep=[m["path"] for m in manifest])
        if a.force:
            delete_args["force"] = True
        for _ in range(MAX_DELETE_CALLS):
            answer = session.call("folder_sync_delete", delete_args)
            report["requests"]["delete"] += 1
            if answer["outcome"] == "guard_refused":
                raise GuardRefused("folder_sync_delete: the deletion guard refused")
            if answer["outcome"] != "success":
                raise Failure("folder_sync_delete answered " + str(answer["outcome"]))
            deleted = answer.get("deleted") or []
            report["deleted"] += [{"path": d.get("path"), "page": d.get("page")} for d in deleted]
            report["refused"] += [{"path": f.get("path"), "reason": "delete:" + str(f.get("reason"))}
                                  for f in answer.get("failed") or []]
            report["plan"]["fingerprint"] = answer.get("fingerprint", report["plan"]["fingerprint"])
            if not answer.get("remaining"):
                break
            if not deleted:
                raise Failure("folder_sync_delete made no progress")
    report["seconds"]["delete"] = round(time.monotonic() - t, 3)
    report["outcome"] = "applied"
    return 0


# -- report ----------------------------------------------------------------------

HEADERS = {"dry_run": "dry run, nothing written", "applied": "applied",
           "guard_refused": "guard refused", "failed": "failed"}
ACTIONS = ("create", "update", "overwrite", "unchanged", "refused", "delete")


def text_report(r):
    out = [f"EnigLore folder-sync: {HEADERS.get(r['outcome'], r['outcome'])}",
           f"  target: {r['target']}   source: {r['source']}"]
    f = r["files"]
    if f:
        out.append(f"  files: {f.get('manifest', 0)} in the manifest; left out: {f.get('hidden', 0)} hidden, "
                   f"{f.get('excluded', 0)} excluded, {f.get('ignored', 0)} ignored by git, "
                   f"{f.get('other_type', 0)} other types, {f.get('symlinks', 0)} symbolic links")
    if r["plan"]["guard"] is not None:
        counts = r["plan"]["counts"]
        listed = ", ".join(f"{k} {counts.get(k, 0)}" for k in ACTIONS)
        out.append(f"  plan: {listed}; guard {r['plan']['guard']}")
    if r["outcome"] == "dry_run":
        out.append(f"  an apply would send {r['putBatches']} put request(s) and "
                   f"{r['plannedDeleteCalls']} or more delete request(s)")
    if r["put"]:
        out.append("  put: " + ", ".join(f"{k} {v}" for k, v in sorted(r["put"].items())))

    def listing(title, rows, fmt):
        if rows:
            out.append(f"  {title} ({len(rows)}):")
            out.extend("    " + fmt(x) for x in rows[:LIST_LIMIT])
            if len(rows) > LIST_LIMIT:
                out.append(f"    … and {len(rows) - LIST_LIMIT} more (--json lists all)")

    if r["outcome"] in ("dry_run", "guard_refused"):
        listing("would delete", r["deletions"], lambda x: f"{x['path']} -> {x['page']}")
    listing("deleted", r["deleted"], lambda x: f"{x['path']} -> {x['page']}")
    listing("refused", r["refused"], lambda x: f"{x['path']} ({x['reason']})")
    listing("skipped, not sent", r["skipped"], lambda x: f"{x['path']} ({x['reason']})")
    listing("split into parts (over 128 KiB)", r["split"], lambda x: f"{x['path']} ({x['parts']} parts)")
    q, s = r["requests"], r["seconds"]
    out.append(f"  requests: plan {q['plan']}, put {q['put']}, delete {q['delete']}; seconds: walk {s['walk']}, "
               f"plan {s['plan']}, put {s['put']}, delete {s['delete']}, total {s['total']}")
    if r["error"]:
        out.append(f"  error: {r['error']}")
    return "\n".join(out)


def main(argv=None):
    a = parse_args(sys.argv[1:] if argv is None else argv)
    start = time.monotonic()
    report = None
    try:
        check_options(a)
        report = new_report(a)
        code = run(a, report)
    except UsageError as error:
        print(f"eniglore-folder-sync: {error}", file=sys.stderr)
        return 2
    except GuardRefused as error:
        report["outcome"], report["error"], code = "guard_refused", str(error), 3
    except Failure as error:
        report["outcome"], report["error"], code = "failed", str(error), 1
    except KeyboardInterrupt:
        print("eniglore-folder-sync: interrupted; rerun to complete", file=sys.stderr)
        return 130
    except Exception as error:  # never a traceback: it could quote content
        if report is None:
            print(f"eniglore-folder-sync: internal error ({type(error).__name__})", file=sys.stderr)
            return 1
        report["outcome"], report["error"], code = "failed", f"internal error ({type(error).__name__})", 1
    report["seconds"]["total"] = round(time.monotonic() - start, 3)
    print(json.dumps(report, ensure_ascii=False, indent=1) if a.json else text_report(report))
    if report["error"]:
        print(f"eniglore-folder-sync: {report['error']}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
