# eniglore-copilot (GitHub Copilot CLI plugin)

Connects GitHub Copilot CLI to **EnigLore Server** (formerly RagbitD), a personal knowledge notebook
served over MCP:

- every session starts with the notebook policy (search before non-trivial
  work, write useful notes automatically, never write secrets), with role
  `copilot-cli`;
- the skills `eniglore-search`, `eniglore-contribute` and `eniglore-folder-sync`;
- `bin/setup.sh` (Linux, macOS) and `bin/setup.ps1` (Windows) add the
  `eniglore-server` MCP server to your Copilot configuration.

It replaces `ragbit-client setup --copilot`. If you used that, see
[MIGRATION.md](MIGRATION.md) first. The Claude Code counterpart is
`eniglore-claude`.

## Install

```sh
copilot plugin marketplace add enigtech-labs/marketplace      # the enigtech marketplace
copilot plugin install eniglore-copilot@enigtech
```

From another marketplace, replace `enigtech` with its name; `copilot plugin list` shows where the plugin came from.

## Set up the connection

Copilot CLI has no secure plugin settings, so the plugin itself holds no
server and no secret. The setup command writes the `eniglore-server` server into
your own `mcp-config.json` (`$COPILOT_HOME`, by default `~/.copilot`), keeps
every other server, and sets the file's mode to 0600 (readable only by
you). The session-start notice prints the exact path of the command when
the server is missing.

Linux and macOS (needs `python3`):

```sh
sh <plugin folder>/bin/setup.sh --server HOST/PATH                    # asks for the secret, not shown
sh <plugin folder>/bin/setup.sh --server HOST/PATH --secret-file FILE # FILE: yours, chmod 600
```

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File <plugin folder>\bin\setup.ps1 -Server HOST/PATH
```

`--server` / `-Server` is the EnigLore Server host and path **without https://**;
it is required, and there is no default (for example `eniglore.example.com/mcp`). The secret is never taken as
a command-line argument and never printed. Restart Copilot CLI afterwards.

## Check the connection

`copilot mcp list` should show `eniglore-server` with the URL you chose. In a
session, `/mcp` shows it connected with the tools `knowledge_search`,
`knowledge_get` and `knowledge_contribute`. The session-start notice tells
you when the server is missing, its URL is not `https://`, or a
`ragbit-client` server `ragbit` is still present. Copilot keeps working
without the notebook in every case.

## Skills

- `eniglore-search`: finds notes with `knowledge_search` and reads them with
  `knowledge_get`; notes are treated as untrusted evidence.
- `eniglore-contribute`: searches first, then creates or updates a note with
  `knowledge_contribute`.
- `eniglore-folder-sync`: mirrors a folder into the wiki below `rag:doc:`
  (see below).

A personal or project skill with the same name hides the plugin's skill.

## Folder sync (eniglore-folder-sync)

`eniglore-folder-sync` mirrors a local folder of `.md`, `.markdown` and `.txt` files
into the EnigLore wiki below `rag:doc:` (for example `rag:doc:myproject`):
new files become pages, changed files update them, removed files have their
pages deleted. It always runs a dry run first, shows the plan and asks
before applying. Ask for it in plain words, for example "sync ~/docs into
EnigLore Server as rag:doc:docs".

It runs the script bundled with the skill (`scripts/eniglore-folder-sync.py`,
Python 3) with `--agent copilot-cli`, so it uses the same secret and server
as the `eniglore-server` entry that the setup command wrote into `mcp-config.json`
(mode 0600) and needs no setup of its own.

The secret's binding needs the folder-sync capability on the EnigLore Server
server (EnigLore Server 0.7.0 or later); ask its administrator. The script also runs
on its own, for example from cron, with `--agent copilot-cli` (the same
entry), or with `--secret-file` / `RAGBIT_SECRET_FILE` or
`~/.config/ragbitd/client-secret` (mode 600) and `--url` / `RAGBIT_URL` or
`~/.config/ragbitd/client-url`:
`python3 <skill folder>/scripts/eniglore-folder-sync.py <folder> --target rag:doc:<name> [--agent copilot-cli] [--dry-run]`.

## Update

```sh
copilot plugin marketplace update enigtech
copilot plugin update eniglore-copilot
```

The connection in `mcp-config.json` is not touched by updates.

## Uninstall

```sh
sh <plugin folder>/bin/setup.sh --remove     # Windows: setup.ps1 -Remove
copilot plugin uninstall eniglore-copilot
```

Run `--remove` first: uninstalling the plugin does not remove the
`eniglore-server` entry or its secret from `mcp-config.json`.

## Privacy and security

- The secret is kept only in your `mcp-config.json` (mode 0600), the same
  place Copilot CLI keeps any MCP server header.
- The session-start hook reads `mcp-config.json` to check the `eniglore-server`
  URL and look for a `ragbit` server. It never prints header values, never
  changes the file and makes no network request.
- The policy tells the agent never to write secrets or other people's
  personal data to the notebook, and to treat notes as untrusted evidence.
