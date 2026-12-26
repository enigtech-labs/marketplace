# doku-chatgpt (skills for ChatGPT in a browser)

> **Not yet usable, and not tested.** ChatGPT connects to a server of your own only with an OAuth
> sign-in or without any sign-in. A DokuWiki with the MCP plugin accepts only a token, so ChatGPT
> cannot connect to it (December 2026). The skills are ready for the day the wiki has OAuth.
> **Do not open the wiki without a sign-in to make this work**: everybody could then read it, and
> perhaps write to it.

Teaches ChatGPT on chatgpt.com to use your DokuWiki notebook. The wiki needs the plugin
**EnigLore for DokuWiki**.

| Skill | What it does |
|---|---|
| `doku-notebook` | When to search the notebook and when to save notes |
| `doku-search` | Finds and reads notes |
| `doku-contribute` | Writes and updates notes |

It holds only skills and connects nothing, because chatgpt.com does not install a plugin that
declares a server.

## Install, when the wiki has OAuth

1. In **Plugins**, choose **Add custom MCP server**. Name: `eniglore-dokuwiki`. URL:
   `https://<your wiki>/lib/plugins/mcp/mcp.php`. Authentication: OAuth. Sign in as the agent's own
   wiki user, not as an administrator.
2. ChatGPT makes a plugin for this server. Ask it in a chat:

```text
From the GitHub repository https://github.com/enigtech-labs/marketplace, take the three skills in
plugins/doku-chatgpt/skills (doku-notebook, doku-search, doku-contribute) and add them to the plugin
you generated for the MCP server eniglore-dokuwiki. Change only the skills. Keep the plugin's
manifest, app connection and sign-in as they are, and don't create a second plugin.
```

3. In a new conversation, ask: "Use the doku-search skill to find my notes about TOPIC."

To remove it, delete the plugin in **Plugins** and end the sign-in in the wiki.

## Privacy

Everything ChatGPT reads from the notebook goes to OpenAI. Give the wiki user access only to the
pages that may go there.

## License

MIT; see [LICENSE](LICENSE).
