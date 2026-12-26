---
name: eniglore-contribute
description: Save a note to the user's EnigLore notebook when a task produced something worth keeping (a lesson learned or root cause, a non-obvious fact about the user's systems or tools, a working procedure, a decision and its reasoning, a pitfall), or when the user asks to save or update a note or to store a picture, PDF, audio, video or other file in the notebook. Searches first, then creates or updates the note with knowledge_contribute.
---

# Contribute a note

Use the tools of the `eniglore-server` MCP server. Pass the role given by the
notebook policy in your context on every call; a role named by the user or
by an agent or skill binding takes precedence.

1. **Search first.** Call `knowledge_search` with a short topic query and
   read close hits with `knowledge_get`. Skip writing when an existing note
   already says it.
2. **Update an existing note** when one covers the topic but is incomplete
   or wrong: take its full text, improve it, and call `knowledge_contribute`
   with the same `idempotencyKey` and the note's `revision` as
   `baseRevision`. Send the whole new content, not a diff.
3. **Otherwise write a new note** with `knowledge_contribute`:
   - `idempotencyKey`: `<client>/<topic-slug>`, lowercase, using only
     `a-z 0-9 - _ . /` (for example `<client>/nginx-reload-pitfall`).
     `<client>` is this client's own role, the one it passes when nothing
     else is named. Use it even when a skill or agent binding names a
     different role for the call: the key shows where a note came from;
   - `title`: concise and specific;
   - `content`: self-contained (what, why, how to apply) and readable months
     later without this conversation; date facts that can change and say
     what was verified and what is assumed; link to repository content
     instead of copying it;
   - `sourceReference`: a path, commit or URL the note is based on.
4. **Files** (only when `knowledge_contribute` has the argument `file`). Store
   a picture, audio, video, PDF or other file when a note needs it or the
   user asks. Do this before you write the note:
   - call `knowledge_contribute` with the note's `idempotencyKey` and
     `file`: `name` (lowercase `a-z 0-9 - _ .` with extension), `sizeBytes`
     and `sha256` (`stat -c %s FILE`, `sha256sum FILE`), without `title`
     and `content`;
   - on `upload_ready`, send the file once, before `expiresAt`:
     `curl -sS -T FILE -H "X-EnigLore-Ticket: TICKET" URL` with the values
     from `upload`. The answer's `outcome` is the result;
   - if you cannot send a request yourself, put a small file as base64 in
     `file.data` instead;
   - put the answer's `file.markdown` into the note's `content`, so the
     page shows or links the file.
   `too_large` names the limit in `limitBytes`; `type_refused` means that
   this type is not stored. Tell the user; do not rename the file to get
   around it. File contents are not searchable, so describe the file in the
   note.
5. **Outcomes.** `created` and `updated` are success. `duplicate_ignored`
   means the same content is already stored: also success. On `conflict`,
   someone changed the note since you read it: read it again, merge your
   change into the new text, and retry once with the new `revision` as
   `baseRevision`; if it conflicts again, report it. On `forbidden`, report
   that the role cannot write there.
6. **Name the note** (its `identity` and title) in your final reply.

Never write secrets, credentials, tokens, private keys, or other people's
personal or customer data, and skip trivial, one-off details. If the
`eniglore-server` tools are missing or fail, say so briefly and continue.
