# Config

`~/.deslop/config.json` (move the folder with `DESLOP_HOME`, or point at another file with `DESLOP_CONFIG`). Every key is optional. [examples/config.json](../plugins/pm-deslop/examples/config.json) has a full one.

| Key | Default | Meaning |
| --- | --- | --- |
| `pass_mark` | `80` | Score a text needs, with no error-level finding, to pass |
| `max_sentence`, `max_bullet` | `30`, `40` | Word limits |
| `disable` | `[]` | Rules to skip |
| `allow` | `{}` | `{"rule": ["regex"]}`: a match whose text matches is cleared. It covers the phrase and pattern rules and `scene-opener`. The other structural rules (`long-sentence`, `even-length` and the like) and `names` have no phrase to match, so naming one prints an error: put it in `disable` instead |
| `rules_files` | `[]` | More rule files |
| `presets` | `[]` | Rule presets shipped in `rules/presets/`: `["strict"]` turns on the bullet rules and the broad AI-tell rules, and makes two em dashes an error |
| `names` | `[]` | Name sets: `{"canonical": "...", "aliases": ["..."], "case_sensitive": false, "note": "..."}` |
| `known_names` | `[]` | Names the fact checks count even at the start of a sentence |
| `floor` | `0` (off) | Percent of prose words a rewrite must cut. Set `15` for a house style where every pass must shorten the text; a targeted edit then needs `--floor 0` |
| `draft_target` | `40` | The most a rewrite of a draft someone else wrote may keep, as a percent of its words. `budget` prints the word count it allows; `verify --draft` and `check --draft` fail a cut that keeps more. When `budget --facts` lifts the budget over this target, check with the `--floor 0 --cap N` it prints, not `--draft` |
| `caps` | `{"message": 80, "email": 80, "status": 80, "post": 90, "section": 90}` | The most words each kind of text may hold. `budget --kind K` prints the lower of the cap and the draft target; `verify --kind K` and `check --kind K` fail a text over its cap, counted on the whole text, whatever the floor. `budget --facts` lifts the budget to 8 words a fact when the cap is too small for the fact list. Plain defaults: set yours from the longest texts you sent of each kind (`deslop.py voice measure`). Add a kind by name; `0` turns one off. `--cap N` sets one for a single run |
| `voice_profile` | empty | Path to your [voice profile](voice.md). `deslop.py voice` prints it; the `/deslop` skill reads it before a rewrite |
| `auto` | `false` | [Automatic de-slop](auto.md): an ask for text to send gets a line telling Claude to run `/deslop` on it, and such a turn is held once when the pass did not run |
| `accepted_paths` | `[]` | Files or folders of your own writing, for the learning loop |
| `learn` | see below | `max_phrase_words` 4, `expire_days` 90, `retire_overrides` 3, `retire_rate` 0.5, `retire_min_hits` 10, `retire_min_days` 3, `window_days` 90, `major_levels` `["error"]` |
| `require_facts` | `false` | `check` writes a receipt only when a fact check ran (`--before` or `--source`), and the gate accepts only such receipts |
| `receipt_days` | `30` | Receipts older than this are removed when a new one is written, at most once a day |
| `gate`, `lint_hook`, `auto`, `send_tools`, `gate_paths`, `min_words`, `stop_blocks`, `extensions` | | Hook settings, below |

In Claude Code, set the plugin options in `/config` or under `pluginConfigs["pm-deslop@pm-deslop"].options` in `settings.json`.

How plugin options and `config.json` combine: Claude Code hands options to the hooks as `CLAUDE_PLUGIN_OPTION_<KEY>`. An option at its default never overrides `config.json`: pm-deslop ignores an option whose value equals its default, and `config.json` decides that key. An option you set to anything else wins over `config.json`. To turn off what `config.json` turns on, change `config.json`.

Claude Code hands the options to hooks only, not to a command Claude or you run. So with `pass_mark` set as an option, the `/deslop` skill and the gate's messages add `--pass-mark` to `check`, and the gate takes no receipt whose score is under it. `disable`, `max_sentence_words` and `max_bullet_words` set as options reach the lint hook only; put them in `config.json` for `check` to follow them too.

| Option | Default | Meaning |
| --- | --- | --- |
| `lint_hook` | `false` | After each Write or Edit of a prose file, hand the findings on the changed lines to Claude. Never blocks |
| `gate` | `false` | Turn on the send gate and the stop gate |
| `auto` | `false` | Turn on [automatic de-slop](auto.md) |
| `send_tools` | `(?i)^mcp__(?!.*__(?:(?!(?:send\|post\|reply\|publish\|forward\|create\|add\|update\|edit\|draft\|schedule)[_-])[a-z0-9]+[_-])?(?:get\|list\|read\|search\|fetch\|find\|query)(?:[_-](?!.*__)\|$)).*(send\|post(?!gres\|hog\|man)\|reply\|publish\|comment\|message\|forward\|canvas)` | MCP tool names the gate treats as a send (send, post, reply, publish, comment, message, forward, canvas); a tool whose own name opens on a read verb (get, list, read, search, fetch, find, query), after its service's name or not, is left out, and a server named for Postgres, PostHog or Postman is not a send word. A read word in the server's name, or after a verb that sends (`send_list_message`), leaves nothing out |
| `gate_paths` | empty | Prose files Claude writes here need a receipt before the turn ends. Empty, the stop gate holds no file; set `*/drafts/*` to hold every file under a `drafts/` folder |
| `min_words` | `20` | Shorter outbound text is not gated |
| `pass_mark`, `max_sentence_words`, `max_bullet_words`, `disable`, `extensions` | | As above. The option `max_sentence_words` sets the config key `max_sentence`, and `max_bullet_words` sets `max_bullet` |
