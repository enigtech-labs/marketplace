"""A local, in-memory MCP server with RagbitD's three folder-sync tools, for the client's offline tests.

It listens on 127.0.0.1 only and keeps every request it receives (tool,
arguments, body size, headers) so tests can assert what the client sent.
Semantics follow the server closely enough for the client: page ids by its rules,
plan actions, guard, put digest check, delete limit and `remaining`.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 1024 * 1024
SYNC_TOOLS = ["folder_sync_plan", "folder_sync_put", "folder_sync_delete"]


def digest(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").replace("\r", "\n").encode()).hexdigest()


def page_id(target: str, path: str) -> str:
    segments = path.split("/")
    segments[-1] = re.sub(r"\.(md|markdown|txt)$", "", segments[-1], flags=re.I)
    clean = []
    for s in segments:
        s = re.sub(r"[^a-z0-9._-]", "_", s.lower())
        s = re.sub(r"_+", "_", s).strip("._-")
        clean.append(s)
    return target + ":" + ":".join(clean)


class FakeSync:
    def __init__(self, secret: str, tools=None, delete_max: int = 100, sse: bool = False):
        self.secret = secret
        self.tools = SYNC_TOOLS if tools is None else tools
        self.delete_max = delete_max
        self.sse = sse
        self.pages: dict[str, dict] = {}   # page id -> {path, sha256, source, content, edited}
        self.requests: list[dict] = []     # every POST: {method, tool, args, size, headers}
        self.fail: dict[str, str] = {}     # tool -> forced outcome
        self.http_status: int | None = None
        self.guard_plan: str | None = None  # force the plan's guard verdict
        self.lock = threading.Lock()
        handler = self._handler()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/mcp"
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()

    # -- what tests look at ------------------------------------------------
    def calls(self, tool=None):
        return [r for r in self.requests if r["method"] == "tools/call" and (tool is None or r["tool"] == tool)]

    def tool_names(self):
        return [r["tool"] for r in self.calls()]

    def source_pages(self, source):
        return {pid: p for pid, p in self.pages.items() if p["source"] == source}

    # -- semantics -----------------------------------------------------------
    def _mine(self, target, source):
        return {pid: p for pid, p in self.pages.items()
                if pid.startswith(target + ":") and p["source"] == source}

    def _guard(self, keep_empty, pending, total):
        return (keep_empty and total > 0) or (pending >= 5 and pending * 100 > 25 * total)

    def plan(self, a):
        target, source = a["target"], a["source"]
        mine = self._mine(target, source)
        items, ids, counts = [], set(), {}
        for f in a["files"]:
            pid = page_id(target, f["path"])
            ids.add(pid)
            page = self.pages.get(pid)
            if not re.search(r"\.(md|markdown|txt)$", f["path"], re.I):
                item = {"path": f["path"], "page": pid, "action": "refused", "reason": "unsupported_type"}
            elif page is None:
                item = {"path": f["path"], "page": pid, "action": "create"}
            elif page["source"] != source:
                item = {"path": f["path"], "page": pid, "action": "refused", "reason": "other_source"}
            elif page["sha256"] != f["sha256"] or page["path"] != f["path"]:
                item = {"path": f["path"], "page": pid, "action": "update"}
            elif page.get("edited"):
                item = {"path": f["path"], "page": pid, "action": "overwrite"}
            else:
                item = {"path": f["path"], "page": pid, "action": "unchanged"}
            items.append(item)
            counts[item["action"]] = counts.get(item["action"], 0) + 1
        deletions = [{"path": p["path"], "page": pid} for pid, p in sorted(mine.items()) if pid not in ids]
        counts["delete"] = len(deletions)
        refused = self._guard(not a["files"], len(deletions), len(mine)) and not a.get("force", False)
        guard = self.guard_plan or ("refused" if refused else "ok")
        return {"outcome": "success", "items": items, "delete": deletions, "guard": guard,
                "counts": counts, "fingerprint": self.fingerprint(target, source)}

    def put(self, a):
        target, source = a["target"], a["source"]
        items, counts, changed = [], {}, False
        for f in a["files"]:
            pid = page_id(target, f["path"])
            page = self.pages.get(pid)
            if digest(f["content"]) != f["sha256"]:
                item = {"path": f["path"], "page": pid, "outcome": "refused", "reason": "digest_mismatch"}
            elif page is not None and page["source"] != source:
                item = {"path": f["path"], "page": pid, "outcome": "refused", "reason": "other_source"}
            elif page is not None and page["sha256"] == f["sha256"] and not page.get("edited") \
                    and page["path"] == f["path"]:
                item = {"path": f["path"], "page": pid, "outcome": "unchanged"}
            else:
                item = {"path": f["path"], "page": pid, "outcome": "created" if page is None else "updated"}
                self.pages[pid] = {"path": f["path"], "sha256": f["sha256"], "source": source,
                                   "content": f["content"]}
                changed = True
            items.append(item)
            counts[item["outcome"]] = counts.get(item["outcome"], 0) + 1
        return {"outcome": "success", "items": items, "counts": counts, "changed": changed}

    def delete(self, a):
        target, source = a["target"], a["source"]
        mine = self._mine(target, source)
        keep = {page_id(target, p) for p in a["keep"]}
        pending = sorted(pid for pid in mine if pid not in keep)
        if self._guard(not a["keep"], len(pending), len(mine)) and not a.get("force", False):
            return {"outcome": "guard_refused"}
        deleted = []
        for pid in pending[: self.delete_max]:
            deleted.append({"path": self.pages[pid]["path"], "page": pid})
            del self.pages[pid]
        return {"outcome": "success", "deleted": deleted, "failed": [],
                "remaining": len(pending) - len(deleted),
                "fingerprint": self.fingerprint(target, source), "changed": bool(deleted)}

    def fingerprint(self, target, source):
        lines = sorted(f"{p['path']}\t{p['sha256']}\n" for p in self._mine(target, source).values())
        return hashlib.sha256("".join(lines).encode()).hexdigest()

    # -- HTTP ----------------------------------------------------------------
    def _handler(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, status, payload=None, extra=None):
                body = b"" if payload is None else json.dumps(payload).encode()
                self.send_response(status)
                if payload is not None and fake.sse:
                    body = b"event: message\ndata: " + body + b"\n\n"
                    self.send_header("Content-Type", "text/event-stream")
                elif payload is not None:
                    self.send_header("Content-Type", "application/json")
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                size = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(size)
                headers = {k.lower(): v for k, v in self.headers.items()}
                try:
                    frame = json.loads(raw)
                except ValueError:
                    frame = {}
                method = frame.get("method")
                params = frame.get("params") or {}
                record = {"method": method, "tool": params.get("name"), "args": params.get("arguments"),
                          "size": size, "headers": headers}
                with fake.lock:
                    fake.requests.append(record)
                if fake.http_status:
                    return self._send(fake.http_status, {"error": "forced"})
                if size > MAX_BODY:
                    return self._send(413, {"error": "too large"})
                if headers.get("x-ragbit-secret") != fake.secret:
                    return self._send(401, {"error": "unauthenticated"})
                if method == "initialize":
                    return self._send(200, {"jsonrpc": "2.0", "id": frame["id"], "result": {
                        "protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                        "serverInfo": {"name": "fake-ragbitd", "version": "0.7.0"}}},
                        {"Mcp-Session-Id": "fake-session"})
                if headers.get("mcp-session-id") != "fake-session":
                    return self._send(400, {"error": "no session"})
                if method == "notifications/initialized":
                    return self._send(202)
                if method == "tools/list":
                    tools = [{"name": n, "inputSchema": {"type": "object"}}
                             for n in ["knowledge_search"] + list(fake.tools)]
                    return self._send(200, {"jsonrpc": "2.0", "id": frame["id"], "result": {"tools": tools}})
                if method == "tools/call":
                    name, args = params["name"], params["arguments"]
                    if name not in fake.tools:
                        return self._send(200, {"jsonrpc": "2.0", "id": frame["id"],
                                                "error": {"code": -32602, "message": "unknown tool"}})
                    with fake.lock:
                        if name in fake.fail:
                            body = {"outcome": fake.fail[name]}
                        else:
                            body = getattr(fake, name.removeprefix("folder_sync_"))(args)
                    body = {"outcome": body.pop("outcome"), "callerRole": args.get("role"), **body}
                    result = {"content": [{"type": "text", "text": json.dumps(body)}],
                              "isError": body["outcome"] != "success", "structuredContent": body}
                    return self._send(200, {"jsonrpc": "2.0", "id": frame["id"], "result": result})
                return self._send(400, {"error": "unknown method"})

        return Handler
