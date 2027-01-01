# Contributing

For a larger change, open an issue first.

| Folder | What it is |
|---|---|
| `plugins/<id>/` | One complete plugin each |
| `shared/` | Texts and the folder-sync client that the `eniglore-*` plugins copy, and the skill of the People Registry plugin |
| `catalog/plugins.json` | The plugins, the client each is for, and old names of Claude Code plugins (`renames`; never remove an entry) |
| `script/` | `generate.py` and `validate.py` |
| `test/` | Tests; no network, no plugin client needed |
| `doc/` | What each client reads |

Do not edit these by hand; `script/generate.py` writes them:

- `.claude-plugin/marketplace.json`, `.github/plugin/marketplace.json`, `.agents/plugins/marketplace.json`,
  `.cursor-plugin/marketplace.json`
- in the `eniglore-*` plugins: the policy, the search, contribute and notebook skills, and
  `eniglore-folder-sync.py`
- in `people-registry-claude-code`: the skill `families`

## Make a change

1. Edit the plugin, or `shared/` for a text that several plugins have.
2. Raise `version` in the manifest of every plugin that changes. Clients update by version;
   without a higher one the change does not reach them.
3. Run `python3 script/generate.py`.
4. Run `sh test/run.sh`. It needs Python 3.11 or newer, `pytest` and `jsonschema`.
5. Open a pull request against `main`.

Clients install from `main`, so a merged pull request is a release.

Never commit passwords, keys, tokens or the address of a private server. Examples use
`example.com` and `example.org`.
