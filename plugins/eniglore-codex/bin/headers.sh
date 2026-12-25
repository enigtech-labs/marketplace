#!/bin/sh
# eniglore-codex: Codex CLI's http_headers_helper for the eniglore-server MCP server.
#
# setup.sh copies this script to $CODEX_HOME/eniglore-server/headers.sh, next to the
# secret file it reads. Codex runs it when it connects and sends the JSON
# object it prints as HTTP headers. It never writes anything.
dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd) || exit 1
exec python3 -c 'import json, sys
with open(sys.argv[1], encoding="utf-8") as f:
    print(json.dumps({"X-Ragbit-Secret": f.read().strip()}))' "$dir/secret"
