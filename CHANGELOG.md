# Changelog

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
