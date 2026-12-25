---
name: eniglore-folder-sync
description: Mirror a local folder of Markdown and text files (.md, .markdown, .txt) into the user's EnigLore wiki below rag:doc:, so agents can search it. New files become pages, changed files update their pages, removed files have their pages deleted. Use when the user asks to sync, upload, publish or mirror a documents folder to EnigLore Server. Always shows a dry run first and applies only after the user says yes.
---

# Sync a folder into EnigLore Server

The script `scripts/eniglore-folder-sync.py` is in this skill's folder (the
folder that holds this SKILL.md). Run it with `python3` (on Windows
`py -3`). It talks to EnigLore Server on its own, with the same secret and server
this agent's EnigLore Server tools use (`--agent copilot-cli`), so it needs no setup of its
own and does not need the notebook tools of this session.

1. **Folder and target.** You need the folder and a target namespace below
   `rag:doc:`, for example `rag:doc:myproject` (up to 6 parts of
   `a-z 0-9 . _ -`, each starting and ending with a letter or digit). If the
   user named no target, propose `rag:doc:<folder name in lowercase, other
   characters as _>` and ask them to confirm it. The target decides which
   pages a sync may delete, so never guess it silently.
2. **Dry run.** Run
   `python3 <this skill's folder>/scripts/eniglore-folder-sync.py <folder> --target <target> --agent copilot-cli --dry-run`.
   Add `--exclude <glob>` for anything the user wants left out (matched
   against the relative path and each path part).
3. **Show the plan** to the user: the counts (create, update, overwrite,
   unchanged, refused, delete), the pages that would be deleted, the guard
   verdict, refused and skipped files with their reasons, and how many
   requests an apply would send. `overwrite` means the page was edited in the
   wiki; the sync puts the file's text back. Skipped files (secret-looking,
   not text, too large) are never sent and their existing pages are kept.
   Files over 128 KiB are listed as split into parts: each is stored as an
   index page plus pages `<name>/part-01`, `part-02`, ... cut at headings.
   If nothing would change, say so and stop.
4. **Ask** the user whether to apply. Only after a clear yes, run the same
   command without `--dry-run`. If the guard is `refused` (many deletions,
   or an empty folder), say how many pages would be deleted and add
   `--force` only if the user then explicitly asks for it.
5. **Report** the result: the counts, deleted pages, refused and skipped
   files. Exit status: 0 done; 1 server or network failure (running the
   same command again completes an interrupted sync); 2 usage or setup
   problem, nothing sent; 3 guard refused, nothing written.

**Setup for this agent.** With `--agent copilot-cli` the script uses the
same secret and server as this agent's `eniglore-server` MCP server, from
Copilot CLI's `mcp-config.json`, which must be readable only by the user
(`chmod 600`). Exit 2 saying there is no client secret means that entry is
missing: tell the user to run the plugin's setup command
(`bin/setup.sh --server HOST/PATH`, on Windows `bin/setup.ps1 -Server HOST/PATH`),
which asks for the secret itself.

**Other secret sources (exit 2).** `--secret-file` or `RAGBIT_SECRET_FILE`
come before the agent's secret, and `~/.config/ragbitd/client-secret`
(`chmod 600 ~/.config/ragbitd/client-secret`) after it; the server likewise
from `--url` or `RAGBIT_URL`, else the agent's, else the first line of
`~/.config/ragbitd/client-url`. These are for runs outside this agent, such
as cron. Never ask for the secret in the chat, and never read, print or copy
the secret file or the agent's settings.
The secret must belong to a binding with the folder-sync capability on the
server; exit 1 with a message about it means the administrator must add it.

Never paste the folder's file contents into the chat for this skill; the
script prints only paths, counts and reasons.
