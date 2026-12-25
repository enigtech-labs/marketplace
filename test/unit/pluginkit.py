"""Shared helpers of the offline tests (no fixtures here)."""

import json
import os
import pathlib

MARKETPLACE = pathlib.Path(__file__).resolve().parents[2]
PLUGIN = MARKETPLACE / "plugins" / "eniglore-claude"
HOOK = PLUGIN / "hooks" / "session-start.sh"
COPILOT = MARKETPLACE / "plugins" / "eniglore-copilot"
COPILOT_HOOK = COPILOT / "hooks" / "session-start.sh"
SETUP = COPILOT / "bin" / "setup.sh"
CLAUDE_SKILLS = {"search": "/eniglore-claude:search", "contribute": "/eniglore-claude:contribute"}
COPILOT_SKILLS = {"search": "eniglore-search", "contribute": "eniglore-contribute"}


def fill_policy(text, role, skills):
    """The policy as a hook delivers it (4.10)."""
    return (text.rstrip("\n").replace("{{ROLE}}", role)
            .replace("{{SEARCH_SKILL}}", skills["search"])
            .replace("{{CONTRIBUTE_SKILL}}", skills["contribute"]))
REAL_HOME = pathlib.Path(os.path.expanduser("~")).resolve()


def assert_isolated(env, tmp_root):
    """Refuse to run anything against the real profile."""
    tmp_root = pathlib.Path(tmp_root).resolve()
    for key in ("HOME", "CLAUDE_CONFIG_DIR", "COPILOT_HOME"):
        value = env.get(key)
        if value is None:
            continue
        path = pathlib.Path(value).resolve()
        if path in (REAL_HOME, REAL_HOME / ".claude", REAL_HOME / ".copilot"):
            raise AssertionError(f"{key} points at the real profile: {path}")
        if tmp_root not in path.parents and path != tmp_root:
            raise AssertionError(f"{key} is outside the test tmp dir: {path}")


class HookResult:
    def __init__(self, proc, elapsed):
        self.rc = proc.returncode
        self.stdout = proc.stdout
        self.stderr = proc.stderr
        self.elapsed = elapsed
        self.data = json.loads(proc.stdout) if proc.stdout.strip() else None

    @property
    def context(self):
        return self.data["hookSpecificOutput"]["additionalContext"]

    @property
    def system_message(self):
        return self.data.get("systemMessage")


def snapshot(*roots):
    """Path -> (bytes, mtime_ns) for every file under the roots."""
    out = {}
    for root in roots:
        root = pathlib.Path(root)
        if not root.exists():
            continue
        for p in sorted(root.rglob("*")):
            if p.is_file():
                st = p.stat()
                out[str(p)] = (p.read_bytes() if os.access(p, os.R_OK) else None, st.st_mtime_ns)
            else:
                out[str(p)] = ("dir", None)
    return out
