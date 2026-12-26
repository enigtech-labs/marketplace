# doku-claude-web (plugin for Claude in a browser)

> **Not yet tested.** Written from Anthropic's documentation in December 2026 and never run on
> claude.ai. If you try it, please report the result in the
> [issues](https://github.com/enigtech-labs/marketplace/issues).

Teaches Claude on claude.ai to use your DokuWiki notebook. The wiki needs the plugin **EnigLore
for DokuWiki**; its README tells how to set up the wiki, a separate wiki user and a token. For
Claude Code, use `doku-claude-code`.

| Skill | What it does |
|---|---|
| `doku-claude-web:notebook` | When to search the notebook and when to save notes |
| `doku-claude-web:search` | Finds and reads notes |
| `doku-claude-web:contribute` | Writes and updates notes |

The plugin does not contain the connection, because claude.ai does not ask for a plugin's
settings. You add the wiki as a connector of your own.

## Install

**1. The connector.** Open the [connectors](https://claude.ai/customize/connectors) and choose
**Add > Add custom connector**. The names in this dialog can differ a little.

| Field | What to enter |
|---|---|
| URL | `https://<your wiki>/lib/plugins/mcp/mcp.php` |
| Name | `eniglore-dokuwiki`; the skills look for this name |
| Sign-in | **API key**, with the token from the profile page of the agent's own wiki user, sent as `Authorization: Bearer`. If there is no **API key**, choose **No sign-in** and add the request header `authorization` with the value `Bearer YOUR-TOKEN` |

- Claude connects from Anthropic's servers, so the wiki must be reachable from the internet.
- On the Free plan you can add one custom connector. On Team and Enterprise plans an Owner adds it,
  and **everybody in the organization then uses this one wiki user**.
- Never use the token of a wiki administrator.

**2. The other tools.** The wiki also offers tools that change pages, users and settings. On the
connector's page, under **Tool permissions**, set every tool to **Blocked** except
`plugin_eniglore_search`, `plugin_eniglore_get` and `plugin_eniglore_contribute`.

**3. The plugin.** Open the [plugins](https://claude.ai/customize/plugins), choose
**Add > Add marketplace**, enter `enigtech-labs/marketplace`, and add `doku-claude-web`.

**4. Check.** In a new conversation, ask Claude to search the wiki notebook. If the call is
refused, the token is wrong or no longer valid, or the wiki user is not in the wiki's setting
`remoteuser`.

## Together with Claude Code

Plugins of your claude.ai account also appear in Claude Code when you use the same account there.
If you have `doku-claude-code` in Claude Code, turn `doku-claude-web` off there; otherwise you have the
skills twice.

## Remove

Remove the plugin and the connector on claude.ai, and delete the token on the wiki user's profile
page.

## Privacy

Everything Claude reads from the notebook goes to Anthropic. Give the wiki user access only to the
pages that may go there.

## License

MIT; see [LICENSE](LICENSE).
