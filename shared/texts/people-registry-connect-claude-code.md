The user signs in once. Tell them these steps; you cannot do them yourself:

1. Ask an administrator of the site to turn the access on under Membership > Settings > AI
   agents, and for a WordPress account with only the role "AI agent". Other accounts,
   administrators too, are refused.
2. In Claude Code, open `/mcp`, choose `people-registry` and then "Authenticate". In the browser,
   sign in with the agent's account and choose "Allow".

If `people-registry` is not in the list, the site's address is missing:
`/plugin configure people-registry-claude-code`. If it failed, the address is wrong or the
access is off.
