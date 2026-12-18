# Voice profile

A made-up example. Build your own from text you sent: docs/voice.md in the repo.

Measured over 32 texts I sent: 14 chat posts, 11 emails, 7 status updates (`deslop.py voice measure`).

## Measured
- Words per sentence: median 11, 90th percentile 19, longest 31
- Chat post: median 45 words, longest 90. Email: median 60 words. Status: median 70 words
- Per 100 sentences: colon 9, question 6, parenthesis 3, exclamation 2, semicolon 0, em dash 0
- Sentence openers: "we" 14, "the" 11, "I" 9, "can" 4

## Shape
- Chat post opener: the news in the first sentence, no greeting, no title
- Email opener: "Hi <name>," on its own line, then the ask in the first sentence
- Status opener: what changed since the last one, in one line
- Closer: the ask or the next step, then stop. No sign-off line beyond my name
- Sentences joined with "and" or "so", rarely "however"
- Lists only for three or more parallel items; prose otherwise

## Words
- I use: ship, fix, owner, by Friday, heads up, sheet
- I never use: excited to share, leverage, journey, circle back, deep dive, game-changer

## Examples

### Chat post
Exports now finish in 4 minutes, down from 19. Nothing to change on your side. Questions to Dana.

Heads up: the staging database is read-only from 6 pm to 8 pm tonight for the upgrade. Deploys wait until it is back.

### Email
Hi Sam,

Can you approve the 3 EU regions by Thursday? The cost is in the sheet, row 12. If the number is off, tell me and I will redo it with Priya.

Alex

### Status update
Since last week: the export fix shipped on Tuesday and the error rate is down from 2.1% to 0.3%. Next: the retry queue, owner Omar, due March 14. Blocked on nothing.

## Checks
- The point is in the first sentence
- No sentence over 20 words
- No semicolon, no em dash, at most one exclamation mark and only in a greeting
- Every number has its unit and what it counts
- Ends on the ask or the next step
