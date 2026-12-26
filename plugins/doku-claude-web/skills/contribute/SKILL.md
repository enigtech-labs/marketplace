---
name: contribute
description: Save or update a note in the user's DokuWiki notebook (EnigLore for DokuWiki) when a task produced something worth keeping, such as a root cause, a working procedure, a decision or a pitfall, or when the user asks to write something to the wiki notebook.
---

# Write a note to the wiki notebook

Use only these tools of the MCP server `eniglore-dokuwiki`: `plugin_eniglore_search`,
`plugin_eniglore_get` and `plugin_eniglore_contribute`.

1. **Search first**, and read close hits. Do not write what a note already says.
2. **To change a note**, take its full text from `plugin_eniglore_get`, improve it, and send
   the whole new text with the same `idempotencyKey` and the note's `revision` as
   `baseRevision`. The key is the `identity` without the first part and with `/` for `:`,
   so `rag:claude-web:backup` has the key `claude-web/backup`.
3. **For a new note**, leave `baseRevision` out and send:
   - `idempotencyKey`: `claude-web/<topic>`, only `a-z 0-9 - _ .` and `/` between parts;
   - `title`: short and specific;
   - `content`: Markdown without the title. It must be clear months later without this
     conversation: what, why, how to apply. Date facts that can change, and say what was
     verified and what is assumed;
   - `sourceReference`: a path, commit or address, if there is one.
4. **Check `outcome`.** Only `created` and `updated` mean that the note was saved.
   `duplicate_ignored`: it already has this text. `conflict`: read the note again, merge
   your change and retry once; if it fails again, tell the user. `forbidden`: this wiki
   user may not write there; tell the user. Any other outcome: not saved; tell the user.
5. **Name the note** (`identity` and title) in your final reply.

Never write passwords, tokens, private keys, or other people's personal data.
If the wiki refuses the call as not authorized, tell the user that the token in the
connector `eniglore-dokuwiki` may be wrong or no longer valid; to change it, they remove
the connector and add it again. If the tools are missing or fail, say so briefly and
continue.
