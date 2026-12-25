# eniglore-claude (Claude Code plugin)

Connects Claude Code to **EnigLore Server** (formerly RagbitD), a personal knowledge notebook served
over MCP. It registers the MCP server `eniglore-server`, adds the skills
`/eniglore-claude:search`, `/eniglore-claude:contribute` and `/eniglore-claude:folder-sync`,
and gives every session the notebook policy. Remove `ragbit-client` first: see [MIGRATION.md](MIGRATION.md).

## Your plugin id

Commands below use `eniglore-claude@<marketplace>`, where `<marketplace>` is the
marketplace you installed from, for example `eniglore-claude@enigtech`. `claude plugin list` shows the exact id.

## Settings

| Setting | What to enter | Default |
|---|---|---|
| `server` | The EnigLore Server host and path **without https://**, for example `eniglore.example.com/mcp`. The plugin always connects with `https://` | none (required) |
| `secret` | The client secret from your EnigLore Server administrator, sent as the `X-Ragbit-Secret` header | none (required) |

The secret is a sensitive setting: Claude Code keeps it in its credential
store, not in `settings.json` (the folder-sync skill reads a private copy, see
[Folder sync](#folder-sync-ragbit-claudefolder-sync)). Set it in Claude Code with
`/plugin configure eniglore-claude@<marketplace>`, or from a shell without putting it
in a command line or the shell history (bash or zsh):

```sh
read -rs RAGBIT_SECRET    # paste the secret, then press Enter
printf '{"secret": "%s"}\n' "$RAGBIT_SECRET" |
  claude plugin configure eniglore-claude@<marketplace> --values-stdin
unset RAGBIT_SECRET
```

Change `server` the same way (`{"server": "ragbit.example.com/mcp"}`).
Restart Claude Code after changing settings.

## Check the connection

Run `/mcp` (or `claude mcp list`): `plugin:eniglore-claude:eniglore-server` should be
connected with three tools.

- **Not listed at all:** the secret is not set yet; Claude Code loads the
  server only once every required setting has a value.
- **Shown as failed:** usually a wrong secret (EnigLore Server answers 401, and the
  message can read "Dynamic Client Registration rejected (HTTP 404)"), a
  wrong `server`, or EnigLore Server unreachable.

Claude Code keeps working without the notebook in every case. Updating the
plugin keeps the settings; uninstalling deletes them, including the secret.

## Folder sync (/eniglore-claude:folder-sync)

`/eniglore-claude:folder-sync` mirrors a local folder of `.md`, `.markdown` and `.txt` files
into the EnigLore wiki below `rag:doc:` (for example `rag:doc:myproject`):
new files become pages, changed files update them, removed files have their
pages deleted. It always runs a dry run first, shows the plan and asks
before applying. Ask for it in plain words, for example "sync ~/docs into
EnigLore Server as rag:doc:docs".

It runs the script bundled with the skill (`scripts/eniglore-folder-sync.py`,
Python 3) with `--agent claude-code`, so it uses the same secret and server
as this plugin and needs no setup of its own. Claude Code gives the plugin's
secret only to the plugin's hooks, so a second session-start hook,
`hooks/folder-sync-secret.sh`, keeps a copy of the secret and server in the
plugin's data folder (`~/.claude/plugins/data/eniglore-claude-<marketplace>/`
`client-secret` and `client-url`, mode 600 in a 700 folder), refreshed at
every session start and removed with the plugin. A changed secret is used
from the next session.

The secret's binding needs the folder-sync capability on the EnigLore Server
server (EnigLore Server 0.7.0 or later); ask its administrator. The script also runs
on its own, for example from cron, with `--agent claude-code` (the same
copy), or with `--secret-file` / `RAGBIT_SECRET_FILE` or
`~/.config/ragbitd/client-secret` (mode 600) and `--url` / `RAGBIT_URL` or
`~/.config/ragbitd/client-url`:
`python3 <skill folder>/scripts/eniglore-folder-sync.py <folder> --target rag:doc:<name> [--agent claude-code] [--dry-run]`.

## Licence

MIT; see [LICENSE](LICENSE).
