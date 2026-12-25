"""The folder-sync client script against a local fake server (fake_sync_server.py).

The script runs as a child process with HOME inside tmp_path and a bare
environment; the fake server listens on 127.0.0.1. No real network, no real
secrets. Test data holds no 64-hex literal and no key header.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import socket
import subprocess
import sys

import pytest

from fake_sync_server import FakeSync, digest
from pluginkit import MARKETPLACE, assert_isolated

SCRIPT = MARKETPLACE / "shared" / "folder-sync" / "eniglore-folder-sync.py"
TARGET = "rag:doc:test:client"
SOURCE = "test:/synthetic/folder"
SECRET = "s3cr3t-" + "ab" * 20  # not 64 hex
KEY_HEADER = "-----" + "BEGIN"


class Env:
    def __init__(self, tmp: pathlib.Path):
        self.tmp = tmp
        self.home = tmp / "home"
        self.home.mkdir()
        self.folder = tmp / "folder"
        self.folder.mkdir()
        self.secret_file = tmp / "secret"
        self.secret_file.write_text(SECRET + "\n")
        self.secret_file.chmod(0o600)

    def write(self, rel: str, content: str | bytes):
        p = self.folder / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            p.write_bytes(content)
        else:
            p.write_bytes(content.encode())
        return p

    def run(self, *args, url=None, secret=True, target=TARGET, source=SOURCE, env=None, json_out=True,
            folder=None):
        cmd = [sys.executable, str(SCRIPT), str(folder or self.folder)]
        if target is not None:
            cmd += ["--target", target]
        if source is not None:
            cmd += ["--source", source]
        if url is not None:
            cmd += ["--url", url]
        if secret:
            cmd += ["--secret-file", str(self.secret_file)]
        if json_out:
            cmd.append("--json")
        cmd += list(args)
        e = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.home), "LANG": "C.UTF-8"}
        e.update(env or {})
        assert_isolated(e, self.tmp)
        proc = subprocess.run(cmd, env=e, capture_output=True, text=True, timeout=120, cwd=str(self.tmp))
        report = None
        if json_out and proc.stdout.strip():
            report = json.loads(proc.stdout)
        return Result(proc, report)


class Result:
    def __init__(self, proc, report):
        self.rc, self.stdout, self.stderr, self.report = proc.returncode, proc.stdout, proc.stderr, report


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


@pytest.fixture
def fake():
    with FakeSync(SECRET) as f:
        yield f


def basic(env):
    env.write("README.md", "# Top\n")
    env.write("guides/Setup Guide.md", "# Setup\r\n\r\nWindows endings.\r\n")
    env.write("guides/deep/notes.TXT", "plain\n")
    env.write("guides/x.markdown", "# md\n")


def sent_paths(fake):
    return [f["path"] for r in fake.calls("folder_sync_put") for f in r["args"]["files"]]


# options -----------------------------------------------------------------

@pytest.mark.parametrize("target", [None, "rag:doc", "rag:doc:", "rag:x:y", "rag:doc:Upper", "rag:doc:a__b",
                                    "rag:doc:a:b:c:d:e:f:g", "rag:doc:-a"])
def test_bad_target(env, fake, target):
    basic(env)
    r = env.run(url=fake.url, target=target)
    assert r.rc == 2, (r.stdout, r.stderr)
    assert fake.requests == []


@pytest.mark.parametrize("source", ["", "a`b", "a\u00b7b", "a\nb", "x" * 201])
def test_bad_source(env, fake, source):
    basic(env)
    r = env.run(url=fake.url, source=source)
    assert r.rc == 2
    assert fake.requests == []


def test_missing_folder_and_bad_role(env, fake):
    r = env.run(url=fake.url, folder=env.tmp / "nope")
    assert r.rc == 2 and fake.requests == []
    basic(env)
    r = env.run("--role", "   ", url=fake.url)
    assert r.rc == 2 and fake.requests == []


def test_defaults_source_and_role(env, fake):
    basic(env)
    r = env.run("--dry-run", url=fake.url, source=None)
    assert r.rc == 0, r.stderr
    plan, = fake.calls("folder_sync_plan")
    host = socket.gethostname().split(".")[0]
    assert plan["args"]["source"] == f"{host}:{os.path.realpath(env.folder)}"
    assert plan["args"]["role"] == "folder-sync"
    assert r.report["source"] == plan["args"]["source"]


# secret -------------------------------------------------------------------

def test_secret_order(env, fake, tmp_path):
    basic(env)
    other = tmp_path / "other"
    other.write_text("wrong-secret\n")
    other.chmod(0o600)
    # --secret-file wins over RAGBIT_SECRET_FILE
    r = env.run("--dry-run", url=fake.url, env={"RAGBIT_SECRET_FILE": str(other)})
    assert r.rc == 0, r.stderr
    # RAGBIT_SECRET_FILE wins over the default file
    default = env.home / ".config" / "ragbitd" / "client-secret"
    default.parent.mkdir(parents=True)
    default.write_text("wrong-default\n")
    default.chmod(0o600)
    r = env.run("--dry-run", url=fake.url, secret=False, env={"RAGBIT_SECRET_FILE": str(env.secret_file)})
    assert r.rc == 0, r.stderr
    # the default file is used last
    default.write_text(SECRET + "\n")
    r = env.run("--dry-run", url=fake.url, secret=False)
    assert r.rc == 0, r.stderr
    for req in fake.requests:
        assert req["headers"]["x-ragbit-secret"] in (SECRET,)


@pytest.mark.parametrize("problem", ["mode", "missing", "empty"])
def test_secret_file_refused(env, fake, problem):
    basic(env)
    if problem == "mode":
        env.secret_file.chmod(0o640)
    elif problem == "missing":
        env.secret_file.unlink()
    else:
        env.secret_file.write_text("  \n")
    r = env.run("--dry-run", url=fake.url)
    assert r.rc == 2
    assert fake.requests == []
    assert SECRET not in r.stdout + r.stderr


def test_no_secret_anywhere(env, fake):
    basic(env)
    r = env.run("--dry-run", url=fake.url, secret=False)
    assert r.rc == 2 and fake.requests == []
    assert "client-secret" in r.stderr


def test_secret_only_in_header(env, fake):
    basic(env)
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    assert SECRET not in r.stdout + r.stderr
    for req in fake.requests:
        assert req["headers"]["x-ragbit-secret"] == SECRET
        assert SECRET not in json.dumps(req["args"] or {})


# url -----------------------------------------------------------------------

def test_url_order(env, fake):
    basic(env)
    r = env.run("--dry-run", url=fake.url, env={"RAGBIT_URL": "https://wrong.invalid/mcp"})
    assert r.rc == 0, r.stderr
    r = env.run("--dry-run", env={"RAGBIT_URL": fake.url})
    assert r.rc == 0, r.stderr
    f = env.home / ".config" / "ragbitd" / "client-url"
    f.parent.mkdir(parents=True)
    f.write_text(fake.url + "\n")
    r = env.run("--dry-run")
    assert r.rc == 0, r.stderr
    assert len(fake.calls("folder_sync_plan")) == 3


@pytest.mark.parametrize("url", [None, "http://example.com/mcp", "ftp://127.0.0.1/mcp", "notaurl"])
def test_url_refused(env, fake, url):
    basic(env)
    r = env.run("--dry-run", url=url)
    assert r.rc == 2
    assert fake.requests == []


# walk ------------------------------------------------------------------------

def test_walk_rules(env, fake):
    basic(env)
    env.write("img/logo.png", "png")
    env.write("data.json", "{}")
    env.write(".hidden.md", "# h\n")
    env.write(".dir/inside.md", "# h\n")
    env.write("drafts/wip.md", "# wip\n")
    env.write("a/skip-me.md", "# s\n")
    outside = env.tmp / "outside"
    outside.mkdir()
    (outside / "linked.md").write_text("# outside\n")
    (env.folder / "link.md").symlink_to(outside / "linked.md")
    (env.folder / "linkdir").symlink_to(outside, target_is_directory=True)
    r = env.run("--dry-run", "--exclude", "drafts", "--exclude", "a/skip-*.md", url=fake.url)
    assert r.rc == 0, r.stderr
    plan, = fake.calls("folder_sync_plan")
    paths = sorted(f["path"] for f in plan["args"]["files"])
    assert paths == ["README.md", "guides/Setup Guide.md", "guides/deep/notes.TXT", "guides/x.markdown"]
    files = r.report["files"]
    assert files["manifest"] == 4
    assert files["hidden"] == 2
    assert files["excluded"] == 2
    assert files["other_type"] == 2
    assert files["symlinks"] == 2


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                   env={"PATH": os.environ["PATH"], "HOME": str(cwd), "GIT_CONFIG_NOSYSTEM": "1",
                        "GIT_CONFIG_GLOBAL": "/dev/null"})


def test_git_ignore(env, fake):
    basic(env)
    env.write(".gitignore", "build/\n*.tmp.md\n")
    env.write("build/out.md", "# built\n")
    env.write("x.tmp.md", "# tmp\n")
    git(env.folder, "init", "-q")
    git(env.folder, "add", "README.md")   # one tracked, the rest untracked but not ignored
    r = env.run("--dry-run", url=fake.url)
    assert r.rc == 0, r.stderr
    plan, = fake.calls("folder_sync_plan")
    paths = sorted(f["path"] for f in plan["args"]["files"])
    assert paths == ["README.md", "guides/Setup Guide.md", "guides/deep/notes.TXT", "guides/x.markdown"]
    assert r.report["files"]["ignored"] == 2


def test_git_subfolder(env, fake):
    """SOURCE_DIR below the work tree root: paths stay relative to SOURCE_DIR."""
    env.write("docs/a.md", "# a\n")
    env.write("docs/sub/b.md", "# b\n")
    env.write("other.md", "# other\n")
    git(env.folder, "init", "-q")
    r = env.run("--dry-run", url=fake.url, folder=env.folder / "docs")
    assert r.rc == 0, r.stderr
    plan, = fake.calls("folder_sync_plan")
    assert sorted(f["path"] for f in plan["args"]["files"]) == ["a.md", "sub/b.md"]


# digest ----------------------------------------------------------------------

def test_digest_and_normalized_content(env, fake):
    env.write("crlf.md", "a\r\nb\r\n")
    env.write("cr.md", "a\rb\r")
    env.write("lf.md", "a\nb\n")
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    plan, = fake.calls("folder_sync_plan")
    want = hashlib.sha256(b"a\nb\n").hexdigest()
    assert {f["sha256"] for f in plan["args"]["files"]} == {want}
    put, = fake.calls("folder_sync_put")
    assert {f["content"] for f in put["args"]["files"]} == {"a\nb\n"}


# screening -------------------------------------------------------------------

SECRET_NAMES = [".env.md", "server.pem.md", "id_rsa.md", "api.key.txt"]
# Documents about secrets: the words alone are not a secret.
DOC_NAMES = ["aws-credentials.md", "my-secret-notes.md", "0002-secret-as-sensitive-plugin-setting.md"]
CONTENT_RULES = {
    "private_key": KEY_HEADER + " RSA PRIVATE KEY-----\nMIIB\n",
    "aws_access_key": "key AKIA" + "ABCDEFGHIJKLMNOP" + " here\n",
    "github_token": "token ghp_" + "a1" * 18 + "\n",
    "api_key": "use sk-" + "x1Y2" * 6 + " now\n",
    "slack_token": "xoxb-" + "1234567890-abc\n",
    "assignment": 'password = "' + "hunter2hunter2" + '"\n',
}
PLACEHOLDERS = "token: <your token here>\npassword=${PASSWORD}\napi_key: xxxxxxxxxxxxxxxx\n" \
               "secret: ~/.config/ragbitd/client-secret\ntoken = $TOKEN_FROM_ENV\n" \
               "**Secret:** agent-neutral by design\nToken: refreshed-automatically\n"


def test_screening(env, fake):
    env.write("ok.md", "# fine\n")
    env.write("placeholders.md", PLACEHOLDERS)
    for name in DOC_NAMES:
        env.write(name, "# about secrets\n")
    for name in SECRET_NAMES:
        env.write(name.lstrip("."), "# harmless\n") if name.startswith(".") else env.write(name, "# harmless\n")
    for rule, text in CONTENT_RULES.items():
        env.write(f"c/{rule}.md", "# doc\n" + text)
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    skipped = {s["path"]: s["reason"] for s in r.report["skipped"]}
    for rule in CONTENT_RULES:
        assert skipped[f"c/{rule}.md"] == f"secret_content:{rule}", skipped
    for name in ["server.pem.md", "id_rsa.md", "api.key.txt"]:
        assert skipped[name].startswith("secret_name:"), (name, skipped)
    for name in DOC_NAMES:
        assert name not in skipped and name in sent_paths(fake), (name, skipped)
    assert "env.md" not in skipped   # ".env.md" became "env.md" above: not a secret name
    assert "placeholders.md" not in skipped and "ok.md" not in skipped
    assert set(sent_paths(fake)).isdisjoint(skipped)
    # skipped files are in the manifest and in keep (A-007)
    plan, = fake.calls("folder_sync_plan")
    assert set(skipped) <= {f["path"] for f in plan["args"]["files"]}
    out = r.stdout + r.stderr
    for text in CONTENT_RULES.values():
        assert text.strip() not in out


def test_env_file_name(env, fake):
    env.write("env/.env.local.md", "# x\n")   # hidden anyway
    env.write("prod.env.md", "# x\n")
    env.write("ok.md", "# ok\n")
    r = env.run(url=fake.url)
    assert r.rc == 0
    assert {s["path"] for s in r.report["skipped"]} == set()
    env.write("Secret.MD", "# x\n")      # a name with "secret" is not skipped
    env.write("Server.KEY.md", "# x\n")  # a key file name is, case-insensitively
    r = env.run(url=fake.url)
    assert {s["path"]: s["reason"] for s in r.report["skipped"]} == {"Server.KEY.md": "secret_name:*.key"}


def test_skipped_pages_are_kept(env, fake):
    env.write("a.md", "# a\n")
    env.write("b.md", "# b\n")
    assert env.run(url=fake.url).rc == 0
    env.write("b.md", "# b\napi_key = 'abcd1234efgh5678'\n")
    r = env.run(url=fake.url)
    assert r.rc == 0
    assert {s["path"] for s in r.report["skipped"]} == {"b.md"}
    assert fake.calls("folder_sync_delete") == []
    assert len(fake.source_pages(SOURCE)) == 2


# not_text, too_large, too many -----------------------------------------------

def test_not_text_and_too_large(env, fake):
    env.write("bad.md", b"\xff\xfe\x00bad")
    env.write("nul.md", "a\x00b")
    env.write("big.md", "x" * (256 * 1024 + 1))   # client 1.3.0: split into parts, not skipped
    env.write("ok.md", "# ok\n")
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    skipped = {s["path"]: s["reason"] for s in r.report["skipped"]}
    assert skipped == {"bad.md": "not_text", "nul.md": "not_text"}
    assert sorted(sent_paths(fake)) == ["big.md", "big/part-01.md", "big/part-02.md", "big/part-03.md", "ok.md"]


def test_request_too_large_for_one_file(env, fake):
    # 200 KiB of control characters: each becomes \u00XX (6 bytes) in JSON. Client 1.3.0 splits
    # the file into 128 KiB parts, so each part's request stays under 1 MiB.
    env.write("ctrl.md", "\x01" * (200 * 1024))
    env.write("ok.md", "# ok\n")
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    assert r.report["skipped"] == []
    assert sorted(sent_paths(fake)) == ["ctrl.md", "ctrl/part-01.md", "ctrl/part-02.md", "ok.md"]
    assert all(p["size"] <= 1024 * 1024 for p in fake.requests)


def test_too_many_files(env, fake):
    for i in range(5001):
        env.write(f"d{i // 500}/f{i}.md", "x")
    r = env.run("--dry-run", url=fake.url)
    assert r.rc == 2
    assert fake.requests == []


# apply ------------------------------------------------------------------------

def test_apply_rerun_change_rename_remove(env, fake):
    basic(env)
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    assert r.report["outcome"] == "applied"
    assert fake.tool_names() == ["folder_sync_plan", "folder_sync_put"]
    assert r.report["put"] == {"created": 4}
    assert len(fake.source_pages(SOURCE)) == 4
    # rerun: plan only
    fake.requests.clear()
    r = env.run(url=fake.url)
    assert r.rc == 0 and fake.tool_names() == ["folder_sync_plan"]
    assert r.report["plan"]["counts"] == {"unchanged": 4, "delete": 0}
    # change, rename, remove
    env.write("README.md", "# Top v2\n")
    (env.folder / "guides" / "x.markdown").rename(env.folder / "guides" / "y.markdown")
    (env.folder / "guides" / "deep" / "notes.TXT").unlink()
    fake.requests.clear()
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    assert fake.tool_names() == ["folder_sync_plan", "folder_sync_put", "folder_sync_delete"]
    assert r.report["put"] == {"updated": 1, "created": 1}
    assert sorted(d["path"] for d in r.report["deleted"]) == ["guides/deep/notes.TXT", "guides/x.markdown"]
    delete, = fake.calls("folder_sync_delete")
    assert sorted(delete["args"]["keep"]) == ["README.md", "guides/Setup Guide.md", "guides/y.markdown"]
    assert "force" not in delete["args"]
    # and the server now mirrors the folder
    files = {p: (env.folder / p).read_text() for p in delete["args"]["keep"]}
    lines = sorted(f"{p}\t{digest(c)}\n" for p, c in files.items())
    assert fake.fingerprint(TARGET, SOURCE) == hashlib.sha256("".join(lines).encode()).hexdigest()


def test_overwrite_is_put(env, fake):
    basic(env)
    assert env.run(url=fake.url).rc == 0
    pid = next(pid for pid, p in fake.pages.items() if p["path"] == "README.md")
    fake.pages[pid]["edited"] = True
    fake.requests.clear()
    r = env.run(url=fake.url)
    assert r.rc == 0
    assert sent_paths(fake) == ["README.md"]
    assert r.report["plan"]["counts"]["overwrite"] == 1


def test_delete_repeats_while_remaining(env, tmp_path):
    with FakeSync(SECRET, delete_max=3) as fake:
        for i in range(10):
            env.write(f"f{i}.md", f"# {i}\n")
        assert env.run(url=fake.url).rc == 0
        for i in range(2, 10):
            (env.folder / f"f{i}.md").unlink()
        fake.requests.clear()
        r = env.run("--force", url=fake.url)
        assert r.rc == 0, r.stderr
        deletes = fake.calls("folder_sync_delete")
        assert len(deletes) == 3   # 3 + 3 + 2
        assert all(d["args"]["force"] is True for d in deletes)
        assert len(r.report["deleted"]) == 8
        assert r.report["requests"]["delete"] == 3


def test_sse_answers(env):
    with FakeSync(SECRET, sse=True) as fake:
        basic(env)
        r = env.run(url=fake.url)
        assert r.rc == 0, r.stderr
        assert r.report["put"] == {"created": 4}


# batching ---------------------------------------------------------------------

def test_file_count_batches(env, fake):
    for i in range(120):
        env.write(f"n/{i:03}.md", f"# {i}\n")
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    puts = fake.calls("folder_sync_put")
    # default 10 files a call: a put of 50 timed out on a slow server (~1 s a page, 35 s pool limit)
    assert [len(p["args"]["files"]) for p in puts] == [10] * 12
    assert r.report["putBatches"] == 12 and r.report["requests"]["put"] == 12


def test_batch_files_option(env, fake):
    for i in range(120):
        env.write(f"n/{i:03}.md", f"# {i}\n")
    r = env.run("--batch-files", "50", url=fake.url)
    assert r.rc == 0, r.stderr
    assert [len(p["args"]["files"]) for p in fake.calls("folder_sync_put")] == [50, 50, 20]


@pytest.mark.parametrize("value", ["0", "51", "x"])
def test_batch_files_bounds(env, fake, value):
    env.write("a.md", "# a\n")
    r = env.run("--batch-files", value, url=fake.url)
    assert r.rc == 2
    assert fake.requests == []


def test_size_batches(env, fake):
    # 120,000 bytes each: under the 128 KiB split size (client 1.3.0), 8 fit in 1 MiB
    for i in range(20):
        env.write(f"big/{i:02}.md", ("z" * 99 + "\n") * 1200)
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    puts = fake.calls("folder_sync_put")
    assert len(puts) >= 3
    assert all(p["size"] <= 1024 * 1024 for p in fake.requests)
    assert sorted(sent_paths(fake)) == sorted(f"big/{i:02}.md" for i in range(20))


# dry run -----------------------------------------------------------------------

def test_dry_run(env, fake):
    for i in range(70):
        env.write(f"n/{i:03}.md", f"# {i}\n")
    r = env.run("--dry-run", url=fake.url)
    assert r.rc == 0, r.stderr
    assert fake.tool_names() == ["folder_sync_plan"]
    assert r.report["outcome"] == "dry_run"
    assert r.report["putBatches"] == 7
    assert r.report["requests"] == {"plan": 1, "put": 0, "delete": 0}
    assert fake.pages == {}
    assert len(r.report["changes"]) == 70


# guard -------------------------------------------------------------------------

def test_guard_stops_before_writing(env, fake):
    for i in range(10):
        env.write(f"f{i}.md", f"# {i}\n")
    assert env.run(url=fake.url).rc == 0
    for i in range(8):
        (env.folder / f"f{i}.md").unlink()
    env.write("new.md", "# new\n")
    fake.requests.clear()
    r = env.run(url=fake.url)
    assert r.rc == 3
    assert r.report["outcome"] == "guard_refused"
    assert fake.tool_names() == ["folder_sync_plan"]
    assert "force" not in fake.calls("folder_sync_plan")[0]["args"]
    # with --force: plan preview and delete carry force
    fake.requests.clear()
    r = env.run("--force", url=fake.url)
    assert r.rc == 0, r.stderr
    assert fake.calls("folder_sync_plan")[0]["args"]["force"] is True
    assert fake.calls("folder_sync_delete")[0]["args"]["force"] is True
    assert len(fake.source_pages(SOURCE)) == 3


def test_dry_run_shows_guard(env, fake):
    for i in range(10):
        env.write(f"f{i}.md", f"# {i}\n")
    assert env.run(url=fake.url).rc == 0
    for i in range(8):
        (env.folder / f"f{i}.md").unlink()
    r = env.run("--dry-run", url=fake.url)
    assert r.rc == 0
    assert r.report["plan"]["guard"] == "refused"


def test_delete_guard_refused(env, fake):
    basic(env)
    assert env.run(url=fake.url).rc == 0
    (env.folder / "README.md").unlink()
    fake.fail["folder_sync_delete"] = "guard_refused"
    r = env.run(url=fake.url)
    assert r.rc == 3
    assert r.report["outcome"] == "guard_refused"


def test_empty_folder_needs_force(env, fake):
    basic(env)
    assert env.run(url=fake.url).rc == 0
    for p in sorted(env.folder.rglob("*"), reverse=True):
        p.unlink() if p.is_file() else p.rmdir()
    env.folder.mkdir(exist_ok=True)
    r = env.run(url=fake.url)
    assert r.rc == 3
    r = env.run("--force", url=fake.url)
    assert r.rc == 0, r.stderr
    assert fake.source_pages(SOURCE) == {}


# failures ----------------------------------------------------------------------

def test_plan_failure(env, fake):
    basic(env)
    fake.fail["folder_sync_plan"] = "dependency_unavailable"
    r = env.run(url=fake.url)
    assert r.rc == 1
    assert r.report["outcome"] == "failed"
    assert fake.tool_names() == ["folder_sync_plan"]


def test_put_failure_stops_before_delete(env, fake):
    basic(env)
    assert env.run(url=fake.url).rc == 0
    env.write("README.md", "# changed\n")
    (env.folder / "guides" / "x.markdown").unlink()
    fake.fail["folder_sync_put"] = "conflict"
    fake.requests.clear()
    r = env.run(url=fake.url)
    assert r.rc == 1
    assert fake.tool_names() == ["folder_sync_plan", "folder_sync_put"]
    assert "conflict" in r.report["error"]


@pytest.mark.parametrize("status,word", [(401, "unauthenticated"), (413, "too large"), (500, "HTTP 500")])
def test_http_errors(env, fake, status, word):
    basic(env)
    fake.http_status = status
    r = env.run(url=fake.url)
    assert r.rc == 1
    assert word in r.report["error"]
    assert SECRET not in r.stdout + r.stderr


def test_connection_refused(env):
    basic(env)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    r = env.run(url=f"http://127.0.0.1:{port}/mcp")
    assert r.rc == 1
    assert r.report["outcome"] == "failed"


def test_no_capability(env):
    with FakeSync(SECRET, tools=[]) as fake:
        basic(env)
        r = env.run(url=fake.url)
        assert r.rc == 1
        assert "folder-sync" in r.report["error"] and "0.7.0" in r.report["error"]
        assert fake.calls() == []


# report ------------------------------------------------------------------------

NEEDLE = "needle-content-7c1e"


def test_json_report_fields(env, fake):
    basic(env)
    env.write("n.md", f"# {NEEDLE}\n")
    r = env.run(url=fake.url)
    assert r.rc == 0
    rep = r.report
    for key in ("outcome", "target", "source", "files", "plan", "changes", "deletions", "put", "deleted",
                "refused", "skipped", "requests", "putBatches", "seconds", "error"):
        assert key in rep, key
    for key in ("walk", "plan", "put", "delete", "total"):
        assert isinstance(rep["seconds"][key], (int, float)), key
    assert rep["target"] == TARGET and rep["error"] is None
    assert NEEDLE not in r.stdout + r.stderr


def test_text_report(env, fake):
    basic(env)
    env.write("n.md", f"# {NEEDLE}\n")
    env.write("k.md", "token = 'abcdefgh12345678q'\n")
    r = env.run("--dry-run", url=fake.url, json_out=False)
    assert r.rc == 0, r.stderr
    out = r.stdout
    assert "dry run, nothing written" in out
    assert TARGET in out and "create 6" in out
    assert "k.md (secret_content:assignment)" in out
    assert NEEDLE not in out + r.stderr and "abcdefgh12345678q" not in out + r.stderr


def test_refused_files_listed(env, fake):
    basic(env)
    env.write("README.md", "# Top\n")
    fake.pages[f"{TARGET}:guides:x"] = {"path": "guides/x.markdown", "sha256": "0", "source": "someone-else",
                                         "content": ""}
    r = env.run(url=fake.url, json_out=False)
    assert r.rc == 0
    assert "guides/x.markdown (other_source)" in r.stdout


# agent neutrality --------------------------------------------------------------

def test_source_names_no_agent_config():
  
    import re
    text = SCRIPT.read_text(encoding="utf-8")
    m = re.search(r"^def agent_source\(.*?(?=^def |^class |^# --)", text, re.M | re.S)
    assert m, "agent_source() not found"
    rest = text.replace(m.group(0), "")
    for word in (".claude", ".copilot", "mcp-config", "CLAUDE_", "COPILOT_", "user_config"):
        assert word not in rest.split('"""', 2)[2], word   # the module help may name them
    assert set(re.findall(r"environ(?:\.get)?\(\s*[\"']([A-Z_]+)", rest)) <= {"RAGBIT_SECRET_FILE", "RAGBIT_URL"}
    assert set(re.findall(r"environ(?:\.get)?\(\s*[\"']([A-Z_]+)", m.group(0))) <= {"CLAUDE_CONFIG_DIR", "COPILOT_HOME"}


def test_runs_with_bare_environment(env, fake):
    basic(env)
    cmd = [sys.executable, str(SCRIPT), str(env.folder), "--target", TARGET, "--source", SOURCE,
           "--url", fake.url, "--secret-file", str(env.secret_file), "--dry-run"]
    proc = subprocess.run(cmd, env={"HOME": str(env.home)}, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
