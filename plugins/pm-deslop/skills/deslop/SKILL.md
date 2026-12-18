---
name: deslop
description: Cut a draft hard and strip the AI voice, check its facts against the original and the sources, then write the receipt the send gate checks. The receipt proves every fact is still there and nothing new was invented; moved values are flagged for a human, best effort, with the known gaps listed. Use for /deslop, "deslop this", "de-slop", "tighten this", "make it shorter", "does this sound like AI", "check this before I send it", "was this checked?", and whenever the user corrects a word or phrase you wrote ("don't say X", "stop writing X", "say Y instead") or hands back an edited version of your draft.
---

# deslop

The tool is `${CLAUDE_PLUGIN_ROOT}/scripts/deslop.py` (Python 3.10+, standard library only). If that variable is empty, the script sits two folders up from this file, in `scripts/`. Run it with the first of `python3`, `python` or `py -3` that works. Below, `deslop.py` means that command.

## Cut a draft

First decide whose text it is. A draft someone else wrote (an AI draft, text you or a skill wrote in this session, a template, a teammate's text the user hands over to cut) is cut to the draft target: at most 40% of its words unless the config's `draft_target` says otherwise. Chat, email and ticket text too: there is no short-text exception for a draft. The user's own text, lines they wrote and did not hand over, is not cut to a target: change only what they asked for.

1. Pick the target: the file the user named, the file you just wrote, or pasted text (write it to a file first).
2. Copy it to a before file, for example `draft.before.md`. The fact checks compare against it.
3. Their voice. Run `deslop.py voice`. When it prints a profile, note its opener and closer for this kind of text, its sentence length, the words they use and never use, and its checks list, and read 3 to 5 of its example texts of the same kind (a chat post, an email, a status, a doc section), picked by kind, never by topic. Match register and sentence shape; never copy content or phrases from the examples. No profile: write plainly, and do not guess a voice.
4. For a draft, get the budget: `deslop.py budget <file> --kind <kind>`, the kind being `message`, `email`, `status`, `post` or `section` (or another the user's config `caps` names; the length the user asked for goes in `--cap N`). It prints the input's words and the most the new text may hold: the draft target or the kind's cap, whichever is lower. You cannot count your own words reliably, so the number comes from here. Write to it, not near it. Count the budget once, on the first full draft; never budget a rewrite of your own rewrite again (a target of a target drops facts). The budget caps frames and filler, never facts: when every frame is out and the text is still over it, keep the facts and cut repeated words first (a noun or name said twice, "please", a qualifier the reader assumes, a title that repeats the first line).
5. For a draft, write fresh from the facts. Editing line by line keeps the draft's voice. Instead:
   - List every fact the reader needs, one line each: numbers, dates, names, links, owners, asks, risks
   - List the frames (below), with the names or numbers that go with each
   - Put the draft away and write the text from the fact list alone, in the user's voice, within the budget: the point first, end on the ask or the next step, and stop. A link, a docs line or contact details go before the ask, never under it
   - `--allow-drop` takes only names and numbers on the frame list. A fact from the draft or the sources that the reader acts on is never added to it later to pass the check: put it back
   - Run `deslop.py budget` on the new text. Its "Input" count must be at most the budget; over it, cut a whole sentence and count again
6. Run `deslop.py fix <file>`. It applies only swaps that cannot change meaning, and skips any fix that would drop a number or a name.
7. Run `deslop.py <file>` and fix every finding by hand:
   - Keep every fact, number, name, id, link and quote the reader needs
   - Leave words inside double quotes and `>` blockquotes as they are
   - For `vague-quantifier`, `vague-subject` and `weasel`, get the real count or source. If you do not have it, write `[NEED SPECIFIC: what is missing]` and list it for the user. Never invent one
   - For `long-sentence` and `long-bullet`, split at the joint; do not cut content to get under the limit
   - `semicolon` and `exclamation`, when the user turned them on, are fixed, not argued: two sentences or a comma; "!" only where the rule allows it
8. Tighten: the fewest words that keep the meaning. Every line must make sense on its own to the reader. Cut hard: the reader must never spend more effort on the text than it took to write. For a reply or comment, run the swap test: if a line would read just as well under someone else's post, cut it or replace it with what only this writer knows.

### What to cut whole

What the reader already knows or never needed is not a fact to keep; it is a frame around one. Cut it whole, and name each name or number that goes with it with `--allow-drop` in the check:

- Who asked for the work, and a pointer to where a fact is recorded ("as announced in", "per the ticket", "as noted in the tracker"): the reader can find it, and the fact stands without it
- A recap of what the reader saw, did or asked for, such as a status's done list sent to the manager who watched it ship
- A sender's introduction and credentials in a first note, unless the ask is a cover letter or a CV
- Background, scene-setting, why the work is important, and a coined label (say the plain words for what it is)
- Stock courtesy lines: offers to fit the reader's schedule, thanks for their time, "looking forward", a sign-off beyond the name. An ask keeps its who: "questions to me or Dana" keeps the name
- A title or opener that repeats the draft's hype title ("Group By Is Here!"): open on the news

Never a frame: a number, date, name, link, owner or ask the reader acts on, and the evidence a claim rests on ("3 accounts asked on calls" keeps "on calls", because it says how we know). A quote keeps its attribution: who said it with their role, where and when.

How to cut:

- Cut whole sentences before words. Under a tight budget, trimming words from every sentence does not get there and leaves clipped fragments. Fewer points, each a plain sentence
- The opener is the one the voice profile names for this kind of text. A why section (a spec, a ticket, a pitch) with none named starts with the outcome for the customer, then the evidence; never with the problem alone or who asked
- The user's house format for this kind of text wins over the draft's form: a header case, a greeting, a bullet marker. Otherwise keep the input's form: prose stays prose, a list stays a list. Never turn sentences into bullets or bullets into a table to save words

9. Run the check, naming every file the facts come from. For a draft, add `--draft`: the cut must reach the draft target. Add `--allow-drop "<exact text>"` for each name or number that went with a frame:

   ```bash
   deslop.py check <file> --before draft.before.md --source <each source file> --draft --kind <kind>
   ```

   - `--kind` fails a text more than 10% over the kind's cap, whatever the floor: facts left is no reason to run long. Write it again from the fact list, one plain sentence per fact, then cut repeated words
   - `WEEKDAY DOES NOT MATCH THE DATE`: keep the weekday and the date as the source has them and ask the user which is right, in the one line under the final text. It does not block the receipt

   - On a LOST or ADDED fact, put the real fact back or take the invented one out
   - When a fact was cut or changed on the user's word, rerun with the `--allow-drop` flags check printed for it, and tell the user
   - Without `--before` or `--source` no fact check runs: check prints `facts: NOT RUN` and the receipt is lint only. Tell the user so
   - Read each line under CHECK THESE BY HAND; fix it or tell the user it is right. These never block the receipt and need no `--allow-drop`
   - A pass means no checked fact was lost or invented, not that the text is true: the check reads words, not meaning
   - The cut floor is off unless the user's config sets `floor`. When it blocks a targeted edit the user asked for, rerun with `--floor 0` and tell the user; when they asked you to add content, pass `--grew "<their ask>"`. Never cut a sentence they did not ask you to cut to clear the floor
   - `--draft` fails a cut that keeps more than the draft target. Cut a whole sentence and run again, two more passes at most, then tell the user the count
10. Fix what it lists and run check again until it writes a receipt. When the voice profile has a checks list, run it on the final text yourself and fix each miss first. Then hand over or send that exact text. Any edit voids the receipt.
11. Show the final text, then one line at most: where it is saved, the frames you dropped with `--allow-drop`, or a question only the user can answer. No cut report, no word counts, no options, unless the user asks for them.

Never game the check to get a receipt. A receipt means the text passed, not that you found a version the checks cannot see:

- Never put back, move or reword slop you cut (a scene opener, a filler phrase, a flagged word) so that check stops seeing a lost fact or a finding. A sentence moved to where a rule no longer fires is still slop
- When check reports a LOST name or fact for a word that is no fact (cut slop such as "AI" in "In the age of AI", or an ordinary word capitalised for its place such as "Attendees"), keep the cut and rerun with `--allow-drop "<that word>"`, one word or name per flag, never a whole sentence. Tell the user each word you dropped and why
- A turned yes/no cell is cleared by its full row label as check prints it (`--allow-drop "custom domains"`), and that flag clears that row only: "Custom roles" turned too still refuses. A turned negated sentence is cleared by its verb and object as printed (`--allow-drop "support sso"`); pass one flag per claim the user asked to change. The bare verb clears nothing there: only the flags check printed clear their own claims. Pass only the flags for changes the user asked for
- A real fact the check reports as LOST goes back in. If you are unsure which it is, ask the user

When the gate is on, a send or a clipboard copy of text with no receipt is denied. So is ending your turn while a file you wrote under the gated paths has none. A copy that runs the text through a filter (`sed`, `awk`, `head`, `-replace`) is denied even when the file has a receipt: copy the checked file itself. Run check; do not route around the gate.

## Learn from a correction

When the user corrects wording you wrote, log it before you go on. A check that failed and that you fixed in the same run (a fact put back, a frame named with `--allow-drop`) is the check working, not a correction: log nothing for it.

```bash
deslop.py learn add --phrase "<the words they did not want>" --quote "<their words, verbatim>" --say "<what they want instead>"
```

- `--phrase` is the short wording, 4 words at most, not the whole sentence
- Add `--rule` when they state a standing rule ("never", "always", "stop using")
- The command says when it refuses a phrase (too long, only stopwords, a single short word, a common word in any form alone or with stopwords such as "we use", fires on their own accepted text, already caught) and why; for a common word, log the phrase it sat in. Filler words such as "actually" or "just" can be learned alone

When the user hands back an edited version of your draft:

```bash
deslop.py learn diff <your draft> <their version> --add
```

This logs their short voice edits and saves their version as accepted text. When they say a flagged phrase is fine, record it: `deslop.py learn override --rule <rule name>`. `deslop.py learn review` lists every learned rule on one line each; `deslop.py learn drop --phrase "<x>"` removes one for good. When deslop says it wants to turn off a major rule, ask the user retire or keep, and on their answer run `deslop.py learn retire --rule <name>` or `deslop.py learn keep --rule <name>`; never run either without their answer.
