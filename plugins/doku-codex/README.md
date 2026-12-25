# doku-codex (plugin for OpenAI Codex CLI)

Connects Codex to your DokuWiki notebook. The wiki needs the plugin **EnigLore for
DokuWiki**; its README tells how to set up the wiki, a separate wiki user and a token.

| Part | Name |
|---|---|
| Setup command | `bin/setup.py`: adds the MCP server `eniglore-dokuwiki` to your settings |
| Skills | `doku-codex:search`, `doku-codex:contribute` |
| Session hook | Tells the agent to search the notebook before work and to save useful notes |

It needs Codex 0.180.0 or later and Python 3.11 or later, on Linux or macOS. Tested on
Linux only.

## Install

    codex plugin add doku-codex@<marketplace>

The command prints the folder of the plugin.

Then connect your wiki. Setup asks for the token from the profile page of the agent's own
wiki user and does not show it:

    python3 ~/.codex/plugins/cache/<marketplace>/doku-codex/<version>/bin/setup.py --wiki https://wiki.example.org

The address has `https://` and no slash at the end. `http://` is accepted only for this
computer. With `--token-file FILE` setup reads the token from a file that only you can read
(`chmod 600`).

Last, start `codex`, open `/hooks` and **trust the hook of doku-codex**. Codex does not run it
before that, and asks again after each update. Without it the skills work, but Codex does not
search or write notes on its own.

**"Connected" does not prove that the token is right**, because the wiki checks it only when
a tool is called. Ask Codex to search the wiki notebook once. If the call is refused, the
token is wrong or no longer valid, or the wiki user is not in the wiki's setting `remoteuser`.

## Which tools the agent gets

Setup offers the agent only the three tools `plugin_eniglore_search`, `plugin_eniglore_get`
and `plugin_eniglore_contribute`. The wiki also has tools that change pages, users and
settings; they stay hidden. Setup keeps the list `enabled_tools` if you change it.

Codex asks before each tool call, and `codex exec` refuses the calls because it cannot ask. To
allow the three tools, add this line to the table `[mcp_servers.eniglore-dokuwiki]` in
`config.toml`; setup keeps it:

    default_tools_approval_mode = "approve"

## Together with eniglore-codex

When the plugin `eniglore-codex` (EnigLore Server) is active in your settings too, this
plugin leaves its notebook policy out. EnigLore Server then stays the default notebook, and the
two skills of this plugin still work when you ask for them.

## Update and remove

    codex plugin marketplace upgrade <marketplace>
    codex plugin add doku-codex@<marketplace>

An update keeps the connection. Trust the hook again.

Remove the connection and its token first, because removing the plugin does not do that:

    python3 ~/.codex/plugins/cache/<marketplace>/doku-codex/<version>/bin/setup.py --remove
    codex plugin remove doku-codex@<marketplace>

## Where the token is

In the file `eniglore-dokuwiki/token` in Codex's settings folder (`CODEX_HOME`, normally
`~/.codex`), readable only by you. `config.toml` does not contain it: Codex gets it from the
script `headers.sh` next to the token.

## License

MIT; see [LICENSE](LICENSE).
