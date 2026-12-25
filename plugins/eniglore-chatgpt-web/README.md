# eniglore-chatgpt-web

EnigLore Notebook for **ChatGPT in a browser** (chatgpt.com). For the ChatGPT
desktop app, see `eniglore-chatgpt-desktop`.

It gives ChatGPT three skills for **EnigLore Server** (formerly RagbitD), your
personal knowledge notebook:

- `eniglore-notebook`: the notebook policy (search before non-trivial work,
  write useful notes, never write secrets);
- `eniglore-search`: find and read notes;
- `eniglore-contribute`: write and update notes.

**It holds only skills and connects nothing.** You register the server in
ChatGPT yourself, and the skills use it by its name, `eniglore-server`. A
plugin that declares a server cannot be installed on chatgpt.com: ChatGPT
marks it as desktop only.

## Requirements

- A ChatGPT account that can add a custom MCP server on chatgpt.com.
- An EnigLore Server with OAuth, and the secret of its ChatGPT binding. Ask the
  server's owner. The binding's wiki account must be limited to `rag:*`.

## Install

**1. Register the server.** In **Plugins**, choose **Add custom MCP server**:

- Name: `eniglore-server`
- URL: `https://HOST/PATH`, your server's address
- Authentication: OAuth. If asked for the client mode, choose CIMD and leave
  the registration URL empty.

Accept the risk warning. On EnigLore Server's consent page, enter the binding's
secret and approve. ChatGPT now has the tools `knowledge_search`,
`knowledge_get` and `knowledge_contribute`, in a plugin it generated for the
server.

**2. Add the skills.** In a chat, send ChatGPT this prompt, with REPOSITORY-URL
replaced by `https://github.com/enigtech-labs/marketplace`:

```text
From the GitHub repository REPOSITORY-URL, take the three skills in
plugins/eniglore-chatgpt-web/skills (eniglore-notebook,
eniglore-search, eniglore-contribute) and add them to my existing EnigLore
plugin, the one you generated for the eniglore-server MCP server. Change only
the skills. Keep the plugin's manifest, app connection and sign-in as they
are, and don't create a second plugin.
```

If ChatGPT cannot read the repository, attach the three `SKILL.md` files and ask for the same.

**3. Check.** The plugin's page lists three skills. In a new conversation, ask:
"Use the eniglore-search skill to find my notes about TOPIC."

| Route | Status |
|---|---|
| Adding the three skills to the generated plugin | Verified 2026-12-23 on a personal account: the skills were listed and search worked |
| ChatGPT using the skills without being asked | Not verified |
| Installing this package alone, or through a workspace's marketplace import | Not verified |

ChatGPT asks you to confirm each write unless you allow writes for the
conversation.

## Update

Send the prompt of step 2 again. You don't need to sign in again.

## Uninstall

1. Remove the EnigLore plugin in **Plugins**.
2. Ask the server's owner to **revoke** the ChatGPT binding's grants. Removing
   the plugin does not revoke them.

## Troubleshooting

| You see | Do this |
|---|---|
| "Open in desktop app" | You installed `eniglore-chatgpt-desktop`. Remove it and follow the steps above |
| An error that an app-backed plugin must keep its configuration | ChatGPT tried to change the manifest. Ask it to change only the skills |
| ChatGPT says your EnigLore notebook is not connected | Check that the server is connected in **Plugins** and turned on in the conversation |
| Two EnigLore plugins | Keep the one that has the server; remove the other |

## Privacy

ChatGPT runs on OpenAI's servers. Every page and excerpt it reads from the
notebook is sent to OpenAI and handled under your account's data settings. So
ChatGPT gets its own binding, limited to `rag:*`. Never use the `full` binding of
your command-line agents: it can read the whole wiki.

## Licence

MIT, see `LICENSE`.
