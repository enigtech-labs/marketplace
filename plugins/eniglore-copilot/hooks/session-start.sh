#!/bin/sh
# eniglore-copilot plugin: sessionStart hook for GitHub Copilot CLI.
#
# Usage: session-start.sh ROLE
#
# Prints, on stdout, one {"type":"progress","message":...} line per notice
# (shown on the Copilot CLI timeline), then one JSON object whose
# additionalContext holds the notebook policy and the notices. Notices:
# no eniglore-server entry in the user's mcp-config.json, an eniglore-server URL that is
# not https://HOST[:PORT][/PATH], a ragbit-client server still
# present, or the older ragbit-copilot plugin or its server still active.
#
# It only reads files, writes nothing, makes no network request, never
# prints the X-Ragbit-Secret value and always exits 0, so it can never
# block a session. POSIX sh and awk only.

role=${1-}
case $role in
  '' | *[!a-z0-9-]*) role=copilot-cli ;;
esac
[ "${#role}" -le 32 ] || role=copilot-cli

cat >/dev/null 2>&1 # the event JSON on stdin is not needed

here=$(CDPATH='' cd -- "$(dirname -- "$0")" 2>/dev/null && pwd) || here=.
root=$(CDPATH='' cd -- "$here/.." 2>/dev/null && pwd) || root=$here/..
policy_file=$root/policy/notebook-policy.md

if [ -n "${COPILOT_HOME-}" ]; then
  config=$COPILOT_HOME/mcp-config.json
else
  config=${HOME-}/.copilot/mcp-config.json
fi

# Read only three facts from the config, never the header values:
# whether a "eniglore-server" server exists, its url, and whether "ragbit" and "ragbitd" exist.
facts=$(LC_ALL=C awk '
  function object_at(s, start,   i, n, c, depth, instr, esc) {
    depth = 0; instr = 0; esc = 0; n = length(s)
    for (i = start; i <= n; i++) {
      c = substr(s, i, 1)
      if (instr) {
        if (esc) esc = 0
        else if (c == "\\") esc = 1
        else if (c == "\"") instr = 0
        continue
      }
      if (c == "\"") instr = 1
      else if (c == "{") depth++
      else if (c == "}") { depth--; if (depth == 0) return substr(s, start, i - start + 1) }
    }
    return ""
  }
  function server(s, name,   p) {
    if (!match(s, "\"" name "\"[ \t\r\n]*:[ \t\r\n]*[{]")) return ""
    p = RSTART + RLENGTH - 1
    return object_at(s, p)
  }
  { text = text $0 " " }
  END {
    obj = server(text, "eniglore-server")
    if (obj != "") {
      print "eniglore-server"
      if (match(obj, /"url"[ \t\r\n]*:[ \t\r\n]*"[^"]*"/)) {
        u = substr(obj, RSTART, RLENGTH)
        sub(/^"url"[ \t\r\n]*:[ \t\r\n]*"/, "", u)
        sub(/"$/, "", u)
        print "url " u
      } else print "url "
    }
    if (server(text, "ragbit") != "") print "ragbit"
    if (server(text, "ragbitd") != "") print "ragbitd"
  }' "$config" 2>/dev/null) || facts=

nl='
'
notices=
add_notice() {
  if [ -z "$notices" ]; then notices=$1; else notices=$notices$nl$1; fi
}

case $nl$facts$nl in
  *"${nl}eniglore-server$nl"*)
    url=$(printf '%s\n' "$facts" | sed -n 's/^url //p' | head -n 1)
    if ! printf '%s\n' "$url" |
      grep -Eq '^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~%/-]*)?$'; then
      case $url in
        *@*) shown='(hidden)' ;;
        *) shown=$url ;;
      esac
      add_notice "EnigLore Notebook: the eniglore-server URL '$shown' in $config is not https://HOST[:PORT][/PATH]. Run setup again with --server HOST/PATH: sh '$root/bin/setup.sh' --server HOST/PATH."
    fi
    ;;
  *)
    add_notice "EnigLore Notebook: Copilot has no eniglore-server MCP server yet. Run sh '$root/bin/setup.sh' --server HOST/PATH (Windows: powershell -ExecutionPolicy Bypass -File '$root/bin/setup.ps1' -Server HOST/PATH), enter your EnigLore Server secret, then restart Copilot CLI."
    ;;
esac
case $nl$facts$nl in
  *"${nl}ragbit$nl"*)
    add_notice "EnigLore Notebook: the ragbit-client server 'ragbit' is still in $config. Remove it as described in $root/MIGRATION.md."
    ;;
esac

# The predecessor, ragbit-copilot: its plugin and its server.
older=$(grep -Eo '"ragbit-copilot@[A-Za-z0-9._-]+"[[:space:]]*:[[:space:]]*true' "${config%/*}/settings.json" 2>/dev/null | head -n 1 | cut -d '"' -f 2)
[ -z "$older" ] || older="the plugin $older (copilot plugin uninstall $older)"
case $nl$facts$nl in
  *"${nl}ragbitd$nl"*) older="${older:+$older and }its server 'ragbitd' in $config (copilot mcp remove ragbitd)" ;;
esac
[ -z "$older" ] ||
  add_notice "EnigLore Notebook: the older ragbit-copilot connection is still active, which gives two sets of notebook tools. Remove $older; see $root/MIGRATION.md."

# Values travel through the environment, not awk -v, so backslashes reach
# awk unchanged.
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

      notices = ENVIRON["RB_NOTICES"]
      policy = ""; n = 0
      while ((getline line < ENVIRON["RB_POLICY"]) > 0)
        policy = policy (n++ ? "\n" : "") line
      sub(/\n+$/, "", policy)
      policy = fill(policy, "{{ROLE}}", ENVIRON["RB_ROLE"])
      policy = fill(policy, "{{SEARCH_SKILL}}", "eniglore-search")
      policy = fill(policy, "{{CONTRIBUTE_SKILL}}", "eniglore-contribute")

      ctx = policy
      k = (notices == "") ? 0 : split(notices, item, "\n")
      for (i = 1; i <= k; i++) {
        printf "{\"type\":\"progress\",\"message\":\"%s\"}\n", esc(item[i])
        if (ctx != "") ctx = ctx (i == 1 ? "\n\n" : "\n")
        ctx = ctx item[i] " Tell the user this notice at the start of your first reply."
      }
      printf "{\"additionalContext\":\"%s\"}\n", esc(ctx)
    }'
}

emit "$notices" 2>/dev/null || emit '' 2>/dev/null
exit 0
