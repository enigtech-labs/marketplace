# doku-antigravity (plugin for Google Antigravity)

> **Not yet tested.** Written from Google's documentation in December 2026 and never run in
> Antigravity. If you try it, please report the result in the
> [issues](https://github.com/enigtech-labs/marketplace/issues).

Connects Antigravity to your DokuWiki notebook. The wiki needs the plugin **EnigLore for
DokuWiki**; its README tells how to set up the wiki, a separate wiki user and a token.

| Part | Name |
|---|---|
| MCP server | `eniglore-dokuwiki`, with the three tools for notes only |
| Skills | `doku-search`, `doku-contribute` |
| Rule | Tells the agent to search the notebook before work and to save useful notes |

## Install

    git clone https://github.com/enigtech-labs/marketplace
    agy plugin validate ./marketplace/plugins/doku-antigravity
    agy plugin install ./marketplace/plugins/doku-antigravity

The plugin is off until you enter two values. In the CLI, open `/plugin` and turn it on; in the
app, use **Plugins > Installed**.

| Value | What to enter |
|---|---|
| Wiki address | With `https://` and without a slash at the end. Without `https://` the token can be read on the network |
| Wiki token | The token from the profile page of the agent's own wiki user, not of an administrator |

Then ask Antigravity to search the wiki notebook once. If the call is refused, the token is
wrong or no longer valid, or the wiki user is not in the wiki's setting `remoteuser`.

## Update and remove

    git -C marketplace pull
    agy plugin install ./marketplace/plugins/doku-antigravity

    agy plugin uninstall doku-antigravity

## License

MIT; see [LICENSE](LICENSE).
