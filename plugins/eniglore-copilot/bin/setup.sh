#!/bin/sh
# eniglore-copilot: add, replace or remove the eniglore-server MCP server in GitHub
# Copilot CLI's user configuration, ${COPILOT_HOME:-~/.copilot}/mcp-config.json
# Other servers and settings in that file are kept.
#
# The secret is read from a hidden prompt or from --secret-file. It is never
# taken as an argument, never put in the environment and never printed: it
# reaches the JSON writer on standard input, or that writer reads the file
# itself. The file is written atomically with mode 0600.

usage() {
  cat <<'USAGE'
Usage: setup.sh --server HOST[:PORT]/PATH [--secret-file FILE]
       setup.sh --remove

Adds the eniglore-server MCP server (https://HOST/PATH, header X-Ragbit-Secret) to
Copilot CLI's mcp-config.json, or with --remove deletes it.

  --server HOST/PATH   EnigLore Server host and path without https:// (required;
                       there is no default), for example
                       eniglore.example.com/mcp
  --secret-file FILE   read the secret from FILE (owned by you, no group or
                       other permissions, not a symlink); without it the
                       secret is asked for on the terminal and not shown
  --remove             remove the eniglore-server entry
USAGE
}

fail() {
  printf 'EnigLore Notebook setup: %s\n' "$1" >&2
  exit 2
}

server=
secret_file=
remove=0
while [ $# -gt 0 ]; do
  case $1 in
    --server) [ $# -ge 2 ] || fail "--server needs a value"; server=$2; shift 2 ;;
    --server=*) server=${1#--server=}; shift ;;
    --secret-file) [ $# -ge 2 ] || fail "--secret-file needs a value"; secret_file=$2; shift 2 ;;
    --secret-file=*) secret_file=${1#--secret-file=}; shift ;;
    --remove) remove=1; shift ;;
    -h | --help) usage; exit 0 ;;
    *) usage >&2; fail "unknown option: $1" ;;
  esac
done

command -v python3 >/dev/null 2>&1 || fail "python3 is required"

if [ -n "${COPILOT_HOME-}" ]; then
  config=$COPILOT_HOME/mcp-config.json
else
  [ -n "${HOME-}" ] || fail "HOME is not set"
  config=$HOME/.copilot/mcp-config.json
fi

py=$(cat <<'PY'
import json, os, stat, sys, tempfile

def fail(message):
    sys.stderr.write("EnigLore Notebook setup: " + message + "\n")
    sys.exit(2)

mode, config = sys.argv[1], sys.argv[2]

data = {}
if os.path.lexists(config):
    try:
        with open(config, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        fail(f"{config} is not readable JSON ({error.__class__.__name__}); nothing was changed")
    if not isinstance(data, dict):
        fail(f"{config} does not hold a JSON object; nothing was changed")
servers = data.setdefault("mcpServers", {})
if not isinstance(servers, dict):
    fail(f"mcpServers in {config} is not an object; nothing was changed")

if mode == "remove":
    if "eniglore-server" not in servers:
        print(f"EnigLore Notebook: no eniglore-server entry in {config}.")
        sys.exit(0)
    del servers["eniglore-server"]
else:
    url, source = sys.argv[3], sys.argv[4]
    if source == "-":
        secret = sys.stdin.readline()
    else:
        try:
            info = os.lstat(source)
        except OSError:
            fail(f"cannot read the secret file {source}")
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            fail(f"the secret file {source} must be a regular file, not a symlink")
        if info.st_uid != os.getuid():
            fail(f"the secret file {source} must be owned by you")
        if info.st_mode & 0o077:
            fail(f"the secret file {source} must not be readable by group or others (chmod 600)")
        with open(source, encoding="utf-8") as handle:
            secret = handle.readline()
    secret = secret.rstrip("\r\n")
    if not secret:
        fail("the secret is empty; nothing was changed")
    if any(ord(c) < 32 or ord(c) == 127 for c in secret):
        fail("the secret contains a control character; nothing was changed")
    servers["eniglore-server"] = {"type": "http", "url": url,
                          "headers": {"X-Ragbit-Secret": secret}, "tools": ["*"]}

folder = os.path.dirname(config) or "."
if not os.path.isdir(folder):
    os.makedirs(folder, mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
fd, tmp = tempfile.mkstemp(prefix=".mcp-config.", suffix=".tmp", dir=folder)
try:
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, config)
except BaseException:
    if os.path.exists(tmp):
        os.unlink(tmp)
    raise
os.chmod(config, 0o600)
if mode == "remove":
    print(f"EnigLore Notebook: eniglore-server removed from {config}. Restart Copilot CLI.")
else:
    print(f"EnigLore Notebook: eniglore-server set in {config} ({url}). Restart Copilot CLI.")
PY
)

if [ "$remove" -eq 1 ]; then
  python3 -c "$py" remove "$config" </dev/null
  exit $?
fi

[ -n "$server" ] || fail "--server is required (there is no default): HOST[:PORT]/PATH without https://, for example eniglore.example.com/mcp"
case $server in
  '' | *://* | *[[:space:]]* | *@* | *[?#]*) fail "--server must be HOST[:PORT]/PATH without https://, for example eniglore.example.com/mcp" ;;
esac
printf '%s\n' "$server" |
  grep -Eq '^[A-Za-z0-9.-]+(:[0-9]{1,5})?(/[A-Za-z0-9._~%/-]*)?$' ||
  fail "--server must be HOST[:PORT]/PATH without https://, for example eniglore.example.com/mcp"
url=https://$server

if [ -n "$secret_file" ]; then
  python3 -c "$py" set "$config" "$url" "$secret_file" </dev/null
  exit $?
fi

[ -t 0 ] || fail "no terminal to ask for the secret; use --secret-file FILE"
printf 'EnigLore Server secret (not shown): ' >&2
old_stty=$(stty -g 2>/dev/null) || old_stty=
stty -echo 2>/dev/null
IFS= read -r secret || secret=
if [ -n "$old_stty" ]; then stty "$old_stty" 2>/dev/null; else stty echo 2>/dev/null; fi
printf '\n' >&2
# printf is a shell builtin, so the secret is not in any process's arguments.
printf '%s\n' "$secret" | python3 -c "$py" set "$config" "$url" -
status=$?
secret=
exit $status
