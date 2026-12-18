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
- `verify`: a hype title on any line ("Group By Is Here!") is a Title Case line, so cutting it no longer reports "By Is Here" as a lost name. A word in it that is no ordinary word still counts

## 0.1.1 (2026-12-10)

- `hooks/run.sh` works on bash 3.2, the bash macOS ships

## 0.1.0 (2026-12-08)

- First release: lint, score and fix AI voice, the fact checks, the learning loop and the send gate
