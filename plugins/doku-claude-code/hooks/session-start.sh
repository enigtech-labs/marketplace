#!/bin/sh
# doku-claude-code plugin: SessionStart hook.   Usage: session-start.sh WIKI_ADDRESS
#
# Prints the notebook policy, which Claude Code adds to the session. When the plugin
# eniglore-claude is active, it prints one sentence instead, so that a session has one
# default notebook. It only reads files, uses no network and always exits 0.

here=$(CDPATH='' cd -- "$(dirname -- "$0")" 2>/dev/null && pwd) || exit 0

# The first settings file that names the plugin decides: local, project, user.
other=
for file in "${CLAUDE_PROJECT_DIR:-.}/.claude/settings.local.json" \
  "${CLAUDE_PROJECT_DIR:-.}/.claude/settings.json" \
  "${CLAUDE_CONFIG_DIR:-${HOME-}/.claude}/settings.json"; do
  found=$(tr '\n' ' ' 2>/dev/null <"$file" |
    grep -Eo '"eniglore-claude@[A-Za-z0-9._-]+"[[:space:]]*:[[:space:]]*(true|false)') || continue
  case $found in *true*) other=1 ;; esac
  break
done 2>/dev/null

if [ -n "$other" ]; then
  echo "The plugin doku-claude-code also connects a DokuWiki notebook (MCP server eniglore-dokuwiki). It is not the default notebook: use it only when the user asks for the wiki or calls a doku-claude-code skill."
else
  cat "$here/../policy/notebook-policy.md" 2>/dev/null
fi

# The address is not repeated here: a wrong one could contain a password.
wiki=${1-}
if [ "$(printf '%s\n' "$wiki" | wc -l)" -ne 1 ] || ! printf '%s\n' "$wiki" | grep -Eq '^(https://[A-Za-z0-9.-]+|http://(localhost|127\.0\.0\.1|\[::1\]))(:[0-9]{1,5})?(/[A-Za-z0-9._~%-]+)*$' ||
  printf '%s\n' "$wiki" | grep -q '\.php$'; then
  echo
  echo "Tell the user at the start of your first reply: the wiki address in the settings of the plugin doku-claude-code is not valid. It must start with https:// and have no slash, page or .php file at the end, for example https://wiki.example.org. Change it with /plugin configure doku-claude-code. Without https:// the wiki token can be read on the network."
fi
exit 0
