# Changelog

## 0.3.6 (2026-12-28)

- `/pm-deslop:deslop example` runs the sample draft
- With no Python 3.10 or later, the skill asks to install it

## 0.3.5 (2026-12-27)

**Run `check` again on texts you already checked:** the fact checks refuse changes they used to pass.

- A size limit turned is refused: "smaller than 20 MB" into "larger than 20 MB", "5 days or less" into "5 days or more". "20 MB or smaller" said as "at most 20 MB", and "no larger than 20 MB" as "up to 20 MB", now pass
- An exception cut from "all", "every" or "any" is refused: "All plans except the trial plan" turned into "All plans"
- "Unless" turned into "if" is refused, and "unless the monitor is muted" said as "if the monitor is not muted" or "except when the monitor is muted" passes
- "Some" turned into "most" is refused
- `fix` turns "prior to 2.0" into "before 2.0", and `check` no longer refuses that
- A word in `known_names` counts inside a sentence too, also when it is a frequent word ("Free", "Mark")
- A lost "at least v3.2" is printed as it was written, not as "vv3.2", and "at least version 3.2" not as "version version 3.2"
- The example company in the hype-opener rule is now Brightwater Labs
- [What the fact checks read](docs/fact-checks.md) names more of what still gets past them, and the plugin's description no longer says the receipt "proves" every fact is there

## 0.3.4 (2026-12-27)

**Run `check` again on texts you already checked:** the fact checks refuse changes they used to pass.

- A limit lifted or added is refused: "Only owners can change the plan" turned into "Anyone can change the plan" or "Owners can change the plan", "Some plans" into "All plans", and each the other way round. An "only" inside a sentence that is cut ("You can only export CSV files") is a warning, and a filler "only" says nothing
- "Before" a clock time, a weekday or a month turned into "after" it, or back, is refused. The same turn around an event ("before the migration") is a warning
- Quarters and halves in words are read: "the second quarter of 2027" is "Q2 2027", and turned into the third quarter it is refused
- "Prior to 3pm" said as "before 3pm" passes
- [What the fact checks read](docs/fact-checks.md) lists what these checks still miss

## 0.3.3 (2026-12-22)

- A "not" added to "all", "every" or "always" is refused: "All plans include SSO" turned into "Not all plans include SSO"
- A hedge cut whole is refused: "Not all plans include SSO" turned into "Plans include SSO". "Only some plans", "most plans" and "all plans except Free" still pass, and each refusal prints its own `--allow-drop` flag
- The `/deslop` skill and the `auto` hook no longer hold back a warning to keep the reply to one line: a fact check that did not run, or a point that was dropped, gets a line of its own under the text
- Number checks end a sentence the way they did before 0.3.2: a list mark such as "3." at a line end is no longer a lost number, and an invented count is no longer passed because the source has a date with that number
- Speed tests: a slow machine no longer fails them, a step slower than linear still does

## 0.3.2 (2026-12-22)

Fixes from a full review: changed facts that passed, `fix` edits that broke text, and copies the gate misread.

**Run `check` again on texts you already checked.** Receipts now compare case, and older ones are not read.

- Fact checks see more changes: scale, percent, currency after the number, comparison signs, billing terms, spelled numbers, slash dates, and names with accents or a lower-case first letter
- "Not all", "not every" and "not always" that lose their "not" are refused
- `verify` refuses a quarter or half whose year changed, though the old year stands elsewhere
- A date several items share, given to fewer of them while another date gains one, is listed under CHECK THESE BY HAND
- `fix` leaves an em dash it cannot read alone, changes a pair of dashes together, keeps `iOS` and `npm` as written, and never touches code, link targets or a quotation that wraps over a line end
- `fix --lines` changes only those lines, and each line keeps its own line end
- `allow` clears `scene-opener`, and prints an error on a rule with no phrase to match
- The learning loop archives old hits instead of deleting them, and gives each learned phrase its own rule name
- A `config.json` that cannot be read is named by every command, and `check` writes no receipt until it is fixed. A byte order mark in it is fine
- A failed `check` removes the receipt an earlier check wrote for the same text. Receipts no longer keep the words of `--grew` and `--allow-drop`
- The gate reads more shapes of a clipboard copy, and no longer refuses a checked file copied with `cp`, `dd` or `install`
- `auto` holds a gated file written again after the pass, and one written after any slash command that does not name deslop
- The hooks pass over a Python older than 3.10 when a newer one is there
- The `/deslop` skill checks a budget the fact list lifted with `--floor 0 --cap`, not `--draft`

## 0.3.1 (2026-12-19)

Tighter without clipping, and clear on what the reader must do.

- Short means fewer points, never clipped fragments. Every line keeps its subject and verb; when no point can go, the text stays a few words over the budget
- Who helped with the work is a frame, and so is how a tool works when told to someone who uses it
- An item the reader must act on says what to do and where. A workaround says it is one, and until whose fix

## 0.3.0 (2026-12-19)

The budget makes room for every fact, the cap has no slack, and the skill keeps more of what a cut used to lose.

- `budget --facts N|FILE` takes the fact list: the budget is never under 8 words a fact, so a cap made for a short message cannot push facts out of a long one
- `budget` counts the whole text, quotes included, as a reader sees it
- `verify --kind`, `verify --cap` and `check --kind` fail a text over the cap, with no 10% slack. `budget` prints the `--cap` to use
- `ai-vocab` flags "championing" and "championed". The noun "champion" stays plain
- `auto`: a message to an agent (SendMessage, an Agent or Task brief) is not outbound, so a turn that only briefs agents is not held. Task notifications and system reminders are not prompts. A slash command is read as typed, so its wrapper's word "message" no longer reads as a send ask
- The `/deslop` skill: an ask that names its cut ("cut the filler") is that cut only. The fact list goes to the finest grain and holds limits, negatives, who does the work and the reason for an ask, in the source's own words. A number is the point or the proof: a proof in a summary becomes the claim. Who approved or found the work is a frame, and so are ticket ids and other customers' names for an outside reader. A teammate's quote stays word for word. A table keeps every cell. Titles say what happened to the reader's things. A draft that answers sources is checked against the sources alone. The final text never lists what was left out

## 0.2.0 (2026-12-18)

Cut to a measured length and to your voice, and run the pass without being asked.

- `deslop.py budget FILE` prints the most words a rewrite of a draft may keep. The draft target is 40% of the prose words by default (`draft_target` in `config.json`). A model cannot count its own words, so the number comes from the script
- `verify --draft` and `check --draft` set the floor to 100 minus the draft target, so a rewrite of a draft someone else wrote must reach the target
- Voice profile: `voice_profile` in `config.json` names a markdown file you build from text you sent. `deslop.py voice` prints it, and `deslop.py voice measure FILE...` prints the numbers it starts from: words per text and per sentence, punctuation per 100 sentences, sentence openers, most used words. [docs/voice.md](docs/voice.md) has the method and a made-up example
- The `/deslop` skill: a draft is cut to the budget, written fresh from a list of its facts in your voice; frames the reader does not need (who asked, where a fact is recorded, a recap of what the reader saw, a self-introduction, courtesy lines, a hype title) are cut whole and named with `--allow-drop`; evidence and a quote's attribution stay; whole sentences go before words; the reply is the final text with one line at most under it
- Automatic de-slop, the `auto` option, off by default: an ask for text to send gets a line telling Claude to run `/deslop` on it, and such a turn is held once when the pass did not run ([docs/auto.md](docs/auto.md)). A new `UserPromptSubmit` hook, `run.sh prompt`, which exits before Python while the option is off
- `fix` deletes a lone "Certainly!", "Sure!", "Absolutely!", "Of course!", "Great question!" or "Good question!" at a sentence start and keeps the sentence after it. `chatbot-opener` also flags "Good question!"
- New opt-in rules, off by default: `semicolon` (not "TL;DR" or an HTML entity), `exclamation` (greetings and title lines allowed) and `exclamation-any`
- `verify`: a hype title on any line ("Group By Is Here!") is a Title Case line, so cutting it no longer reports "By Is Here" as a lost name. A word in it counts as a name unless it is ordinary twice over: a frequent word and also written in lower case in the text or a stock title word, so "Welcome Rose Park Today!" still counts
- Word caps per kind of text: `caps` in `config.json` (message, email and status 80, post and section 90 by default; set your own). `budget --kind K` prints the lower of the cap and the draft target; `verify --kind K` and `check --kind K` fail a text more than 10% over its cap, whatever the floor. `--cap N` sets one for a single run
- `verify`, `facts` and `check` note a weekday that does not match its date ("Tuesday the 6th" when the 6th is a Wednesday), as WEEKDAY DOES NOT MATCH THE DATE. It never blocks; the skill keeps the text and asks which is right
- The `/deslop` skill counts the budget once, on the first full draft; the budget caps frames and filler, never facts; a link or docs line goes before the ask, never under it

## 0.1.1 (2026-12-10)

- `hooks/run.sh` works on bash 3.2, the bash macOS ships

## 0.1.0 (2026-12-08)

- First release: lint, score and fix AI voice, the fact checks, the learning loop and the send gate
