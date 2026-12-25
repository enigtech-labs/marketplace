#!/bin/sh
# doku-codex: Codex runs this when it connects to the wiki. It prints the login header.
# setup.py puts it into Codex's settings folder, next to the token.
IFS= read -r token < "$(dirname -- "$0")/token" || exit 1
printf '{"Authorization": "Bearer %s"}\n' "$token"
