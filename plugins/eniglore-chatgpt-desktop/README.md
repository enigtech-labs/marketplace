# eniglore-chatgpt-desktop

EnigLore Notebook for the **ChatGPT desktop app**. For chatgpt.com in a browser,
use `eniglore-chatgpt-web`: this package declares an MCP server, so chatgpt.com
shows only "Open in desktop app".

> **Known limit (2026-12-23).** EnigLore Server accepts only the sign-in of
> ChatGPT on the web, so the desktop app's sign-in fails with "This application
> is not allowed to connect". Until your EnigLore Server supports the desktop
> app, use `eniglore-chatgpt-web`.

It connects ChatGPT to **EnigLore Server** (formerly RagbitD), a personal
knowledge notebook that is served over MCP, to search it and save notes:

- **MCP server `eniglore-server`**, with the tools `knowledge_search`,
  `knowledge_get` and `knowledge_contribute`. You sign in with OAuth. The
  plugin holds no secret.
- **Skill `eniglore-notebook`**, the notebook policy: search before
  non-trivial work, write useful notes, never write secrets. ChatGPT has
  no session-start hook, so the policy is a skill, and it is the plugin's
  onboarding skill.
- **Skills `eniglore-search` and `eniglore-contribute`**. Every call passes
  role `chatgpt`. Notes the model writes on its own get the key
  `chatgpt/<topic-slug>`.

The plugin names no server, and there is no default. ChatGPT has no setting for it, so change your
copy before you add it. In `mcp.json`, replace the placeholder `eniglore.example.com` in three places:

| Field | Value for the server `HOST/PATH` |
|---|---|
| `url` | `https://HOST/PATH` |
| `authorizationUrl` | `https://HOST/oauth/authorize` |
| `tokenUrl` | `https://HOST/oauth/token` |

## Requirements

- The ChatGPT desktop app.
- An EnigLore Server that offers OAuth and accepts the desktop app's sign-in
  (see the known limit above). Its binding for ChatGPT must have a wiki account
  that can read and write only `rag:*`. Ask the server's owner for that
  binding's secret; you type it once, on EnigLore Server's consent page.

## Install

| Route | Status |
|---|---|
| Download this folder, set your server in `mcp.json` (above), and add the folder to ChatGPT as a ZIP with `plugin.json` at its top | The package is accepted (1.0.0, 2026-12-23). Not verified: sign-in and use in the desktop app |

## Connect

On first use, ChatGPT opens EnigLore Server's sign-in.

1. On EnigLore Server's **consent** page, enter the secret of the ChatGPT
   binding. ChatGPT never sees that secret; it only receives tokens.
2. Approve.
3. ChatGPT lists `knowledge_search`, `knowledge_get` and
   `knowledge_contribute`.

`knowledge_contribute` writes, so ChatGPT asks you to confirm each write
unless you allow writes for the conversation.

## Moving from eniglore-chatgpt or ragbit-chatgpt

This package replaces both. Remove the old plugin first, or ChatGPT gets two
sets of notebook tools; then install this one and sign in. Notes and the role
`chatgpt` do not change.

## Update

- Take the new version, set your server in `mcp.json` again, and add it again.
- A new version that changes the server URL or the OAuth settings needs
  a reconnect: remove the connection and connect again.

## Uninstall

1. Remove `eniglore-chatgpt-desktop` in **Plugins**.
2. Ask the EnigLore Server owner to **revoke** the ChatGPT binding's grants with
   EnigLore Server's revoke command. Removing the plugin in ChatGPT does not
   revoke the tokens EnigLore Server issued.

## Troubleshooting

| You see | Do this |
|---|---|
| "Open in desktop app" | You are on chatgpt.com. Use `eniglore-chatgpt-web` there |
| "This application is not allowed to connect" | The server does not accept the desktop app. See the known limit above |

## Privacy

ChatGPT runs on OpenAI's servers. Every page and search excerpt the model
reads from the notebook is sent to OpenAI. It is handled under your
workspace's data settings. For that reason, ChatGPT gets its own binding,
limited to the notebook namespace `rag:*`; the rest of the wiki is not
reachable. Never connect ChatGPT through the `full` binding that Claude
Code and Copilot CLI use, because `full` can read the whole wiki.

## Licence

MIT, see `LICENSE`.
