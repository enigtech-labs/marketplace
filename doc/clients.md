# What each client reads

| Client | List of plugins | Manifest in the plugin |
|---|---|---|
| Claude Code | `.claude-plugin/marketplace.json` | `.claude-plugin/plugin.json` |
| Claude in a browser | `.claude-plugin/marketplace.json`, the same list as Claude Code | `.claude-plugin/plugin.json` |
| GitHub Copilot CLI | `.github/plugin/marketplace.json`, before the one of Claude Code | `plugin.json` |
| OpenAI Codex | `.agents/plugins/marketplace.json`; if it exists, the one of Claude Code is ignored | `plugin.json` |
| ChatGPT | None. The plugins are added by hand | `plugin.json` |
| Cursor | `.cursor-plugin/marketplace.json`, for team marketplaces. Others copy the folder | `.cursor-plugin/plugin.json` |
| Google Antigravity | None. Installed from a folder | `plugin.json`, with the schema of Antigravity |
| Qwen Code | None of its own; it would read the one of Claude Code. Installed from a folder | `qwen-extension.json` |

So each client is offered only the plugins made for it, except that Claude Code and Claude in a
browser see each other's.

- **Codex** runs the hook of a plugin only after you trust it (`/hooks`), and again after each update.
- **Copilot CLI and Codex** have no secure plugin settings. A setup command writes the server into
  the client's own configuration.
- **ChatGPT** marks a plugin that declares a server as desktop only. The web plugin therefore holds
  only skills. ChatGPT on the desktop may read the list of Codex; that is not tested.
- **Claude in a browser** ignores a server whose address comes from the plugin's settings, and ignores
  hooks. The user therefore adds the wiki as a custom connector, and the policy is a skill.
- **Cursor, Antigravity and Qwen Code** load a rule or context file in every session, so their
  plugins have no session hook.
- **Qwen Code** 0.31.1 puts an extension's `settings` into a remote server only when the extension is
  installed for one project. The plugin therefore uses variables from `~/.qwen/.env`.
- **Cursor** lets only team administrators set a plugin's variables. The plugin therefore leaves the
  server to the user's own `mcp.json`.

Checked in December 2026 with Codex CLI 0.179.0 and Qwen Code 0.31.1. Antigravity, Cursor and Claude in a
browser: from the
documentation only. Sources:

- [Claude Code: marketplace reference](https://code.claude.com/docs/en/plugins/marketplace-reference)
- [Claude: plugin feature support across platforms](https://claude.com/docs/plugins/platform-support)
- [GitHub Copilot: plugin marketplaces](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/create-and-share-plugin-marketplaces)
- [OpenAI: plugin packaging and marketplaces](https://developers.openai.com/plugins/build/plugins)
- [Cursor: plugins reference](https://cursor.com/docs/reference/plugins)
- [Google Antigravity: build plugins](https://antigravity.google/docs/build-plugins)
- [Qwen Code: extensions](https://qwenlm.github.io/qwen-code-docs/en/users/extension/introduction/)
