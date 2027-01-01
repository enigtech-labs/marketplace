# EnigTech AI Marketplace

Plugins that connect AI agents to servers you run yourself. The marketplace id is `enigtech`.

- **Knowledge notebook:** agents search it before they work and save useful notes. There are two
  notebooks, EnigLore Server and DokuWiki. Take the plugins for the one you have.
- **People Registry:** agents record how church members are related and keep their families.

**EnigLore Server** (formerly RagbitD), a notebook served over MCP:

| Plugin | Client | Guide |
|---|---|---|
| `eniglore-claude` | Claude Code | [README](plugins/eniglore-claude/README.md), [MIGRATION](plugins/eniglore-claude/MIGRATION.md) |
| `eniglore-copilot` | GitHub Copilot CLI | [README](plugins/eniglore-copilot/README.md), [MIGRATION](plugins/eniglore-copilot/MIGRATION.md) |
| `eniglore-codex` | OpenAI Codex CLI | [README](plugins/eniglore-codex/README.md) |
| `eniglore-chatgpt-web` | ChatGPT in a browser: skills only | [README](plugins/eniglore-chatgpt-web/README.md) |
| `eniglore-chatgpt-desktop` | ChatGPT desktop app: sign-in does not work yet | [README](plugins/eniglore-chatgpt-desktop/README.md) |

**DokuWiki** with the plugin [EnigLore for DokuWiki](https://github.com/enigtech-labs/dokuwiki-plugin-eniglore):

| Plugin | Client | Guide |
|---|---|---|
| `doku-claude-code` | Claude Code | [README](plugins/doku-claude-code/README.md) |
| `doku-copilot-cli` | GitHub Copilot CLI | [README](plugins/doku-copilot-cli/README.md) |
| `doku-codex` | OpenAI Codex | [README](plugins/doku-codex/README.md) |
| `doku-qwen` | Qwen Code: **partly tested** | [README](plugins/doku-qwen/README.md) |
| `doku-antigravity` | Google Antigravity: **not yet tested** | [README](plugins/doku-antigravity/README.md) |
| `doku-cursor` | Cursor: **not yet tested** | [README](plugins/doku-cursor/README.md) |
| `doku-claude-web` | Claude in a browser: **not yet tested** | [README](plugins/doku-claude-web/README.md) |
| `doku-chatgpt` | ChatGPT in a browser: **not yet usable**, needs a wiki with OAuth | [README](plugins/doku-chatgpt/README.md) |

**People Registry**, a WordPress plugin for church member data:

| Plugin | Client | Guide |
|---|---|---|
| `people-registry-claude-code` | Claude Code | [README](plugins/people-registry-claude-code/README.md) |

## Install

The examples are for EnigLore Server. Each client is offered only its own plugins. For a DokuWiki, replace `eniglore-` with `doku-`; for
Claude Code and Copilot CLI, the plugins are `doku-claude-code` and `doku-copilot-cli`.

Claude Code:

```sh
claude plugin marketplace add enigtech-labs/marketplace
claude plugin install eniglore-claude@enigtech
```

GitHub Copilot CLI:

```sh
copilot plugin marketplace add enigtech-labs/marketplace
copilot plugin install eniglore-copilot@enigtech
```

OpenAI Codex:

```sh
codex plugin marketplace add enigtech-labs/marketplace
codex plugin add eniglore-codex@enigtech
```

For Claude in a browser, ChatGPT, Qwen Code, Antigravity and Cursor, follow the plugin's guide. Then set your server and secret as the
guide of the plugin says. No plugin has a default server.

The plugins for EnigLore Server can also mirror a folder of Markdown and text files into the
wiki: `/eniglore-claude:folder-sync` in Claude Code, `eniglore-folder-sync` in Copilot CLI.

## Update and uninstall

```sh
claude plugin marketplace update enigtech
claude plugin update eniglore-claude@enigtech
claude plugin uninstall eniglore-claude@enigtech
```

The guides have the commands for the other clients.

## Privacy

A plugin connects only to the server you configure. What an agent reads there, notes or member
data, goes to the provider of its model. Skills and policies tell agents never to write secrets into notes; that
is an instruction, not a filter.

## Develop

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems as [SECURITY.md](SECURITY.md) says.

## License

MIT, see [LICENSE](LICENSE).
