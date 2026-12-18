# Your voice profile

A voice profile is one markdown file that says how you write, measured from text you sent. The `/deslop` skill reads it before a rewrite, so a cut draft sounds like you and not like a cleaned-up model. Without one, the skill writes plainly and does not guess a voice.

Set its path in `~/.deslop/config.json`:

```json
{"voice_profile": "~/writing/voice-profile.md"}
```

`deslop.py voice` prints it. That is the command the skill runs.

## Build one from your sent writing

Use text you sent to people, not notes to yourself and not chat with an assistant: those are not the register you send in.

1. Collect 20 to 40 texts you sent, by kind: chat posts, emails, status updates, doc or spec sections. One text per file, in a folder per kind. Take them from your sent mail, your team chat and your docs. Leave out anything you did not write yourself, and anything private you would not paste into a prompt.
2. Measure each kind:

   ```bash
   deslop.py voice measure chat/*.md
   deslop.py voice measure email/*.md
   ```

   It prints words per text, words per sentence (median, 90th percentile, longest), punctuation per 100 sentences (em dash, semicolon, exclamation, question, colon, parenthesis, spaced hyphen), the words your sentences open on, and your most used words with the frequent English words left out.
3. Set your word caps from the same numbers: the longest text of each kind you sent goes in `caps` in `config.json` (`{"caps": {"email": 60, "post": 70}}`), and `budget --kind` and `verify --kind` hold a rewrite to it ([Config](config.md)).
4. Write the profile from those numbers. Read your texts too, for what the numbers cannot see: how you open and close each kind, how you greet, how you ask, what you never say. Keep it to one screen.
5. Add 3 to 5 short examples per kind, copied from your texts with names, customers and numbers swapped for made-up ones. The skill picks examples by kind, never by topic, and matches their shape, not their content.
6. End with a checks list: the few things a rewrite must get right, each one a line you can check on the final text.

Turn on the rules that match your numbers. If you use almost no semicolons or exclamation marks, the opt-in `semicolon` and `exclamation` rules flag them ([Opt-in rules](rules.md#opt-in-rules-and-the-strict-preset)). A word you never use can go in your own rules file as a term, or you can let the learning loop learn it from your corrections ([Learning](learning.md)).

Remeasure when your writing changes, or after a few months. The profile is yours: it lives outside the plugin and is never sent anywhere.

## Example

All of it is made up. A full file is in [plugins/pm-deslop/examples/voice-profile.md](../plugins/pm-deslop/examples/voice-profile.md).

```markdown
# Voice profile

Measured over 32 texts I sent: 14 chat posts, 11 emails, 7 status updates.

## Measured
- Words per sentence: median 11, 90th percentile 19
- Chat post: median 45 words. Email: median 60 words. Status: median 70 words
- Per 100 sentences: colon 9, question 6, parenthesis 3, exclamation 2, semicolon 0, em dash 0

## Shape
- Chat post opener: the news in the first sentence, no greeting, no title
- Email opener: "Hi <name>," then the ask in the first sentence
- Closer: the ask or the next step, then stop. No sign-off line beyond my name
- Sentences joined with "and" or "so", rarely "however"

## Words
- I use: ship, fix, owner, by Friday, heads up
- I never use: excited to share, leverage, journey, circle back

## Examples
Chat post: "Exports now finish in 4 minutes, down from 19. Nothing to change on your side. Questions to Dana."
Email: "Hi Sam, can you approve the 3 EU regions by Thursday? The cost is in the sheet, row 12."

## Checks
- The point is in the first sentence
- No sentence over 20 words
- No semicolon, no em dash
- Ends on the ask or the next step
```
