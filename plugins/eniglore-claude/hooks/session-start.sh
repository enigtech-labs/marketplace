#!/bin/sh
# eniglore-claude plugin: SessionStart hook.
#
# Usage: session-start.sh ROLE SERVER
#
# Prints one JSON object for Claude Code: the notebook policy as
# additionalContext, plus notices (shown to the user as systemMessage
# and repeated in the context) when the server setting is not valid or
# ragbit-client leftovers are found, or while the older plugin
# ragbit-claude is still active.
#
# It only reads files, writes nothing, makes no network request and
# always exits 0, so it can never block a session. POSIX sh, grep and
# awk only, so it also runs under Git Bash on Windows.

role=${1-}
server=${2-}

case $role in
  '' | *[!a-z0-9-]*) role=claude-code ;;
esac
[ "${#role}" -le 32 ] || role=claude-code

here=$(CDPATH='' cd -- "$(dirname -- "$0")" 2>/dev/null && pwd) || here=.
root=$(CDPATH='' cd -- "$here/.." 2>/dev/null && pwd) || root=$here/..
policy_file=$root/policy/notebook-policy.md

# The id the plugin was installed under. Claude Code records it
# in plugins/installed_plugins.json (read only here). A plugin from a
# local-path marketplace runs from its source folder, so the install path
# alone is not enough. Use the record when exactly one
# eniglore-claude@<marketplace> is installed; otherwise fall back to
# .../plugins/cache/<marketplace>/... (the old name ragbit@ does not count).
marketplace=
installed=${CLAUDE_CONFIG_DIR:-${HOME-}/.claude}/plugins/installed_plugins.json
ids=$(grep -Eo '"eniglore-claude@[A-Za-z0-9._-]+"' "$installed" 2>/dev/null | sort -u)
if [ -n "$ids" ] && [ "$(printf '%s\n' "$ids" | grep -c .)" -eq 1 ]; then
  marketplace=${ids#\"eniglore-claude@}
  marketplace=${marketplace%\"}
fi
plugin_dir=$(dirname -- "$root")
if [ -z "$marketplace" ] && [ "${plugin_dir##*/}" = eniglore-claude ]; then
  market_dir=$(dirname -- "$plugin_dir")
  case $(dirname -- "$market_dir") in
    */plugins/cache) marketplace=${market_dir##*/} ;;
  esac
fi
case $marketplace in
  '' | *[!A-Za-z0-9._-]*) marketplace= ;;
esac
[ "${#marketplace}" -le 64 ] || marketplace=
if [ -n "$marketplace" ]; then
  configure_hint="claude plugin configure eniglore-claude@$marketplace"
else
  configure_hint="claude plugin configure eniglore-claude@<marketplace>; find the id with claude plugin list"
fi

nl='
'
notices=
add_notice() {
  if [ -z "$notices" ]; then notices=$1; else notices=$notices$nl$1; fi
}

# Server setting: HOST[:PORT][/PATH], no scheme.
server_ok=1
case $server in
  '' | *://* | *[[:space:]]* | *@* | *[?#]*) server_ok=0 ;;
  *)
    printf '%s\n' "$server" |
      grep -Eq '^[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~%/-]*)?$' ||
      server_ok=0
    ;;
esac
if [ "$server_ok" -eq 0 ]; then
  case $server in
    *@*) shown='(hidden)' ;;
    *) shown=$server ;;
  esac
  add_notice "EnigLore Notebook: the server setting '$shown' is not valid. Enter the host and path without https://, for example eniglore.example.com/mcp ($configure_hint)."
else
  case $server in
    */*) ;;
    *) add_notice "EnigLore Notebook: the server setting has no path; EnigLore Server's endpoint usually ends in /mcp." ;;
  esac
fi

# ragbit-client leftovers. Read only; output discarded.
if [ -n "${CLAUDE_CONFIG_DIR-}" ]; then
  claude_json=$CLAUDE_CONFIG_DIR/.claude.json
  claude_md=$CLAUDE_CONFIG_DIR/CLAUDE.md
else
  claude_json=${HOME-}/.claude.json
  claude_md=${HOME-}/.claude/CLAUDE.md
fi
found=
if grep -Eq '"ragbit"[[:space:]]*:[[:space:]]*[{]' "$claude_json" 2>/dev/null ||
  grep -q 'X-Ragbit-Secret' "$claude_json" 2>/dev/null; then
  found=$claude_json
fi
if grep -q 'ragbit:begin' "$claude_md" 2>/dev/null; then
  if [ -n "$found" ]; then found="$found, $claude_md"; else found=$claude_md; fi
fi
if [ -n "$found" ]; then
  add_notice "EnigLore Notebook: settings from ragbit-client are still present ($found). Remove them as described in $root/MIGRATION.md to avoid duplicate tools and instructions."
fi

# The predecessor, ragbit-claude. Claude Code keeps
# the active plugins as "id": true in settings.json (read only here).
older=$(grep -Eo '"ragbit-claude@[A-Za-z0-9._-]+"[[:space:]]*:[[:space:]]*true' "${CLAUDE_CONFIG_DIR:-${HOME-}/.claude}/settings.json" 2>/dev/null | head -n 1 | cut -d '"' -f 2)
if [ -n "$older" ]; then
  add_notice "EnigLore Notebook: the older plugin $older is still active, which gives two sets of notebook tools and two policies. Remove it with claude plugin uninstall $older; see $root/MIGRATION.md."
fi

# Build the JSON. Values travel through the environment, not awk -v,
# so backslashes reach awk unchanged.
emit() {
  RB_ROLE=$role RB_POLICY=$policy_file RB_NOTICES=$1 LC_ALL=C awk '
    function esc(s,   out, i, n, c) {
      out = ""
      n = length(s)
      for (i = 1; i <= n; i++) {
        c = substr(s, i, 1)
        out = out ((c in map) ? map[c] : c)
      }
      return out
    }
    function fill(s, key, value,   out, p) {
      out = ""
      while ((p = index(s, key)) > 0) {
        out = out substr(s, 1, p - 1) value
        s = substr(s, p + length(key))
      }
      return out s
    }
    BEGIN {
      for (i = 1; i < 32; i++) map[sprintf("%c", i)] = sprintf("\\u%04x", i)
      map["\n"] = "\\n"; map["\t"] = "\\t"; map["\r"] = "\\r"
      map["\""] = "\\\""; map["\\"] = "\\\\"

      role = ENVIRON["RB_ROLE"]
      notices = ENVIRON["RB_NOTICES"]
      policy = ""; n = 0
      while ((getline line < ENVIRON["RB_POLICY"]) > 0)
        policy = policy (n++ ? "\n" : "") line
      sub(/\n+$/, "", policy)
      policy = fill(policy, "{{ROLE}}", role)
      policy = fill(policy, "{{SEARCH_SKILL}}", "/eniglore-claude:search")
      policy = fill(policy, "{{CONTRIBUTE_SKILL}}", "/eniglore-claude:contribute")

      ctx = policy
      if (notices != "") {
        k = split(notices, item, "\n")
        for (i = 1; i <= k; i++) {
          if (ctx != "") ctx = ctx (i == 1 ? "\n\n" : "\n")
          ctx = ctx item[i] " Tell the user this notice at the start of your first reply."
        }
      }
      printf "{"
      if (notices != "") printf "\"systemMessage\":\"%s\",", esc(notices)
      printf "\"hookSpecificOutput\":{\"hookEventName\":\"SessionStart\","
      printf "\"additionalContext\":\"%s\"}}\n", esc(ctx)
    }'
}

emit "$notices" 2>/dev/null || emit '' 2>/dev/null
exit 0
