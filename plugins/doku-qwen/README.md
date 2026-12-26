# doku-qwen (extension for Qwen Code)

> **Partly tested.** With Qwen Code 0.31.1 on Linux, against a test server that stands in for the
> wiki and the model: install, connection, tool calls, update and removal work. Not yet tested
> with a real wiki and a real Qwen model.

Connects Qwen Code to your DokuWiki notebook. The wiki needs the plugin **EnigLore for
DokuWiki**; its README tells how to set up the wiki, a separate wiki user and a token.

| Part | Name |
|---|---|
| MCP server | `eniglore-dokuwiki`, with the three tools for notes only |
| Skills | `/doku-qwen:search`, `/doku-qwen:contribute` |
| Context file | Tells the agent to search the notebook before work and to save useful notes |

## Install

    git clone https://github.com/enigtech-labs/marketplace
    qwen extensions install ./marketplace/plugins/doku-qwen

Keep the folder; updates come from it. Then add two lines to the file `~/.qwen/.env`:

    DOKU_QWEN_WIKI=https://wiki.example.org
    DOKU_QWEN_TOKEN=YOUR-TOKEN

The address has no slash at the end. Use `https://`; without it the token can be read on the
network. The token comes from the profile page of the agent's own wiki user, not of an
administrator. Make the file readable only by you: `chmod 600 ~/.qwen/.env`.

`qwen mcp list` must show `eniglore-dokuwiki` as connected. **Connected does not prove that the
token is right**, because the wiki checks it only when a tool is called. Ask Qwen Code to search
the wiki notebook once. If the call is refused, the token is wrong or no longer valid, or the
wiki user is not in the wiki's setting `remoteuser`.

Install `doku-qwen`, not `doku-claude-code`: Qwen Code can also convert plugins of Claude Code, but
that is not tested here.

## Update and remove

    git -C marketplace pull
    qwen extensions update doku-qwen

    qwen extensions uninstall doku-qwen

Removing the extension leaves the two lines in `~/.qwen/.env`; delete them too.

## License

MIT; see [LICENSE](LICENSE).
