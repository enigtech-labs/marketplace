# Moving to the eniglore-claude plugin

## From ragbit-claude

`eniglore-claude` replaces `ragbit-claude`. Claude Code treats it as a different
plugin, so its settings and secret do not move by themselves. Have the client
secret ready; uninstalling the old plugin deletes its stored copy.

```sh
claude plugin install eniglore-claude@<marketplace>
claude plugin uninstall ragbit-claude@<marketplace>     # also deletes its stored secret
```

Set the server and the secret ([README.md](README.md#settings)) and restart
Claude Code. While both plugins are active, every session shows a notice.

| | Before | Now |
|---|---|---|
| MCP server | `plugin:ragbit-claude:ragbitd` | `plugin:eniglore-claude:eniglore-server` |
| Tools | `mcp__plugin_ragbit-claude_ragbitd__knowledge_*` | `mcp__plugin_eniglore-claude_eniglore-server__knowledge_*` |
| Skills | `/ragbit-claude:search`, `:contribute`, `:folder-sync` | `/eniglore-claude:search`, `:contribute`, `:folder-sync` |

Change permission rules, instructions and agent definitions of your own that
name the old tools or skills. Notes, roles, page ids and synced folders stay as
they are. This marketplace does not have the old plugin.

## From ragbit-client

`ragbit-client` set Claude Code up by editing two files. The `ragbit`
plugin does the same job from inside Claude Code, so the old settings must
go first; otherwise Claude Code gets two notebook servers and two copies of
the policy. The plugin warns at session start while any leftover is found,
but it never edits these files itself.

Where the files are:

| File | Linux and macOS | Windows |
|---|---|---|
| Claude Code settings | `~/.claude.json` | `%USERPROFILE%\.claude.json` |
| Global instructions | `~/.claude/CLAUDE.md` | `%USERPROFILE%\.claude\CLAUDE.md` |

If you set `CLAUDE_CONFIG_DIR`, both files are in that folder instead:
`$CLAUDE_CONFIG_DIR/.claude.json` and `$CLAUDE_CONFIG_DIR/CLAUDE.md`.

## 1. Remove the ragbit-client program

- **Linux:** `sudo apt remove ragbit-client`
- **macOS:** there is no package; delete the copy of `ragbit-client` you
  ran, if you kept one.
- **Windows:** delete the folder `%LOCALAPPDATA%\Programs\ragbit-client`.

Removing the program does not touch your Claude Code files; steps 2 and 3
do that.

## 2. Remove the `ragbit` server from `.claude.json`

Quit Claude Code first. Then, on any system:

```sh
claude mcp remove ragbit -s user
```

Or edit `.claude.json` by hand and delete the `"ragbit": { ... }` entry
under `mcpServers` (it holds the `X-Ragbit-Secret` header). Keep the file
valid JSON.

## 3. Remove the policy block from `CLAUDE.md`

Open `CLAUDE.md` and delete everything from the begin marker to the end
marker, both lines included. The begin marker is one of:

```text
<!-- ragbit:begin (managed by ragbit-client setup; edits inside are replaced) -->
<!-- ragbit:begin (managed by ragbit/client/setup-claude.sh; edits inside are replaced) -->
<!-- ragbit:begin (managed by service/rag/client/setup-claude.sh; edits inside are replaced) -->
```

and the end marker is:

```text
<!-- ragbit:end -->
```

Leave the rest of the file alone.

## 4. Install the plugin

Install from the `enigtech` marketplace:

```sh
claude plugin marketplace add enigtech-labs/marketplace
claude plugin install eniglore-claude@enigtech
```

The plugin's id is `eniglore-claude@<marketplace>`; `claude plugin list` shows it.
Then set the server and the secret (both required; there is no default) as described
in [README.md](README.md#settings), and restart Claude Code. The next session
should start without the leftover warning, and `/mcp` should show
`plugin:eniglore-claude:eniglore-server` connected.

## Things that change

- **Tool names.** The tools were `mcp__ragbit__knowledge_*`; they are now
  `mcp__plugin_eniglore-claude_eniglore-server__knowledge_*`. Update any instructions,
  permission rules or agent definitions of your own that name the old tools.
- **Notes can be updated.** EnigLore Server notes are wiki pages: a note is updated
  in place (with `baseRevision`) instead of adding a correcting record.
- **The secret** is now kept in Claude Code's credential store, not in plain
  text in `.claude.json`. Uninstalling the plugin deletes the stored secret.

## Going back

`claude plugin uninstall eniglore-claude@<marketplace>`, then install
`ragbit-client` again and run its setup.

## GitHub Copilot CLI

This plugin is for Claude Code. Copilot CLI has its own plugin,
`eniglore-copilot`, with its own migration guide. If you still use
`ragbit-client` for Copilot CLI, remove only the Claude Code parts here
(steps 2 and 3) and do step 1 only after Copilot has moved too.

## From the `ragbit` plugin (before 0.3.0)

Same steps as from `ragbit-claude`, with `claude plugin uninstall ragbit@<marketplace>`.
