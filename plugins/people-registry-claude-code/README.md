# people-registry-claude-code (Claude Code plugin)

Connects Claude Code to **People Registry**, a WordPress plugin for church member data, version
0.26.0 or newer. Then you can say: "Ann and Bob are married, and Cai is their child."

| Part | Name |
|---|---|
| MCP server | `people-registry` |
| Skill | `/people-registry-claude-code:families`; Claude also uses it by itself when you talk about how members are related |

## Before you connect

- **What Claude reads goes to Anthropic.** The connected account can read all member data. Your
  church decides whether that is allowed.
- An administrator of the site turns the access on under Membership > Settings > AI agents. It is
  off by default.
- You need a WordPress account of your own for the agent, with only the role "AI agent".
  Administrators and other accounts are refused. Do not share one account: the site's journal
  shows which account made a change.

## Install

    claude plugin marketplace add enigtech-labs/marketplace
    claude plugin install people-registry-claude-code@enigtech --config site=https://example.org

`site` is the address of your site with `https://` and without a slash at the end. There is no
password or token to enter. Restart Claude Code, then sign in once:

1. Open `/mcp`, choose `people-registry`, then "Authenticate".
2. Check in the browser that it is your site. Sign in with the agent's account and choose "Allow".

## What it does

- What you say is saved as a fact. What Claude works out itself is saved as a guess, until you or
  the staff confirm it.
- For a couple, Claude suggests a family, named "Ann & Bob" unless you want another name. It asks
  before it creates one.
- It renames a family, deactivates it or removes a person from it only when you ask.
- It cannot delete a person or edit anything except families and relationships.

These are instructions to Claude, except the last one, which the site enforces. Claude Code may ask
before each tool call; read what it is going to save.

## If it does not work

| What you see | Reason |
|---|---|
| `people-registry` is not in `/mcp` | The address is missing: `/plugin configure people-registry-claude-code@enigtech` |
| It failed | The address is wrong, the access is turned off, or People Registry is older than 0.26.0 |
| It needs authentication again | The connection ended after 30 days without use, or an administrator ended it. Sign in again |
| The site says that the account has too many or too few rights | Sign in there with the agent's account |
| The browser is signed in with your own account | Sign out of the site, or use a private window |

The plugin holds one site. Add another one by hand:

    claude mcp add --transport http people-second https://example.org/wp-json/people-registry/v1/mcp
    claude mcp login people-second

## Disconnect

In `/mcp`, choose `people-registry` and clear the authentication. An administrator can end the
connection on the site too. Then:

    claude plugin uninstall people-registry-claude-code@enigtech

## License

MIT; see [LICENSE](LICENSE).
