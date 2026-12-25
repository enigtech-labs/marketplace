#!/bin/sh
# eniglore-codex plugin: SessionStart hook for OpenAI Codex CLI.
#
# Usage: session-start.sh (Codex passes the event JSON on stdin)
#
# Prints one JSON object whose additionalContext holds the notebook policy
# (role codex-cli, skills eniglore-codex:search and eniglore-codex:contribute),
# plus a notice when $CODEX_HOME/config.toml has no [mcp_servers.eniglore-server]
# table, that is, when bin/setup.sh has not been run, and while the older
# plugin ragbit-codex or its [mcp_servers.ragbitd] table is still there.
#
# It only reads files, writes nothing, makes no network request, prints no
# value from config.toml and always exits 0, so it can never block a
# session. POSIX sh, grep and awk only.

role=codex-cli
search_skill=eniglore-codex:search
contribute_skill=eniglore-codex:contribute

cat >/dev/null 2>&1 # the event JSON on stdin is not needed

here=$(CDPATH='' cd -- "$(dirname -- "$0")" 2>/dev/null && pwd) || here=.
root=$(CDPATH='' cd -- "$here/.." 2>/dev/null && pwd) || root=$here/..
policy_file=$root/policy/notebook-policy.md
config=${CODEX_HOME:-${HOME-}/.codex}/config.toml

notice=
if ! grep -Eq '^[[:space:]]*\[[[:space:]]*mcp_servers[[:space:]]*\.[[:space:]]*"?eniglore-server"?[[:space:]]*\]' "$config" 2>/dev/null; then
  notice="EnigLore Notebook: no eniglore-server entry is set up, so the notebook tools are missing. Run: sh $root/bin/setup.sh --server HOST/PATH"
fi

# The predecessor, ragbit-codex: its plugin and its server.
older=$(awk '
  /^[[:space:]]*\[/ { id = ""; if (match($0, /ragbit-codex@[A-Za-z0-9._-]+/) && $0 ~ /^[[:space:]]*\[[[:space:]]*plugins/) id = substr($0, RSTART, RLENGTH) }
  id != "" && /^[[:space:]]*enabled[[:space:]]*=[[:space:]]*true/ { print id; exit }' "$config" 2>/dev/null)
[ -z "$older" ] || older="the plugin (codex plugin remove $older)"
if grep -Eq '^[[:space:]]*\[[[:space:]]*mcp_servers[[:space:]]*\.[[:space:]]*"?ragbitd"?[[:space:]]*\]' "$config" 2>/dev/null; then
  older="its [mcp_servers.ragbitd] table (the old plugin's bin/setup.sh --remove, before removing the plugin)${older:+ and $older}"
fi
if [ -n "$older" ]; then
  notice="${notice:+$notice }EnigLore Notebook: the older ragbit-codex connection is still active, which gives two sets of notebook tools. Remove $older; see $root/README.md."
fi

emit() {
  RB_ROLE=$role RB_SEARCH=$search_skill RB_CONTRIBUTE=$contribute_skill \
  RB_POLICY=$policy_file RB_NOTICE=$1 LC_ALL=C awk '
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

      policy = ""; n = 0
      while ((getline line < ENVIRON["RB_POLICY"]) > 0)
        policy = policy (n++ ? "\n" : "") line
      sub(/\n+$/, "", policy)
      policy = fill(policy, "{{ROLE}}", ENVIRON["RB_ROLE"])
      policy = fill(policy, "{{SEARCH_SKILL}}", ENVIRON["RB_SEARCH"])
      policy = fill(policy, "{{CONTRIBUTE_SKILL}}", ENVIRON["RB_CONTRIBUTE"])

      ctx = policy
      notice = ENVIRON["RB_NOTICE"]
      if (notice != "") {
        if (ctx != "") ctx = ctx "\n\n"
        ctx = ctx notice " Tell the user this notice at the start of your first reply."
      }
      printf "{\"hookSpecificOutput\":{\"hookEventName\":\"SessionStart\","
      printf "\"additionalContext\":\"%s\"}}\n", esc(ctx)
    }'
}

emit "$notice" 2>/dev/null || emit '' 2>/dev/null
exit 0
