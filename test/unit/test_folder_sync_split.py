"""files over 128 KiB are sent as an
index page plus part pages <name>/part-NN of at most 128 KiB, cut at headings.

AIChat numbers a page's chunks pageID*100+n with no cap, so a page over 100
chunks overwrites the next page's chunks. Parts of
128 KiB stay well below that, also for CJK text.
"""

from __future__ import annotations

import importlib.util
import sys

import pytest

from fake_sync_server import digest, page_id
from test_folder_sync_client import SCRIPT, SOURCE, TARGET, env, fake, sent_paths  # noqa: F401 (fixtures)

KIB = 1024
PART = 128 * KIB


def client():
    """The client as a module; no __pycache__ in the published plugin tree."""
    old, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec = importlib.util.spec_from_file_location("ragbit_folder_sync", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


def doc(sections, words=600, title="Spec"):
    """A Markdown document with `sections` level-2 sections of about `words` words each."""
    out = [f"# {title}\n\n"]
    for i in range(sections):
        out.append(f"## Section {i:03}\n\n")
        out.append(" ".join(f"word{(i * 7 + j) % 97}" for j in range(words)) + ".\n\n")
    return "".join(out)


def body(part_text):
    """A part's text without its header (`# name (part n of m)` and a blank line)."""
    first, rest = part_text.split("\n\n", 1)
    assert first.startswith("# ") and "(part " in first
    return rest


def test_constants():
    c = client()
    assert c.SPLIT_BYTES == PART and c.MAX_PARTS == 99
    assert c.VERSION == "1.4.0"


def test_split_function_reassembles_and_cuts_at_headings():
    c = client()
    text = doc(120)  # about 500 KiB
    parts = c.split_text(text, "1-requirements.md")
    assert len(parts) >= 4
    assert all(len(p.encode()) <= PART for p in parts)
    assert "".join(body(p) for p in parts) == text
    for n, p in enumerate(parts, 1):
        assert p.startswith(f"# 1-requirements.md (part {n} of {len(parts)})\n\n")
        if n > 1:
            assert body(p).startswith("## Section "), "a later part starts at a heading"


def test_no_headings_falls_back_to_blank_lines_then_lines_then_bytes():
    c = client()
    paras = "\n\n".join("para " + "x" * 3000 for _ in range(120))  # no headings
    lines = "\n".join("line " + "y" * 900 for _ in range(400))     # no blank lines
    blob = "中" * (100 * KIB)                                        # one 300 KiB line, CJK
    for text in (paras, lines, blob):
        parts = c.split_text(text, "x.md")
        assert all(len(p.encode()) <= PART for p in parts)
        assert "".join(body(p) for p in parts) == text
    assert all(body(p).startswith("para ") for p in c.split_text(paras, "x.md"))
    assert all(body(p).startswith("line ") for p in c.split_text(lines, "x.md"))


def test_headings_in_code_fences_are_not_cut_points():
    c = client()
    # inside the fence: "# ..." lines, each followed by a blank line and text; a cut must come at a
    # blank line (before "z..."), never before a "# ..." line as if it were a heading
    fenced = "```\n" + "".join(f"# not a heading {i}\n\n" + "z" * 400 + "\n" for i in range(400)) + "```\n"
    text = "# Top\n\n" + "a" * 1000 + "\n\n" + fenced
    for p in c.split_text(text, "f.md")[1:]:
        assert not body(p).startswith("# not a heading"), "cut inside a fence is at a blank line or line"


def test_small_file_is_one_page(env, fake):
    text = doc(10)
    assert len(text.encode()) <= PART
    env.write("small.md", text)
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    assert sent_paths(fake) == ["small.md"]
    assert r.report["files"]["split"] == 0


def test_apply_index_and_parts(env, fake):
    text = doc(120)
    env.write("docs/1-requirements.md", text)
    env.write("docs/other.md", "# other\n")
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    sent = sorted(sent_paths(fake))
    parts = [p for p in sent if "/1-requirements/part-" in p]
    n = len(parts)
    assert n >= 4
    assert sent == sorted(["docs/1-requirements.md", "docs/other.md"]
                          + [f"docs/1-requirements/part-{i:02}.md" for i in range(1, n + 1)])
    pages = fake.source_pages(SOURCE)
    index = pages[page_id(TARGET, "docs/1-requirements.md")]["content"]
    assert index.startswith("# 1-requirements.md\n")
    assert f"{n} parts" in index
    for i in range(1, n + 1):
        assert f"part-{i:02}" in index
    joined = "".join(body(pages[page_id(TARGET, f"docs/1-requirements/part-{i:02}.md")]["content"])
                     for i in range(1, n + 1))
    assert joined == text
    for p in fake.calls("folder_sync_put"):
        for f in p["args"]["files"]:
            assert f["sha256"] == digest(f["content"]) and len(f["content"].encode()) <= PART
    assert r.report["files"]["split"] == 1
    assert r.report["split"] == [{"path": "docs/1-requirements.md", "parts": n}]


def test_rerun_and_small_edit_send_only_the_changed_part(env, fake):
    text = doc(120)
    env.write("big.md", text)
    assert env.run(url=fake.url).rc == 0
    before = len(fake.calls("folder_sync_put"))
    r = env.run(url=fake.url)
    assert r.rc == 0 and len(fake.calls("folder_sync_put")) == before, "unchanged rerun sends nothing"
    fake.requests.clear()
    env.write("big.md", text.replace("## Section 060\n\nword", "## Section 060\n\nedited word", 1))
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    sent = sent_paths(fake)
    assert len(sent) == 1 and sent[0].startswith("big/part-"), sent


def test_shrink_and_grow(env, fake):
    env.write("big.md", doc(120))
    assert env.run(url=fake.url).rc == 0
    n = len([p for p in fake.source_pages(SOURCE).values() if "/part-" in p["path"]])
    env.write("big.md", doc(60))   # fewer parts: the extra part pages are deleted
    r = env.run("--force", url=fake.url)
    assert r.rc == 0, r.stderr
    m = len([p for p in fake.source_pages(SOURCE).values() if "/part-" in p["path"]])
    assert 1 < m < n
    assert {d["path"] for d in r.report["deleted"]} == {f"big/part-{i:02}.md" for i in range(m + 1, n + 1)}
    env.write("big.md", "# now small\n")   # below 128 KiB: one page again, all parts deleted
    r = env.run("--force", url=fake.url)
    assert r.rc == 0, r.stderr
    left = fake.source_pages(SOURCE)
    assert [p["path"] for p in left.values()] == ["big.md"]
    assert left[page_id(TARGET, "big.md")]["content"] == "# now small\n"


def test_skipped_large_file_keeps_its_parts(env, fake):
    env.write("big.md", doc(120))
    assert env.run(url=fake.url).rc == 0
    pages_before = set(fake.source_pages(SOURCE))
    key = "pass" + "word"
    env.write("big.md", doc(120) + f"\n{key} = Abcdef123456789\n")   # now a secret: not sent
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    assert {s["path"]: s["reason"] for s in r.report["skipped"]} == {"big.md": "secret_content:assignment"}
    assert set(fake.source_pages(SOURCE)) == pages_before, "index and parts kept"


def test_too_many_parts_is_too_large(env, fake):
    env.write("huge.md", "## s\n\n" + ("w" * 1000 + "\n\n") * (100 * 131))   # about 12.9 MB: 100+ parts
    env.write("ok.md", "# ok\n")
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    assert {s["path"]: s["reason"] for s in r.report["skipped"]} == {"huge.md": "too_large"}
    assert sent_paths(fake) == ["ok.md"]


def test_name_clash_with_a_real_part_file(env, fake):
    env.write("big.md", doc(120))
    env.write("big/part-01.md", "# a real file\n")
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    clash = {s["path"] for s in r.report["skipped"] if s["reason"] == "collision"}
    assert clash == {"big.md", "big/part-01.md"}
    assert all(not p.startswith("big") for p in sent_paths(fake))


def test_dry_run_text_report_names_split_files(env, fake):
    env.write("big.md", doc(120))
    r = env.run("--dry-run", url=fake.url, json_out=False)
    assert r.rc == 0, r.stderr
    assert "split into parts" in r.stdout and "big.md" in r.stdout
    assert fake.calls("folder_sync_put") == []


def test_put_requests_hold_about_two_parts():
    """a slow server writes a 128 KiB page in several seconds
    and its pool stops a request at 35 s, so a put request carries at most BATCH_BODY bytes
    (one page alone may exceed it)."""
    c = client()
    assert c.BATCH_BODY == 320 * KIB


def test_split_file_puts_in_small_requests(env, fake):
    env.write("big.md", doc(120))   # about 500 KiB: 4 parts of up to 128 KiB + the index
    r = env.run(url=fake.url)
    assert r.rc == 0, r.stderr
    puts = fake.calls("folder_sync_put")
    assert len(puts) >= 2, "about 490 KiB in requests of at most 320 KiB"
    for p in puts:
        assert p["size"] <= 320 * KIB or len(p["args"]["files"]) == 1
