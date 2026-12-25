#!/bin/sh
# eniglore-claude plugin: SessionStart hook for the folder-sync skill.
#
# Keeps a private copy of this plugin's own settings for the folder-sync
# script, which Claude Code does not
# give to the commands the model runs:
#
#   $CLAUDE_PLUGIN_DATA/client-secret   the plugin's secret, one line, mode 0600
#   $CLAUDE_PLUGIN_DATA/client-url      https://<server>, one line, mode 0600
#
# The folder is made 0700. A file is replaced (atomically) only when its text
# changes; an unusable value removes its file. The secret reaches the file
# through the printf builtin and a pipe, never a command's arguments. Claude
# Code deletes the folder when the plugin is uninstalled.
#
# Prints nothing and always exits 0, so it can never block a session.
# The notebook hook, session-start.sh, stays read-only.

exec >/dev/null 2>&1

data=${CLAUDE_PLUGIN_DATA-}
server=${CLAUDE_PLUGIN_OPTION_SERVER-}
secret=${CLAUDE_PLUGIN_OPTION_SECRET-}
[ -n "$data" ] || exit 0

umask 077
mkdir -p -- "$data" || exit 0
chmod 700 -- "$data"

# put NAME: store standard input as $data/NAME unless it already holds it.
put() {
  tmp=$(mktemp "$data/.$1.XXXXXX") || return 0
  if ! cat >"$tmp"; then
    rm -f -- "$tmp"
    return 0
  fi
  if cmp -s -- "$tmp" "$data/$1"; then
    rm -f -- "$tmp"
  else
    chmod 600 -- "$tmp"
    mv -f -- "$tmp" "$data/$1" || rm -f -- "$tmp"
  fi
  chmod 600 -- "$data/$1"
}

# Server: HOST[:PORT][/PATH] without a scheme, as session-start.sh checks it.
server_ok=1
case $server in
  '' | *://* | *[[:space:]]* | *@* | *[?#]*) server_ok=0 ;;
  *)
    printf '%s\n' "$server" |
      grep -Eq '^[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~%/-]*)?$' ||
      server_ok=0
    ;;
esac
if [ "$server_ok" -eq 1 ]; then
  printf 'https://%s\n' "$server" | put client-url
else
  rm -f -- "$data/client-url"
fi

case $secret in
  '' | *[[:cntrl:]]*) rm -f -- "$data/client-secret" ;;
  *) printf '%s\n' "$secret" | put client-secret ;;
esac
secret=

exit 0
