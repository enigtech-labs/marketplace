#!/usr/bin/env python3
"""doku-copilot-cli and doku-codex, without the clients. Offline."""

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest

CLIENTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../plugins")
TOOLS = ["plugin_eniglore_search", "plugin_eniglore_get", "plugin_eniglore_contribute"]
WIKI = "https://wiki.example.org"
MCP = WIKI + "/lib/plugins/mcp/mcp.php"
TOKEN = "abc.DEF-123_x"
NAME = "eniglore-dokuwiki"
POLICY = "## EnigLore for DokuWiki"
WRONG = ("", "wiki.example.org", "http://wiki.example.org", "https://wiki.example.org/", "https://a b",
         "https://user:pass@example.org", "https://example.org/doku.php", "https://example.org?x=1",
         "https://example.org/lib/plugins/mcp/mcp.php", "http://localhost.example.org",
         "https://example.org/$(touch x)", "https://example.org\nhttps://b/", "https://example.org\n")


def text_of(plugin, *path):
    with open(os.path.join(CLIENTS, plugin, *path)) as handle:
        return handle.read()


class Plugin:
    """Everything that both plugins must do; the subclasses add the client's own format."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.home = os.path.join(self.root, "it's home")
        self.config = os.path.join(self.home, self.CONFIG)
        self.token_file = os.path.join(self.root, "token")
        self.write(self.token_file, TOKEN + "\n", 0o600)

    def write(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as handle:
            handle.write(text)
        os.chmod(path, mode)

    def read(self, path=None):
        with open(path or self.config) as handle:
            return handle.read()

    def files(self):
        out = {}
        for folder, _, names in os.walk(self.root):
            for name in names:
                path = os.path.join(folder, name)
                out[path] = (self.read(path), stat.S_IMODE(os.stat(path).st_mode))
        return out

    def run_file(self, *path, args=(), stdin=""):
        env = {"PATH": os.environ["PATH"], "HOME": self.root, self.HOME: self.home}
        return subprocess.run([sys.executable, os.path.join(CLIENTS, self.PLUGIN, *path), *args], env=env,
                              cwd=self.root, input=stdin, capture_output=True, text=True, timeout=10)

    def setup(self, *args, ok=True):
        run = self.run_file("bin", "setup.py", args=args)
        self.assertEqual(run.returncode, 0 if ok else 2, run.stderr)
        self.assertNotIn(TOKEN, run.stdout + run.stderr)
        self.assertNotIn("Traceback", run.stderr)
        return run.stdout + run.stderr

    def add(self, wiki=WIKI, ok=True):
        return self.setup("--wiki", wiki, "--token-file", self.token_file, ok=ok)

    def refused(self, *args):
        before = self.files()
        said = self.setup(*args, ok=False)
        self.assertEqual(before, self.files(), "setup refused but changed a file")
        return said

    def hook(self, stdin="{}"):
        before = self.files()
        run = self.run_file("hooks", "session_start.py", stdin=stdin)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        self.assertEqual(before, self.files(), "the hook changed a file")
        self.assertNotIn(TOKEN, run.stdout)
        return self.context(json.loads(run.stdout))

    # 

    def test_add_to_empty_settings(self):
        self.add()
        entry = self.entry()
        self.assertEqual((entry["url"], self.tools(entry)), (MCP, TOOLS))
        self.assertEqual(self.header(entry), {"Authorization": "Bearer " + TOKEN})
        for path, (text, mode) in self.files().items():
            if TOKEN in text:
                self.assertEqual(mode, 0o600, path)
                self.assertIn(path, (self.token_file, self.TOKEN_AT.format(home=self.home)))

    def test_same_addresses_as_doku_claude(self):
        for wiki in ("https://example.org/dokuwiki", "https://example.org:8443", "http://localhost:8080/w",
                     "http://127.0.0.1:80", "http://[::1]:8080"):
            self.add(wiki)
            self.assertEqual(self.entry()["url"], wiki + "/lib/plugins/mcp/mcp.php")
        for wiki in WRONG:
            self.assertNotIn("pass@", self.refused("--wiki", wiki, "--token-file", self.token_file))

    def test_other_settings_stay(self):
        self.write(self.config, self.OTHER)
        before = self.data()
        self.add()
        self.assertEqual(before, self.without(self.data()))
        once = self.read()
        self.add()
        self.assertEqual(once, self.read(), "a second run changed something")
        self.setup("--remove")
        self.assertEqual(before, self.data())

    def test_change_keeps_what_the_user_added(self):
        self.add()
        self.user_edit()
        old = dict(self.entry())
        self.write(self.token_file, "second.token\n", 0o600)
        self.add("https://new.example.org")
        entry = self.entry()
        self.assertEqual(self.header(entry), {"Authorization": "Bearer second.token"})
        self.assertEqual(entry["url"], "https://new.example.org/lib/plugins/mcp/mcp.php")
        for key in set(old) - {"url", "headers"}:
            self.assertEqual(old[key], entry[key])
        self.assertNotIn(TOKEN, "".join(t for t, _ in self.files().values()))

    def test_remove(self):
        self.setup("--remove")
        self.add()
        self.user_edit()
        self.setup("--remove")
        self.assertNotIn(NAME, self.read())
        self.assertNotIn(TOKEN, "".join(t for p, (t, _) in self.files().items() if p != self.token_file))

    def test_wrong_calls(self):
        self.write(self.config, self.OTHER)
        self.refused()
        self.refused("--wiki", WIKI)  # no terminal to ask for the token
        self.refused("--wiki", WIKI, "--token-file", self.root + "/none")
        self.refused("--wiki", WIKI, "--token-file", self.root)
        self.refused("--wiki", WIKI, "--remove")
        self.refused("--wiki", WIKI, "--token", TOKEN)
        os.chmod(self.token_file, 0o640)
        self.refused("--wiki", WIKI, "--token-file", self.token_file)
        for bad in ("", "\n", "a b", "a\nb", "a\x07", "t\u00f6ken", 'a"b'):
            self.write(self.token_file, bad, 0o600)
            self.refused("--wiki", WIKI, "--token-file", self.token_file)

    def test_broken_settings_are_not_touched(self):
        for broken in self.BROKEN:
            self.write(self.config, broken)
            self.refused("--wiki", WIKI, "--token-file", self.token_file)

    def test_linked_settings_stay_a_link(self):
        target = os.path.join(self.root, "dotfiles", "file")
        self.write(target, self.OTHER)
        os.makedirs(self.home)
        os.symlink(target, self.config)
        self.add()
        self.assertTrue(os.path.islink(self.config))
        self.assertIn(NAME, self.read(target))

    # 

    def test_policy(self):
        self.add()
        text = self.hook()
        self.assertEqual(text.count(POLICY), 1)
        self.assertNotIn("setup.py", text)
        self.assertEqual(text, self.hook(stdin=""))

    def test_notice_without_a_connection(self):
        for config in (None, self.OTHER, *self.BROKEN):
            if config is not None:
                self.write(self.config, config)
            text = self.hook()
            self.assertIn(POLICY, text)
            self.assertIn("setup.py", text)

    def test_steps_back(self):
        self.add()
        self.activate(self.SERVER + "@market", True)
        text = self.hook()
        self.assertNotIn(POLICY, text)
        self.assertIn("not the default notebook", text)

    def test_inactive_or_similar_plugin(self):
        self.add()
        self.activate(self.SERVER + "@market", False)
        self.activate("my-" + self.SERVER + "@market", True)
        self.activate(self.PLUGIN + "@market", True)
        self.assertIn(POLICY, self.hook())

    # 

    def test_same_words_as_doku_claude(self):
        def neutral(text, plugin, agent, names, repair):
            text = " ".join(text.split())
            for old, new in names.items():
                text = text.replace(old, new)
            return text.replace(repair, "REPAIR").replace(plugin, "PLUGIN").replace(agent, "AGENT")

        claude = {"/doku-claude-code:search": "SEARCH", "/doku-claude-code:contribute": "CONTRIBUTE",
                  "name: search": "name: S", "name: contribute": "name: C"}
        for ours, theirs in (("policy/notebook-policy.md",) * 2, (self.SKILLS[0], "skills/search/SKILL.md"),
                             (self.SKILLS[1], "skills/contribute/SKILL.md")):
            self.assertEqual(neutral(text_of(self.PLUGIN, ours), self.PLUGIN, self.AGENT, self.NAMES, self.REPAIR),
                             neutral(text_of("doku-claude-code", theirs), "doku-claude-code", "claude-code", claude,
                                     "may be wrong or no longer valid."), ours)

    def test_no_private_names(self):
        words = ["enigtech", "/home/"]
        for folder, _, names in os.walk(os.path.join(CLIENTS, self.PLUGIN)):
            for name in names:
                if "__pycache__" not in folder:
                    text = self.read(os.path.join(folder, name))
                    for word in words:
                        self.assertIsNone(re.search(word, text, re.I), (name, word))

    def test_name_and_license(self):
        self.assertEqual(json.loads(text_of(self.PLUGIN, "plugin.json"))["name"], self.PLUGIN)
        self.assertEqual(text_of(self.PLUGIN, "LICENSE"), text_of("doku-claude-code", "LICENSE"))


class Copilot(Plugin, unittest.TestCase):
    PLUGIN, SERVER, AGENT = "doku-copilot-cli", "eniglore-copilot", "copilot-cli"
    HOME, CONFIG, TOKEN_AT = "COPILOT_HOME", "mcp-config.json", "{home}/mcp-config.json"
    SKILLS = "skills/doku-search/SKILL.md", "skills/doku-contribute/SKILL.md"
    NAMES = {"name: doku-search": "name: S", "name: doku-contribute": "name: C",
             "`doku-search`": "`SEARCH`", "`doku-contribute`": "`CONTRIBUTE`"}
    REPAIR = "may be wrong or no longer valid; the plugin's `bin/setup.py` sets a new one."
    OTHER = '{"mcpServers": {"other": {"type": "http", "url": "https://o.example", "headers": {"K": "v"}}}, "x": [1]}'
    BROKEN = "{", "[]", '{"mcpServers": []}', '{"mcpServers": {"eniglore-dokuwiki": 1}}'

    def data(self):
        return json.loads(self.read())

    def without(self, data):
        del data["mcpServers"][NAME]
        return data

    def entry(self):
        return self.data()["mcpServers"][NAME]

    def tools(self, entry):
        return entry["tools"]

    def header(self, entry):
        return entry["headers"]

    def user_edit(self):
        data = self.data()
        data["mcpServers"][NAME].update(tools=TOOLS[:2], timeout=9)
        self.write(self.config, json.dumps(data), 0o600)

    def context(self, answer):
        return answer["additionalContext"]

    def activate(self, plugin, on):
        path = os.path.join(self.home, "settings.json")
        data = json.loads(self.read(path).split("\n", 1)[1]) if os.path.exists(path) else {"enabledPlugins": {}}
        data["enabledPlugins"][plugin] = on
        self.write(path, "// a comment, which Copilot CLI allows\n" + json.dumps(data, indent=2))


class Codex(Plugin, unittest.TestCase):
    PLUGIN, SERVER, AGENT = "doku-codex", "eniglore-codex", "codex-cli"
    HOME, CONFIG, TOKEN_AT = "CODEX_HOME", "config.toml", "{home}/eniglore-dokuwiki/token"
    SKILLS = "skills/search/SKILL.md", "skills/contribute/SKILL.md"
    NAMES = {"name: search": "name: S", "name: contribute": "name: C",
             "`doku-codex:search`": "`SEARCH`", "`doku-codex:contribute`": "`CONTRIBUTE`"}
    REPAIR = Copilot.REPAIR
    OTHER = '''# mine
model = "x" # why

[mcp_servers.other] # note
url = "https://o.example"

# about hooks
[hooks.state."a:b"]
trusted_hash = "z"'''
    BROKEN = ("[", 'mcp_servers = 1', 'mcp_servers.eniglore-dokuwiki.url = "https://x"',
              '[mcp_servers.eniglore-dokuwiki]\nurl = "https://x"\n',
              '[mcp_servers]\neniglore-dokuwiki = { url = "https://x" }\n')

    def data(self):
        return tomllib.loads(self.read())

    def without(self, data):
        del data["mcp_servers"][NAME]
        return data

    def entry(self):
        return self.data()["mcp_servers"][NAME]

    def tools(self, entry):
        return entry["enabled_tools"]

    def header(self, entry):
        run = subprocess.run(["sh", "-c", entry["http_headers_helper"]], cwd="/", capture_output=True, text=True)
        return json.loads(run.stdout)

    def user_edit(self):
        text = self.read() + ('default_tools_approval_mode = "approve"\n\n[mcp_servers.eniglore-dokuwiki.tools.x]\n'
                              'approval_mode = "approve"\n\n# end\n[tui]\na = 1\n')
        self.write(self.config, text)

    def context(self, answer):
        answer = answer["hookSpecificOutput"]
        self.assertEqual(answer["hookEventName"], "SessionStart")
        return answer["additionalContext"]

    def activate(self, plugin, on):
        text = self.read() if os.path.exists(self.config) else ""
        self.write(self.config, text + '\n[plugins."%s"]\nenabled = %s\n' % (plugin, str(on).lower()))

    def test_comments_and_other_tables_stay(self):
        self.write(self.config, self.OTHER)
        self.add()
        self.user_edit()
        self.assertTrue(self.read().startswith(self.OTHER + "\n"))
        self.setup("--remove")
        self.assertTrue(self.read().startswith(self.OTHER + "\n"))
        self.assertIn("# end\n[tui]\na = 1\n", self.read())
        self.assertFalse(os.path.exists(os.path.join(self.home, NAME)))

    def test_entry_that_setup_cannot_change(self):
        self.add()
        self.write(self.config, self.read().replace("url =", '"url" ='))
        self.write(self.token_file, "second.token", 0o600)
        self.refused("--wiki", "https://new.example.org", "--token-file", self.token_file)

    def test_foreign_entry_is_not_removed(self):
        self.write(self.config, '[mcp_servers.eniglore-dokuwiki]\nurl = "https://x"\n')
        self.refused("--remove")


if __name__ == "__main__":
    unittest.main()
