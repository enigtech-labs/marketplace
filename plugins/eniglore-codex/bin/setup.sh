#!/bin/sh
# eniglore-codex: add, replace or remove the eniglore-server MCP server in OpenAI Codex
# CLI's config.toml.
#
# The secret is read from a hidden prompt or from --secret-file. It is never
# taken as an argument or from the environment, never printed and never
# written into config.toml: it goes into $CODEX_HOME/eniglore-server/secret (0600,
# folder 0700), and config.toml names a header helper that reads it.

usage() {
  cat <<'EOF'
Usage: setup.sh --server HOST[:PORT]/PATH [--secret-file FILE] [--force]
       setup.sh --remove

Adds (or replaces) the eniglore-server MCP server in Codex CLI's config.toml
($CODEX_HOME, default ~/.codex), or with --remove deletes it.

  --server HOST/PATH   EnigLore Server host and path without https:// (required;
                       there is no default), for example
                       eniglore.example.com/mcp
  --secret-file FILE   read the secret from FILE (owned by you, no group or
                       other access) instead of asking for it
  --force              replace an eniglore-server entry that setup did not write
  --remove             remove the eniglore-server entry and the secret

Use the secret of your own CLI binding (<person>-cli, for example
sam-cli), not `full`.
EOF
}

fail() {
  printf 'setup: %s\n' "$1" >&2
  exit 2
}

server=
secret_file=
remove=0
force=0
others=0
while [ $# -gt 0 ]; do
  case $1 in
    --server) [ $# -ge 2 ] || fail "--server needs a value"; server=$2; others=1; shift 2 ;;
    --server=*) server=${1#--server=}; others=1; shift ;;
    --secret-file) [ $# -ge 2 ] || fail "--secret-file needs a value"; secret_file=$2; others=1; shift 2 ;;
    --secret-file=*) secret_file=${1#--secret-file=}; others=1; shift ;;
    --force) force=1; others=1; shift ;;
    --remove) remove=1; shift ;;
    -h | --help) usage; exit 0 ;;
    --*=*) fail "unknown option ${1%%=*} (see --help)" ;;
    *) fail "unknown option $1 (see --help)" ;;
  esac
done
[ "$remove" -eq 0 ] || [ "$others" -eq 0 ] || fail "--remove takes no other option"

command -v python3 >/dev/null 2>&1 || fail "python3 is required"
python3 -c 'import tomllib' >/dev/null 2>&1 || fail "python3 3.11 or later is required (tomllib)"

home=${CODEX_HOME:-${HOME-}/.codex}
case $home in
  *"'"*) fail "CODEX_HOME contains a single quote ('); use a folder without one" ;;
esac
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd) || fail "cannot find the plugin folder"
py=$here/codex_config.py

if [ "$remove" -eq 1 ]; then
  exec python3 "$py" remove "$home" </dev/null
fi

# Server: HOST[:PORT][/PATH], no scheme, always https. No default:
# the user names the server (owner, 2026-12-21).
[ -n "$server" ] || fail "--server is required (there is no default): HOST[:PORT]/PATH without https://, for example eniglore.example.com/mcp"
case $server in
  '' | *://* | *[[:space:]]* | *@* | *[?#]*)
    fail "--server must be HOST[:PORT]/PATH without https://, for example eniglore.example.com/mcp" ;;
esac
printf '%s\n' "$server" | grep -Eq '^[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~%/-]*)?$' ||
  fail "--server must be HOST[:PORT]/PATH without https://, for example eniglore.example.com/mcp"
url=https://$server

if [ -n "$secret_file" ]; then
  exec python3 "$py" set "$home" "$url" "$force" "$here/headers.sh" "$secret_file" </dev/null
fi

[ -t 0 ] || fail "no terminal to ask for the secret; use --secret-file FILE"
printf 'EnigLore Server secret for your <person>-cli binding (input hidden): ' >&2
old_stty=$(stty -g)
trap 'stty "$old_stty"' EXIT INT TERM
stty -echo
IFS= read -r secret || secret=
stty "$old_stty"
trap - EXIT INT TERM
printf '\n' >&2
printf '%s\n' "$secret" | python3 "$py" set "$home" "$url" "$force" "$here/headers.sh" -
