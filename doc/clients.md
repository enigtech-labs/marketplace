# What each client reads

| Client | List of plugins | Manifest in the plugin |
|---|---|---|
| Claude Code | `.claude-plugin/marketplace.json` | `.claude-plugin/plugin.json` |
| GitHub Copilot CLI | `.github/plugin/marketplace.json`, before the one of Claude Code | `plugin.json` |
| OpenAI Codex | `.agents/plugins/marketplace.json`; if it exists, the one of Claude Code is ignored | `plugin.json` |
| ChatGPT | None. The plugins are added by hand | `plugin.json` |

So each client is offered only the plugins made for it.

- **Codex** runs the hook of a plugin only after you trust it (`/hooks`), and again after each update.
- **Copilot CLI and Codex** have no secure plugin settings. A setup command writes the server into
  the client's own configuration.
- **ChatGPT** marks a plugin that declares a server as desktop only. The web plugin therefore holds
  only skills. ChatGPT on the desktop may read the list of Codex; that is not tested.

Checked in December 2026 with Codex CLI 0.179.0. Sources:

- [Claude Code: marketplace reference](https://code.claude.com/docs/en/plugins/marketplace-reference)
- [GitHub Copilot: plugin marketplaces](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/create-and-share-plugin-marketplaces)
- [OpenAI: plugin packaging and marketplaces](https://developers.openai.com/plugins/build/plugins)
