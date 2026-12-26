#!/usr/bin/env python3
"""the session hook of doku-claude-code, without Claude Code. Run: python3 hook_test.py"""

import json
import os
import subprocess
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../plugins/doku-claude-code/hooks/session-start.sh")
POLICY = "## EnigLore for DokuWiki"
WARNING = "is not valid"


class HookTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name

    def settings(self, name, **plugins):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as handle:
            json.dump({"enabledPlugins": {k.replace("_", "-") + "@market": v for k, v in plugins.items()}}, handle, indent=2)

    def run_hook(self, *args, **env):
        env = {"PATH": os.environ["PATH"], "HOME": self.root, "CLAUDE_PROJECT_DIR": self.root + "/project", **env}
        before = sorted(os.walk(self.root))
        run = subprocess.run([HOOK, *args], env=env, cwd=self.root, capture_output=True, text=True, timeout=5)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        self.assertEqual(before, sorted(os.walk(self.root)), "the hook changed a file")
        return run.stdout

    def test_policy(self):
        out = self.run_hook("https://wiki.example.org")
        self.assertEqual(out.count(POLICY), 1)
        self.assertNotIn(WARNING, out)

    def test_valid_addresses(self):
        for wiki in ("https://example.org/dokuwiki", "https://example.org:8443", "http://localhost:8080/w",
                     "http://127.0.0.1:80", "http://[::1]:8080"):
            self.assertNotIn(WARNING, self.run_hook(wiki), wiki)

    def test_wrong_addresses(self):
        for wiki in ("", "wiki.example.org", "http://wiki.example.org", "https://wiki.example.org/", "https://a b",
                     "https://user:pass@example.org", "https://example.org/doku.php", "https://example.org?x=1",
                     "https://example.org/lib/plugins/mcp/mcp.php", "http://localhost.example.org",
                     "https://example.org/$(touch x)", "https://example.org\nhttps://b/"):
            out = self.run_hook(wiki)
            self.assertIn(WARNING, out, wiki)
            self.assertNotIn("pass@", out)

    def test_steps_back_for_eniglore_claude(self):
        self.settings(".claude/settings.json", eniglore_claude=True)
        out = self.run_hook("https://wiki.example.org")
        self.assertNotIn(POLICY, out)
        self.assertIn("not the default notebook", out)
        self.assertIn(WARNING, self.run_hook("wrong"))

    def test_other_settings_folder(self):
        self.settings(".claude/settings.json", eniglore_claude=True)
        self.settings("other/settings.json", doku_claude=True)
        self.assertIn(POLICY, self.run_hook("https://w.example", CLAUDE_CONFIG_DIR=self.root + "/other"))

    def test_closest_settings_decide(self):
        self.settings(".claude/settings.json", eniglore_claude=True)
        self.settings("project/.claude/settings.json", eniglore_claude=False)
        self.assertIn(POLICY, self.run_hook("https://w.example"))
        self.settings("project/.claude/settings.local.json", eniglore_claude=True)
        self.assertNotIn(POLICY, self.run_hook("https://w.example"))

    def test_inactive_or_similar_plugin(self):
        self.settings(".claude/settings.json", eniglore_claude=False, my_eniglore_claude=True, doku_claude=True)
        self.assertIn(POLICY, self.run_hook("https://w.example"))


if __name__ == "__main__":
    unittest.main()
