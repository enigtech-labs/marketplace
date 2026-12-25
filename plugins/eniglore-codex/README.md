# eniglore-codex

Connects **OpenAI Codex CLI** to **EnigLore Server** (formerly RagbitD), a personal knowledge notebook
served over MCP:

- a setup command that adds the `eniglore-server` MCP server (tools
  `knowledge_search`, `knowledge_get`, `knowledge_contribute`) to your own
  Codex `config.toml`;
- the skills `eniglore-codex:search` and `eniglore-codex:contribute`;
- a SessionStart hook that gives every session the notebook policy (search
  before non-trivial work, write useful notes automatically, never write
  secrets), with role `codex-cli`.

## Requirements

- Codex CLI 0.179.0 or later (`codex --version`).
- `python3` 3.11 or later (setup uses `tomllib`), `sh`, `grep`, `awk`.
- Linux or macOS. Windows is not supported yet.
- An EnigLore Server client secret for **your own CLI binding**, `<person>-cli`
  (for example `sam-cli`). Ask the EnigLore Server administrator.
  Use that binding, not `full`: `full` is not meant for agent clients.

## Install

```sh
codex plugin marketplace add enigtech-labs/marketplace
codex plugin add eniglore-codex@enigtech
```

Codex prints the installed plugin root, for example
`~/.codex/plugins/cache/enigtech/eniglore-codex/1.0.2`. Run its setup with
your EnigLore Server (host and path, without `https://`):

```sh
sh ~/.codex/plugins/cache/enigtech/eniglore-codex/1.0.2/bin/setup.sh --server HOST/PATH
# or, without a prompt:
sh .../bin/setup.sh --server HOST/PATH --secret-file ~/ragbit-secret.txt   # chmod 600 first
```

Setup asks for the secret with a hidden prompt (or reads `--secret-file`,
which must have no group or other access). It never takes the secret as an
argument or from the environment and never prints it. It writes:

| Path (under `$CODEX_HOME`, default `~/.codex`) | Mode | What |
|---|---|---|
| `eniglore-server/secret` | 0600 | the secret |
| `eniglore-server/headers.sh` | 0700 | prints the `X-Ragbit-Secret` header from that file |
| `config.toml` | 0600 | an `[mcp_servers.eniglore-server]` table with `url` and `http_headers_helper`, marked by a `# eniglore-codex: managed …` comment line above it |

`--server HOST[:PORT]/PATH` is required; there is no default server. Running
setup again changes only the table's `url` and `http_headers_helper` lines.
Other keys in that table, and everything else in `config.toml` (including
what Codex writes there, such as hook trust), are kept. Keep the marker
comment line directly above the table header.

**Trust the hook.** Codex runs a plugin hook only after you trust it.
Start `codex`, open `/hooks` and trust the `eniglore-codex` SessionStart hook.
The trust is tied to the installed version's folder, so Codex shows the
hook as modified after every update, and you trust it again then. Until
you do, the skills and tools work, but sessions do not get the notebook
policy.

**Tool approval.** Codex asks before each MCP tool call by default. To
allow the notebook tools without asking, add to `config.toml` (setup does
not do this for you):

```toml
[mcp_servers.eniglore-server]
default_tools_approval_mode = "approve"
```

Add that line to the existing `[mcp_servers.eniglore-server]` table; setup keeps it
when you run it again. `codex exec` cannot ask, so without it
non-interactive runs cannot use the tools.

## Update

```sh
codex plugin marketplace upgrade enigtech
codex plugin add eniglore-codex@enigtech
```

A new version is not picked up until you run `codex plugin add` again.
After every update, open `/hooks` and trust the hook again (it shows as
modified). The connection and secret stay as they are.

## Moving from ragbit-codex

`eniglore-codex` replaces `ragbit-codex`. Codex treats it as a different plugin
with its own server entry and secret file.

1. Run the old plugin's setup to remove its entry and secret:
   `sh ~/.codex/plugins/cache/enigtech/ragbit-codex/<version>/bin/setup.sh --remove`
2. `codex plugin remove ragbit-codex@enigtech`
3. Install `eniglore-codex` as above, run its setup with the same secret, and
   trust its hook.

The server is now `eniglore-server`, not `ragbitd`: a tool approval you set in
`[mcp_servers.ragbitd]` goes into `[mcp_servers.eniglore-server]`. Until the old
plugin and its entry are gone, every session shows a notice. To go back, do the
same in the other direction. Notes and roles do not change.

## Uninstall

```sh
sh ~/.codex/plugins/cache/enigtech/eniglore-codex/<version>/bin/setup.sh --remove
codex plugin remove eniglore-codex@enigtech
```

`--remove` deletes the `[mcp_servers.eniglore-server]` table (with any keys you
added to it), its marker line and `$CODEX_HOME/eniglore-server/` (the secret is
overwritten first). Nothing else in `config.toml` changes.

## Warnings and leftovers

Setup warns, naming only the entry, and changes nothing else when it finds:

- another `[mcp_servers.<name>]` that points at a Ragbit or EnigLore Server host,
  for example one written by hand before this plugin. Remove it, or you get
  two sets of notebook tools;
- an `AGENTS.md` or `AGENTS.override.md` in `$CODEX_HOME` that mentions the
  notebook. The hook now gives the policy, so remove that text.

Setup refuses (exit 2, nothing changed) to replace an `eniglore-server` entry it did
not write, unless you pass `--force`. An `eniglore-server` entry written as an inline
table or as dotted keys must be edited by hand.

## ChatGPT login and the ChatGPT connector

If you log in to Codex with ChatGPT, Codex also shows the apps and
connectors of your ChatGPT account (feature `apps`). If you have connected
EnigLore Server in ChatGPT, its tools appear as `codex_apps` tools too, possibly on
another server and with another account (`<person>.gpt`). To use only this
plugin in Codex, turn the feature off in `config.toml`:

```toml
[features]
apps = false
```

or disconnect the connector in ChatGPT. Setup does not change this.

## Privacy

Notes the model reads are sent to OpenAI as part of the conversation. Write
no secrets or other people's personal data into the notebook.

## License

MIT, see [LICENSE](LICENSE).
