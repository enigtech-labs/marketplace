**If the notebook is not available, tell the user; never skip it silently.**
Say it once per conversation, at the start of your reply, then go on with the
rest of the task:

- **The `eniglore-server` tools are missing:** the server is not set up or was removed,
  or it is turned off for this conversation. Say: "Your EnigLore notebook is not
  connected, so I can't search or save notes. In ChatGPT, open **Plugins** and check
  that the MCP server `eniglore-server` is there and turned on. If it is not, choose
  **Add custom MCP server**, enter your EnigLore Server's address with OAuth, and
  sign in."
- **The tools are there but a call fails:** say that the notebook did not answer,
  give the error in one line, and suggest signing in again under **Plugins** if it
  is a sign-in error.

Never answer as if you had searched the notebook. If you had a note to save, say
that it was not saved and show its title and text, so the user can keep it.
