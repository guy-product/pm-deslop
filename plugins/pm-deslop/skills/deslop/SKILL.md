---
name: deslop
description: Cut a draft hard and strip the AI voice, check its facts against the original and the sources, then write the receipt the send gate checks. The receipt says every fact the check reads is still there and none was added; it reads words, not meaning, and moved values are flagged for a human, best effort, with the known gaps listed. Use for /deslop, "deslop this", "de-slop", "tighten this", "make it shorter", "does this sound like AI", "check this before I send it", "was this checked?", and whenever the user corrects a word or phrase you wrote ("don't say X", "stop writing X", "say Y instead") or hands back an edited version of your draft.
---

# deslop

The tool is `${CLAUDE_PLUGIN_ROOT}/scripts/deslop.py` (Python 3.10+, standard library only). If that variable is empty, the script sits two folders up from this file, in `scripts/`. Run it with the first of `python3`, `python` or `py -3` that works. Below, `deslop.py` means that command.

The user's pass mark option is `${user_config.pass_mark}`. When that is a number other than 80, add `--pass-mark <that number>` to every `check` and `score`: the script does not see the option.

**No Python 3.10 or later?** Check before anything else. Ask the user with AskUserQuestion: "pm-deslop needs Python, which is not on this computer. Install it now?" On a yes, install it: Windows `winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements`; Mac `brew install python`, or the installer from python.org when there is no brew; Linux the system's package manager. Then go on with what they asked. A new install is often not on this session's PATH: run it by its full path. On a no, stop and say what cannot run. On Windows, a `python` that prints "Python was not found" is a store stub, not Python.

Asked for the "example", or to try it: the files are in `${CLAUDE_PLUGIN_ROOT}/examples`. Run `deslop.py score before.md`, then `deslop.py check after-final.md --before before.md --source ticket-notes.md`. Show the draft, its score, the rewrite and the check's result, then ask for a draft of their own.

## Cut a draft

First decide whose text it is. A draft someone else wrote (an AI draft, text you or a skill wrote in this session, a template, a teammate's text the user hands over to cut) is cut to the draft target: at most 40% of its words unless the config's `draft_target` says otherwise. Chat, email and ticket text too: there is no short-text exception for a draft. The user's own text, lines they wrote and did not hand over, is not cut to a target: change only what they asked for.

An ask that names its cut ("cut the filler", "fix the tone", "just the opener") is that cut only: no budget, no rewrite, no new form. Every line that does work stays as it is, bold lead-ins and closing lines too. Each change is a phrase cut whole: a trend cut leaves no stray adjective behind. Filler is a repeat, or a phrase the reader already has: a number a chart, a table or an earlier line shows. A trend or aside that does not change the point is filler too ("up every quarter", "our most-used plan"). Check with `--floor 0` and `--allow-drop` for each number the cut took.

1. Pick the target: the file the user named, the file you just wrote, or pasted text (write it to a file first).
2. Copy it to a before file, for example `draft.before.md`. The fact checks compare against it.
3. Their voice. Run `deslop.py voice`. When it prints a profile, note its opener and closer for this kind of text, its sentence length, the words they use and never use, and its checks list, and read 3 to 5 of its example texts of the same kind (a chat post, an email, a status, a doc section), picked by kind, never by topic. Match register and sentence shape; never copy content or phrases from the examples. No profile: write plainly, and do not guess a voice.
4. For a draft, write the fact list first (step 5, its first bullet) to a file, then get the budget: `deslop.py budget <file> --kind <kind> --facts <fact list>`, the kind being `message`, `email`, `status`, `post` or `section` (or another the user's config `caps` names; the length the user asked for goes in `--cap N`). It prints the input's words and the most the new text may hold: the draft target or the kind's cap, whichever is lower, never under 8 words a fact. It counts the whole text as a reader sees it, quotes included: a quote is part of the length, so the prose around it gives the room. You cannot count your own words reliably, so the number comes from here. Write to it, not near it. Count the budget once, on the first full draft; never budget a rewrite of your own rewrite again (a target of a target drops facts). The budget caps frames and filler, never facts: when every frame is out and the text is still over it, keep the facts and cut repeated words first (a noun or name said twice, "please", a qualifier the reader assumes, a title that repeats the first line).
5. For a draft, write fresh from the facts. Editing line by line keeps the draft's voice. Instead:
   - List every fact the reader needs, one line each: numbers, dates, names, links, owners, asks, risks. Go to the finest grain: each item of a list (each use, each owner's action, each risk) is its own line. In a narrative or an argument the points are the facts: the claim that carries it, the decision, each gap or risk, what is set aside; a number that only proves a point is not a line of its own
   - Put on it the facts no check sees, the ones a cut loses first: limits and negatives (only for X, not Y, nothing lost), what is the same as what ("on the same schedule"), who does the work, and the reason given for an ask. Keep the source's own words for the specifics: a date as written (weekday included), a place in the product (a menu path, a filter, a tab), the scope word (all accounts, every Monday), the means (by email, in one click)
   - Write each fact whole: a cause keeps its mechanism ("an expired certificate blocked the gateway", not "a certificate issue"), a change keeps its before and after ("moved from the 1st to the 15th")
   - An instruction in the notes about the text ("don't mention the price") is a rule for you, never a fact: it does not appear in the text. Never add what the source does not say: no month, year or weekday it left out, no "one" or "all" it did not count
   - For a status, the done items the reader missed (they were out) are facts with their own line, never under Next; the ones they saw are frames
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

- Who asked for the work, who approved, found, reviewed or helped with it ("legal signed off", "the on-call engineer spotted it", "with Dan from the backend team" in a list of what the sender did), and a pointer to where a fact is recorded ("as announced in", "per the ticket", "as noted in the tracker"): the reader can find it, and the fact stands without it
- How a tool or setting works, where it lives or the role it needs, told to a reader who uses it: say what to change, not how it works
- A recap of what the reader saw, did or asked for, such as a status's done list sent to the manager who watched it ship
- A sender's introduction and credentials in a first note, unless the ask is a cover letter or a CV
- Background, scene-setting, why the work is important, and a coined label (say the plain words for what it is)
- Stock courtesy lines: offers to fit the reader's schedule, thanks for their time, "looking forward", a sign-off beyond the name. An ask keeps its who: "questions to me or Dana" keeps the name
- A title or opener that repeats the draft's hype title ("Group By Is Here!"): open on the news
- For a reader outside the company (a customer, release notes, a partner email): internal ticket ids, channels, tools and file names, and other customers' names. The reader cannot open them or should not see them

Never a frame: a number, date, name, link, owner or ask the reader acts on, and the evidence a claim rests on ("3 accounts asked on calls" keeps "on calls", because it says how we know). A quote keeps its attribution: who said it with their role, where and when. A teammate's words quoted with their name stay word for word, never paraphrased or dropped to save words; only the lead-in around them is cut.

A number is the point or the proof. The point stays: a date, a deadline, a target, a price, a count the reader plans with, a result they asked for. In a summary or a doc's opening, with the data in charts, tables or a later section, a number that only proves a claim becomes the claim. "Renewed on time: 64% in Q1, 41% in Q3" becomes "renewals keep slipping". Name it with `--allow-drop`. A count in words ("half the sample") or a dollar figure is a number too. Posts, emails, statuses and spec metrics carry no charts: their numbers are the point.

How to cut:

- Cut whole sentences before words. Under a tight budget, trimming words from every sentence does not get there and leaves clipped fragments. Fewer points, each a plain sentence
- Short means fewer points, never clipped fragments: every line keeps its subject and verb ("Snoozed findings reopen when the snooze ends", not "no closing and reopening"). When the budget is met only with fragments, drop a point the reader does not need; when none can go, stay over it and pass `--cap` with the words reached. A few words over is not a fail, a fragment is
- An item that needs the reader to act (connect, sign in, turn on, ask support) says what to do and where, from the sources given. A workaround says it is one, and until whose fix
- The opener is the one the voice profile names for this kind of text. A why section (a spec, a ticket, a pitch) with none named starts with the outcome for the customer, then the evidence; never with the problem alone or who asked. This holds when the draft opens on an incident or the history: the first sentence becomes what the customer should get, and the incident follows as the evidence
- What the reader must do before a date (a breaking change, an action on their side) comes first, ahead of news they only read
- A summary box (Summary, TL;DR, overview) is the problem, the decision and how, in a few plain sentences: no numbers, dates, examples or targets, which the sections under it hold. A doc that had one keeps one
- A side note (how AI was used, a method or credits line, a disclaimer) is one general line per point; a caveat names the kind of thing that went wrong, never who held which view
- A title or banner says in concrete words what happened to the reader's things, with the count ("We moved 3 of your 5 invoices to March"), never a slogan ("Billing that adapts"). A property of a system ("aligned with intent") becomes what the reader gets, in their terms
- A line that must fit a slot the user names (a table row, a banner, a button, a slide title) is one short sentence, at most about 12 words
- A narrative for a reader outside the team (a hiring panel, a board, a customer's executive), when the voice profile has no format for it: short paragraphs of short sentences, no bullets or bold lead-ins, the argument first, the decision in the first person
- The user's house format for this kind of text wins over the draft's form: a header case, a greeting, a bullet marker. Otherwise keep the input's form: prose stays prose, a list stays a list. Never turn sentences into bullets or bullets into a table to save words. A table keeps every row and column: cut the prose that repeats it, never its cells

9. Run the check, naming every file the facts come from. For a draft, add `--draft`: the cut must reach the draft target. When budget printed `--floor 0 --cap <budget>` in its "Then" line, the fact list lifted the budget over that target: pass those two flags in place of `--draft` and `--kind`. Add `--allow-drop "<exact text>"` for each name or number that went with a frame:

   ```bash
   deslop.py check <file> --before draft.before.md --source <each source file> --draft --kind <kind>
   # when the fact list lifted the budget:
   deslop.py check <file> --before draft.before.md --source <each source file> --floor 0 --cap <budget>
   ```

   - `--kind` (or `--cap` with the budget's number) fails a text over the cap, counted on the whole text, whatever the floor. There is no slack, so write to the budget minus a tenth. The fact list already lifted the budget to fit the facts, so facts left is no reason to run long: write it again from the fact list, one plain sentence per fact
   - `WEEKDAY DOES NOT MATCH THE DATE`: keep the weekday and the date as the source has them and ask the user which is right, in a line under the final text. It does not block the receipt. Only this flag raises a date: a weekday with an ordinal and no month ("Wednesday the 20th") means the next month where that day is that weekday
   - A draft that answers or retells sources (a reply to a thread, a recap of notes) is not a source itself: its own numbers, names and dates can be made up. Run `deslop.py facts <file> <each source>` without the draft too. A fact only the draft held is cut when the sentence stands without it; when the sentence needs it, keep it and ask in a line under the final text: "Unsourced: <fact>"

   - On a LOST or ADDED fact, put the real fact back or take the invented one out
   - When a fact was cut or changed on the user's word, rerun with the `--allow-drop` flags check printed for it, and tell the user
   - Without `--before` or `--source` no fact check runs: check prints `facts: NOT RUN` and the receipt is lint only. Tell the user so
   - Read each line under CHECK THESE BY HAND; fix it or tell the user it is right. These never block the receipt and need no `--allow-drop`
   - A pass means no checked fact was lost or invented, not that the text is true: the check reads words, not meaning
   - The cut floor is off unless the user's config sets `floor`. When it blocks a targeted edit the user asked for, rerun with `--floor 0` and tell the user; when they asked you to add content, pass `--grew "<their ask>"`. Never cut a sentence they did not ask you to cut to clear the floor
   - `--draft` fails a cut that keeps more than the draft target. Cut a whole sentence and run again, two more passes at most, then tell the user the count
10. Fix what it lists and run check again until it writes a receipt. When the voice profile has a checks list, run it on the final text yourself and fix each miss first. Then hand over or send that exact text. Any edit voids the receipt.
11. Show the final text, then one line at most: where it is saved, the frames you dropped with `--allow-drop`, or a question only the user can answer. Add one line for each thing a step above says to tell the user, such as a fact check that did not run or a point you dropped. No cut report, no other word counts, no options, unless the user asks for them. A fact that did not fit means the cut is wrong: put it back.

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
