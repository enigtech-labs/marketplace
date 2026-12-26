# doku-cursor (plugin for Cursor)

> **Not yet tested.** Written from Cursor's documentation in December 2026 and never run in
> Cursor. If you try it, please report the result in the
> [issues](https://github.com/enigtech-labs/marketplace/issues).

Teaches Cursor to use your DokuWiki notebook. The wiki needs the plugin **EnigLore for
DokuWiki**; its README tells how to set up the wiki, a separate wiki user and a token.

| Part | Name |
|---|---|
| Skills | `doku-search`, `doku-contribute` |
| Rule | Tells the agent to search the notebook before work and to save useful notes |

The plugin does not contain the connection, because in Cursor only the administrator of a team
can enter a plugin's settings. You add the wiki to your own `mcp.json`.

## Install

**1. The plugin.** On Linux or macOS:

    git clone https://github.com/enigtech-labs/marketplace
    mkdir -p ~/.cursor/plugins/local
    cp -R marketplace/plugins/doku-cursor ~/.cursor/plugins/local/

A link instead of a copy does not work. A team can import the repository as a team marketplace
instead.

**2. The connection.** Add this to `~/.cursor/mcp.json`, with your wiki's address and the token
from the profile page of the agent's own wiki user:

```json
{
  "mcpServers": {
    "eniglore-dokuwiki": {
      "url": "https://wiki.example.org/lib/plugins/mcp/mcp.php",
      "headers": { "Authorization": "Bearer YOUR-TOKEN" }
    }
  }
}
```

Use `https://`; without it the token can be read on the network. The file now contains the token:
run `chmod 600 ~/.cursor/mcp.json` and do not use a project's `.cursor/mcp.json`. Or write
`${env:NAME}` in place of the token, if Cursor is started with that environment variable.

**3. Check.** Restart Cursor. **Customize** must show the skills, the rule and the server. Ask
Cursor to search the wiki notebook once. If the call is refused, the token is wrong or no longer
valid, or the wiki user is not in the wiki's setting `remoteuser`.

Do not allow all tools of the server without asking: the wiki also offers tools that change
pages, users and settings. Allow only the three `plugin_eniglore_` tools.

## Update and remove

To update, run `git -C marketplace pull`, delete `~/.cursor/plugins/local/doku-cursor` and copy
the folder again. To remove, delete that folder and the entry in `~/.cursor/mcp.json`.

## License

MIT; see [LICENSE](LICENSE).
