# doku-copilot-cli (plugin for GitHub Copilot CLI)

Connects Copilot CLI to your DokuWiki notebook. The wiki needs the plugin **EnigLore for
DokuWiki**; its README tells how to set up the wiki, a separate wiki user and a token.

| Part | Name |
|---|---|
| Setup command | `bin/setup.py`: adds the MCP server `eniglore-dokuwiki` to your settings |
| Skills | `doku-search`, `doku-contribute` |
| Session hook | Tells the agent to search the notebook before work and to save useful notes |

It needs Copilot CLI 1.0.129 or later and Python 3.11 or later, on Linux or macOS. Tested on
Linux only.

## Install

    copilot plugin install doku-copilot-cli@<marketplace>

Then connect your wiki. Setup asks for the token from the profile page of the agent's own
wiki user and does not show it:

    python3 ~/.copilot/installed-plugins/<marketplace>/doku-copilot-cli/bin/setup.py --wiki https://wiki.example.org

The address has `https://` and no slash at the end. `http://` is accepted only for this
computer. With `--token-file FILE` setup reads the token from a file that only you can read
(`chmod 600`). Restart Copilot CLI. `/mcp` must show `eniglore-dokuwiki`.

**"Connected" does not prove that the token is right**, because the wiki checks it only when
a tool is called. Ask Copilot CLI to search the wiki notebook once. If the call is refused, the
token is wrong or no longer valid, or the wiki user is not in the wiki's setting `remoteuser`.

## Which tools the agent gets

Setup offers the agent only the three tools `plugin_eniglore_search`, `plugin_eniglore_get`
and `plugin_eniglore_contribute`. The wiki also has tools that change pages, users and
settings; they stay hidden. Setup keeps the list `tools` if you change it.

Copilot CLI may ask before each tool call. You can allow the tools in that question.

## Coming from doku-copilot

Until version 0.1.1 this plugin was called `doku-copilot`. Copilot CLI does not follow the new name by
itself, so once:

    copilot plugin marketplace update <marketplace>
    copilot plugin install doku-copilot-cli@<marketplace>
    copilot plugin uninstall doku-copilot@<marketplace>

Restart Copilot CLI. The connection to your wiki and its token stay.

## Together with eniglore-copilot

When the plugin `eniglore-copilot` (EnigLore Server) is active in your settings too, this
plugin leaves its notebook policy out. EnigLore Server then stays the default notebook, and the
two skills of this plugin still work when you ask for them.

## Update and remove

    copilot plugin update doku-copilot-cli@<marketplace>

An update keeps the connection.

Remove the connection and its token first, because removing the plugin does not do that:

    python3 ~/.copilot/installed-plugins/<marketplace>/doku-copilot-cli/bin/setup.py --remove
    copilot plugin uninstall doku-copilot-cli@<marketplace>

## Where the token is

In `mcp-config.json` in Copilot CLI's settings folder (`COPILOT_HOME`, normally `~/.copilot`),
because Copilot CLI has no other place for it. Setup makes the file readable only by you. Do
not share or publish that file.

## License

MIT; see [LICENSE](LICENSE).
