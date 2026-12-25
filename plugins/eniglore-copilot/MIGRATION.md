# Moving to the eniglore-copilot plugin

## From ragbit-copilot

`eniglore-copilot` replaces `ragbit-copilot`. Copilot CLI treats it as a
different plugin, with its own server entry in `mcp-config.json`.

```sh
copilot plugin install eniglore-copilot@enigtech
sh <plugin folder>/bin/setup.sh --server HOST/PATH      # the same secret as before
copilot mcp remove ragbitd
copilot plugin uninstall ragbit-copilot@enigtech
```

Restart Copilot CLI. Until the old plugin and its server are gone, every session
shows a notice. The server is now `eniglore-server`, not `ragbitd`, and the
skills are `eniglore-search`, `eniglore-contribute` and `eniglore-folder-sync`:
change tool allow-lists and instructions of your own. Notes and roles stay as
they are. To go back, do the same in the other direction.

## From ragbit-client

`ragbit-client setup --copilot` added a server named `ragbit` to Copilot
CLI's `mcp-config.json` (`$COPILOT_HOME`, by default `~/.copilot`). The
`eniglore-copilot` plugin uses a server named `eniglore-server` instead, written by
its own setup command, and adds the notebook policy and skills that
`ragbit-client` never gave Copilot. While both servers are present, Copilot
sees two sets of notebook tools, so remove the old one.

## 1. Remove the ragbit-client program

Do this only when Claude Code no longer uses it either (see the
`eniglore-claude` migration guide).

- **Linux:** `sudo apt remove ragbit-client`
- **macOS:** there is no package; delete the copy of `ragbit-client` you
  installed.
- **Windows:** delete the folder `%LOCALAPPDATA%\Programs\ragbit-client`.

## 2. Remove the `ragbit` server from Copilot CLI

```sh
copilot mcp remove ragbit
```

Or edit `mcp-config.json` by hand and delete the `"ragbit": { ... }` entry
under `mcpServers`.

## 3. Install the plugin and run its setup

```sh
copilot plugin marketplace add enigtech-labs/marketplace
copilot plugin install eniglore-copilot@enigtech
sh <plugin folder>/bin/setup.sh --server HOST/PATH   # Linux, macOS
```

On Windows run `powershell -ExecutionPolicy Bypass -File <plugin
folder>\bin\setup.ps1 -Server HOST/PATH`. `HOST/PATH` is your EnigLore Server
server without `https://`; there is no default. The first session after installing prints the exact
path of the setup command. Restart Copilot CLI; the next session should
start without notices.

## Things that change

- **Server name.** `ragbit` becomes `eniglore-server`, so the tools are the
  `eniglore-server` server's `knowledge_*` tools. Update any instructions or tool
  allow-lists of your own that name the old server.
- **Role.** Notes are written with role `copilot-cli`.
- **Notes can be updated.** EnigLore Server notes are wiki pages: a note is updated
  in place (with `baseRevision`) instead of adding a correcting record.

## Going back

Run `setup.sh --remove` (Windows: `setup.ps1 -Remove`), then
`copilot plugin uninstall eniglore-copilot`, then install `ragbit-client`
again and run `ragbit-client setup --copilot`.
