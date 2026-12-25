# doku-claude (Claude Code plugin)

Connects Claude Code to your DokuWiki notebook. The wiki needs the plugin **EnigLore for
DokuWiki**; its README tells how to set up the wiki, a separate wiki user and a token.

| Part | Name |
|---|---|
| MCP server | `eniglore-dokuwiki` |
| Skills | `/doku-claude:search`, `/doku-claude:contribute` |
| Session hook | Tells Claude to search the notebook before work and to save useful notes |

## Install

    claude plugin install doku-claude@<marketplace> --config wiki=https://wiki.example.org

Then set the token inside Claude Code with `/plugin configure doku-claude@<marketplace>`,
or in a shell without leaving it in the history (bash or zsh):

    read -rs TOKEN    # paste the token, then press Enter
    printf '{"token": "%s"}\n' "$TOKEN" |
      claude plugin configure doku-claude@<marketplace> --values-stdin
    unset TOKEN

Restart Claude Code. `/mcp` must show `eniglore-dokuwiki` as connected.

| Setting | What to enter |
|---|---|
| `wiki` | The wiki's address with `https://` and without a slash at the end. `http://` is accepted only for this computer |
| `token` | The token from the profile page of the agent's wiki user. It is a sensitive setting: Claude Code keeps it in its credential store |

Not listed in `/mcp`: a setting is missing. Failed: the address is wrong. **Connected does
not prove that the token is right**, because the wiki checks it only when a tool is called.
Ask Claude to search the wiki notebook once. If the call is refused, the token is wrong or
no longer valid, or the wiki user is not in the wiki's setting `remoteuser`.

Claude Code may ask before each tool call. You can allow the three `plugin_eniglore_`
tools permanently in that question or with `/permissions`. Do not allow the whole server:
the wiki also offers tools that change pages, users and settings.

## Together with eniglore-claude

When the plugin `eniglore-claude` (EnigLore Server) is active too, this plugin leaves its
notebook policy out. EnigLore Server then stays the default notebook, and the two skills
of this plugin still work when you call them.

## License

MIT; see [LICENSE](LICENSE).
