# What the fact checks read

pm-deslop's two fact checks, `verify` (the cut keeps every fact) and `facts` (the rewrite adds none), and `check`, which runs both, read the facts below. This page lists what they read, what blocks the receipt, what is only flagged for a human, the known false alarms and the known gaps. The [README](../README.md) has the short version.

The fact checks compare tokens, not meaning. They see:

- Numbers with their sign, direction, bound, rate, order, currency, unit, what they count and what they are said of (`-2%` is not `2%`, `up 5%` is not `down 5%`, `at least 5` is not `5`, `from 31% to 38%` is not `from 38% to 31%`, `$49 a month` is not `$49 a year`, `$5` is not `5 cents`, `16GB` is not `16MB`, `40 teams` is not `40 seats`, `3` is `three`, `25%` is `twenty-five percent`, `$1.2M` is not `$1.2B`, `2 million` is `two million`, `49 €` is `€49`, `US$49` is not `US$59` nor `A$49` nor a plain `$49`, `20 °C` is not `20 °F`, `.5%` is `0.5%`)
- Dates in any form (`March 3, 2026` is `2026-03-03` and `3/3/2026`; a slash date that can be read two ways may be either date in words, but `3/4/2026` is not `4/3/2026`, and `3/4` with no year is a fraction) with their bound and their end of a span (`before March 3` is not `after March 3`, `on or before March 3` is not `March 3`, `from March 3 to March 10` is not `from March 10 to March 3`; "by", "until", "through" and "since" are weak bounds that may go, as in "ships by March 3" for "ships March 3"; a quarter, half or year standing alone has its bound too: `before Q3` is not `in Q3`, `before 2024` is not `in 2024`)
- Quarters and halves in words: "the second quarter of 2027", "the 2nd quarter of FY27" and "Q2 2027" are one fact, and so are "the first half of 2027" and "H1 2027". A quarter with no year is read too ("the fourth quarter" is "Q4"); a half with no year is not, nor is "the second quarter in a row" or "the first quarter of the page"
- An exception to "all" or "every": "except", "except for", "excluding", "besides", "other than", "apart from" and "aside from"
- Limits on who or what a claim holds for: "only", "solely", "exclusively", "just" and "alone", "some", "most", "many", "few" and "several", against "anyone", "everyone", "any", "all", "every" and "each"
- "Before" and "after" with a clock time, a weekday, a month or an event ("before the 3pm call" is not "after the 3pm call"; "prior to", "ahead of" and "by" are on the side of "before", "following" and "later than" on the side of "after")
- Ids with their end of a span (`from ENG-2041 to ENG-2056`)
- Versions, read as numbers labelled "version" with every part a number has (`version 6.4 or later` is not `version 6.4`, `at least v3.2` is not `v3.2`, `from version 6.3 to 6.4` is not `from 6.4 to 6.3`; `v3` is `Version 3`, `Release 7.2.0` is `7.2.0`, a release number of three parts or more is a version without the word: `version 4.8.1` is `4.8.1`, and `Python 3.10` is not `Python 3.1`)
- Links, paths (Windows paths too: `C:\logs\export.txt`), inline code, quotes and names. A link or path is kept only whole: `config/app.js` is not in `config/app.json`
- Negation ("not", "never", "no", "lacks", "without", "fails to", "has yet to", "unsupported", and "unless", read as "if not"; "No EU launch" negates "launch", as "will not launch" does, and "No SAML login this quarter" keeps "We will not ship SAML login this quarter": a word the other side holds under a negation of the same claim is no flip)

"Nothing", "nobody", "no one" and "none" negate the rest of their clause, so "Nothing on your end caused the charge" matches "The charge was not caused by anything on your end". A negation is checked for a flip: "does not support SSO" turned into "supports SSO".

A sentence cut whole, with no number, name, date, id, version, link, path or quote in it, is not checked, and its negation goes with it: cutting "The export was not fast." passes. A claim restated in other words, or a changed verb with no number or negation on it, gets past them too.

Each number is one fact, matched one to one: "40 teams across 40 cities" needs two 40s, and a count said twice needs both copies. What a number counts is the noun after it: "40 teams", "3 of the bugs", "the 40-person team". In "99.95% monthly uptime" the noun is "uptime" and "monthly" is the rate. A time word such as "last month" counts nothing, though "this quarter" and "last quarter" are still two subjects. A verb counts nothing either: "$12K remains", "Deals over $75K need VP approval", "fell to 0.42% following the patch", "3.9 adds audit logs". With no noun, a number counts its label. In a table, that is the row's whole first cell, digits and all ("Q1 2026", "Tier 1", "4.2", "p99"), with its column's header. So "| Plan | Projects |" over "| Starter | 3 |" is "3 projects". Elsewhere it is the words before a colon, right before the number ("Teams: 40") or at the start of its line ("Deals closed: 14 in 2025, 31 in 2026").

A number right after a product name is its version: "iOS 15 support" is "support for iOS 15". The products are common ones (Android, Windows, Chrome, Safari, Firefox, Edge, IE, Internet Explorer, Opera, Python, Postgres and others) and any camel-case name (`iOS`, `macOS`, `jQuery`). After any other product, a number counts the word after it, so "Acme 11 support" cut to "Acme 11" is a lost count. Some words name the number after them: "Tier", "Phase", "Step", "Sprint", "Wave", "Level", "Stage", "Milestone" and "Release". A number right after one is part of that name and counts nothing. So "Tier 2 includes Slack alerts" is "Slack alerts come with Tier 2". "Release" before a dotted number makes it a version: "Release 7.2.0 adds audit logs" is "7.2.0 adds audit logs".

A number keeps a count of the same noun only, never one that merely stands near it, so "Three customers asked and two churned" turned into "Two customers asked and three churned" is two lost facts.

A "Label: N" line and a sentence holding the label's words say the same number, as in "Budget: $120,000" and "The budget is $120,000". So do a table cell and a line whose label holds the cell's row and column header. Other words may come between them: "| Business | 99.9% |" under "| Plan | Uptime SLA |" matches "Business plan uptime SLA: 99.9%".

A bare number has no noun, label, unit or rate. One that gains a noun keeps it when it is the only copy of that value on both sides: "from 22% to 35%" and "22% to 35% of teams". A bare number right after one with a noun in its sentence counts that noun, unsaid: "6 engineers in H1, 4 in H2" is "6 engineers in H1 and 4 engineers in H2".

A number also holds the words that change its meaning while its digits stay:

- Its sign (`-2%`, `+2%`, `±2%`, "minus 3"; a minus may become a down word, "down 2%")
- A direction when both sides state one ("down 2%" is not "up 2%"; up: "up", "rose", "grew", "gained", "increased", "climbed", "jumped", "raised", "boosted", "doubled", "tripled", "expanded"; down: "down", "fell", "dropped", "decreased", "declined", "shrank", "slid", "dipped", "reduced", "cut", "lowered", "halved", "slashed", "trimmed"; and "improved" is not "worsened", "regressed" or "degraded", though either may be said as up or down)
- A bound ("at least 5", "up to 5", "more than 40", "no more than 4", "smaller than 20 MB", "no larger than 20 MB", "20 MB or smaller", "5 days or less", "a minimum of 3", "roughly 40", "4.2 or later", "iOS 17 and later", "prior to 2.0", "10+", "6.x or earlier", "start at $49" and a lone "from $49" (the lowest price), and the signs `<`, `>`, `<=`, `>=`, `≤` and `≥` before a number, so `<2%` is "under 2%"; "about", "around", "over", "under", "above" and "below", and "before" and "after" in front of a version or a number with a dot in it ("after 1.5 years", but not "before 9.30 am"), count only against another bound, since they are often other words, as in "talked about 3 bugs", except before a percent, an amount or a version: "under 2%" is not "2%", "below version 4.1" is not "on version 4.1")
- A rate ("per seat per month"; "a month", "/month" and "monthly" are "per month"; a billing term after a comma is part of the rate, so "$29 per seat per month, billed annually" is not "..., billed monthly" or "$29 per seat per month", and "$348 per seat, billed annually" is "$348 per seat per year"; "when billed annually" and "if billed annually" are billing terms too, after a comma or not, and so is "(billed annually)"; "each calendar month" is "per month", and a label with a period word gives an amount or percent its rate, so "Monthly burn: $1.1M" is "$1.1M per month")
- A comparison word ("lower", "less", "cheaper", "fewer", "smaller" are down; "higher", "more", "greater", "larger", "bigger" are up; "$5 lower per seat" is not "$5 higher"), after the unit too ("40 ms lower", "2 days less", "120 KB smaller")
- A direction noun after a percent ("6% growth" is up, "a 2% drop" is down, so "a 2% drop" may stand for "-2%")

That is all the receipt reads of a number.

What blocks the receipt:

- A number, version, date, id, name, link, path, inline code or quote the cut drops or changes, read as above
- A fact the rewrite adds that no source holds, or a number or version paired with another noun, sign, direction, bound or rate. A percent is backed by a percent and a count by a count, so "40 teams" in a source does not back "40% of teams"; a bare "40" backs either
- A flipped negation: a word stated on one side and negated on the other ("SSO is included" for "SSO is not included"); a negation traded between two subjects, each clause told apart by its own words ("SSO is not included in Team, audit logs are included" turned into "SSO is included in Team, audit logs are not"); and a yes/no cell turned around
- "Not all", "not every" or "not always" that loses its "not": "Not all plans include SSO" turned into "All plans include SSO" is refused, as is "The export always finishes" for "does not always finish". "Only some plans include SSO" and "The export usually finishes" pass, and so does "All Enterprise plans include SSO" where the source says only Enterprise plans do
- A "not" added to "all", "every", "each" or "always": "All plans include SSO" turned into "Not all plans include SSO". It passes where the source already says it of a part ("All plans except Free", "Most plans", "All plans include SSO. Free does not.")
- The hedge cut whole: "Not all plans include SSO" turned into "Plans include SSO", "Not every team needs SSO" into "Teams need SSO", or "does not always finish" into "finishes". The sentence must say the same words with nothing that limits it, so "Enterprise plans include SSO", "Plans may include SSO", "Plans include SSO, but not Free" and "Plans include SSO: Pro and Enterprise" pass, and so does a plural about something else. Each of the three prints a flag of its own, such as `--allow-drop "plans include sso"`
- A limit lifted or added: "Only owners can change the plan" turned into "Anyone can change the plan", "The report is only for managers" into "The report is for everyone", "Some plans include SSO" into "All plans include SSO", and each the other way round. The rest of the claim must keep its words. A limit said another way passes: "Just owners", "limited to owners", "Members cannot change the plan", "Anyone who owns a workspace"
- An exception cut: "All plans except the trial plan include audit logs" turned into "All plans include audit logs", when the rewrite names the trial plan nowhere
- "Some", "a few" or "several" turned into "most" with every other word kept
- "Unless" turned into "if": "Alerts fire unless the monitor is muted" into "Alerts fire if the monitor is muted". "If the monitor is not muted" and "except when the monitor is muted" pass
- An "only" that opens its clause, cut or added with every other word kept: "Only owners can change the plan" turned into "Owners can change the plan"
- "Before" a clock time, a weekday or a month turned into "after" it, or back: "before the 3pm call" into "after the 3pm call", "by Friday" into "after Friday"
- A quarter or half kept with another year ("Q1 2027" turned into "Q1 2031"), though 2027 stands elsewhere in the text
- A yes/no cell: a cell that says "No", "Not included", "None", "Not available", "-" or a cross mark reads as its column header without its row label, and "Yes", "Included", "Available" or a check mark as with it, so "| SSO | No |" under "| Feature | Team |" turned into "| SSO | Yes |", or into the prose "Team includes SSO", is refused, while "Team includes SCIM but not SSO" passes
- A "- SSO: No" or "SSO: No" line reads the same way, and a negation traded between two such lines ("- Starter: no API access" and "- Pro: API access" turned around) is refused. A sentence turned into a "Yes" cell ("Team does not include SSO" into "| SSO | Yes |") is refused too
- "No longer fails" for a source's "Fixed a bug where ... would fail" is no added negation
- A short negation that leans on the clause before ("Admins can export reports; members cannot.", "Chrome is supported, Safari isn't.", "It does not cover macOS.") is read with that clause's verb and object, so the claim is "members can not export reports". Turned around ("Admins and members can export reports"), traded to another subject, or merged into a list ("The fix covers Windows. It does not cover macOS." into "The fix covers Windows and macOS.") it is refused; said another way ("covers Windows but not macOS", "works on Android, not iOS", "Only Pro includes SSO") it passes
- A "Label: No" line is read as a "- Label:" list line, labels that differ only by a short code included ("EU: Yes" and "US: No" turned around is refused), and several "Label: value" pieces on one line are read one by one, whatever stop sits between them (".", ";", ",", "!" or "?"): "Region: EU, Encryption: Yes, Backups: No" with the answers turned around is refused
- Each negated claim turned is a flip of its own, named by its verb and object: "does not support SSO", "does not support SCIM" and "does not support Okta groups" all turned print three flags, `--allow-drop "support sso"` clears that claim only; the verb alone (`--allow-drop "support"`) clears none of them, since the refusal did not print it. A flip the refusal names by one word is cleared by that word, and every flip cleared is listed under DROPPED ON PURPOSE
- "Stops this from happening", "prevents", "keeps ... from" and "blocks ... from" are negations of the verb after them ("stops this from happening again" is "will not happen again"), and "need no change" is "do not need to change"
- A yes/no answer turned around: a "Yes" or "No" after a question ("Do you store card numbers? No.", or "Q: ..." then "A: No") is a fact about the question's words, so "Yes" for "No", or the sentence "Card numbers are stored", is refused, while "We do not store card numbers" passes
- A verb negated in any of its forms: "The fix does not apply to Team" for "The fix applies to Team", and "did not run" for "ran": "applies", "applied" and "apply" are one word, and so are the common irregular forms ("ran" and "run", "sent" and "send", "went" and "go")

What warns, under "CHECK THESE BY HAND" (best effort; never blocks the receipt and needs no flag):

- An order of values turned in "from X to Y", "X to Y" or "X, down from Y" when both sides state one ("from 31% to 38%" turned into "from 38% to 31%"). A date span turned around ("from March 3 to March 10" into "from March 10 to March 3") is refused instead: each date's end of the span is part of the date
- Values traded between two subjects, whatever their unit ("5 business days" and "3 weeks" included): "Onboarding takes 14 days and security review takes 3 days" with the 14 and the 3 swapped, "EU revenue rose 5% and US revenue fell 5%" with the directions swapped
- An "only" inside its clause cut or added: "You can only export CSV files" turned into "You can export CSV files". A filler "only" is not flagged ("only took a moment", "only 3 people", "not only", "if only", "the only change")
- "Before" an event turned into "after" it, or back ("before the migration"), "until 6 pm" turned into "from 6 pm", and "before 3pm" into "at 3pm"
- "Before" a time turned into "after" it where a word on one side alone may turn it back: "Submit the form before 5 pm" said as "Forms sent after 5 pm are rejected"
- Two names traded: "Priya owns billing and Marco owns search", two owners in a list, or names joined by "and" ("Smart Folders and Bulk Export ship in Q2; Audit Trail and Usage Caps ship in Q3" with Bulk Export and Usage Caps traded)
- Two dates traded between two list or table rows, numbers traded between two table rows ("| Q1 2026 | $3.1M |" and "| Q2 2026 | $3.6M |"), and values traded between two dates in one sentence ("10% of users on June 3 and 50% on June 10")
- A date, quarter or half several items share, said fewer times while another date is said more: "Pay Acme on March 3. Pay Globex on March 3. Pay Initech on April 7." with Globex moved to April 7. Two items merged ("Pay Acme and Globex on March 3") are not flagged
- A value with a label and no noun of its own ("Budget: $120,000", a table cell) that now stands with another label: the receipt keeps it by the same value anywhere
- A changed row: when a row's first cell or a "- Item: value" label (its case and spacing aside, "Q4 2026", "H1 FY28", "Sev 1" and "Variant A" kept whole) is on both sides with another value, cell by cell under its column header ("Usage Analytics: Q3 2027 (now Q4 2027)"; "Engineers, Q1: 4 (now 6)" when the table has more than one value column). A label in two tables ("Control" in a primary and a secondary metric table) is read per table; a table whose first column repeats (an owner per action item) is read by its second column; a running "#" column is no label, so renumbered rows are not flagged; "No" and "Not included", or "Unlimited" and "No limit", are one value. A short value of words alone swapped for one that shares none of its words warns too ("Status: Blocked" now "Status: On track"); a longer value reworded does not
- Values traded inside a row, each keeping the words of its piece of the cell and its column header: "- Churn: 2.1% in Q1, 1.7% in Q2" turned into "- Churn: 1.7% in Q1, 2.1% in Q2", in a table cell too, and "| Engineers | 3 | 5 |" under "| Role | Q1 | Q2 |" turned into "- Engineers: 5 in Q1, 3 in Q2"

What is a note, under "WEEKDAY DOES NOT MATCH THE DATE" (`verify`, `facts` and `check`; never blocks the receipt): a weekday named with a date that is not that date's weekday, as in "Tuesday the 6th" when the 6th is a Wednesday. It reads "Monday the 29th", "Mon 29 Dec", "Monday, December 29, 2026" and "Monday 2026-12-29". A bare number is a day only where the phrase ends ("Tuesday 6."), so "Friday 3 pm" and "Friday 12 teams met" are not dates. With no month, every month named on the line and the next two months that have that day are tried, and the note needs all of them to miss. With no year, the date is the first from 14 days ago on. A wrong weekday copied from the source passes the fact check, so this reads the text alone. Keep both as the source has them and ask the writer which is right.

A sample, from `verify`:

```text
CHECK THESE BY HAND (4): a value may have moved to another subject, row or date. Best effort, with known gaps; this does not block the receipt.
    line 1  number: 14 days (swapped with 3 days)
    line 1  number: 3 days (swapped with 14 days)
    line 5  row: Bulk Invite: Q1 2028 (now Q3 2028)
    line 6  row: Usage Caps: Q3 2028 (now Q1 2028)
PASSED: 0.0% out, every checked fact still present; 4 value(s) to check by hand, listed above.
```

The subject is the other words and facts of the clause each value sits in:

- a quarter, year, version, percentile, tier, date, id or time word included ("Q1", "2026", "4.2", "p99", "tier 1", "June 3", "PAY-412", "last quarter"); a percentile ("p95", "p99.9", p50 and up) is a fact of its own, so "p95 latency" turned into "p99 latency" is lost
- "Once", "twice" and "thrice" before a period or "as" are 1, 2 and 3 times ("twice a year" is "2 times a year")
- "Versus", "vs", "against" and "compared to" end a clause, as "and" does, and are never the noun a number counts ("up 18% compared to September" is "up 18% from September")
- For a table cell or a "- Item: value" line, its row's first cell, whatever its case or word count ("| Audit Logs | Q2 2027 |", "- may: 1,410")

For a date or a name, a whole table row is one clause. A name's subject is its words, versions, years, quarters and tiers ("Version 3.1 adds SSO"). A value or date moved with the name is not part of it: that is the value's own loss.

A year is not one to one: "Bulk Invite ships in Q1 2028. Usage Caps also ships in Q1 2028." said as "Bulk Invite and Usage Caps ship in Q1 2028" keeps both. A short year in a quarter or fiscal year is the full one: "Q1 '28" is "Q1 2028", "FY28" is "FY2028" ("H1 25" stays a count).

In a sentence with more than three values, each value's subject is the sentence's words before it and the year said in its own piece. A "from"/"to" value with no year takes the year said in that place earlier in the sentence: "from $4.1M in 2026 to $6.0M in 2027, and customers from 210 to 330".

Each false alarm below fails safe. Every refusal, in both checks, prints the `--allow-drop` flags that clear it: rerun with them and tell the reader. A turned cell is named by its full row label, and a turned negated claim by its verb and object. Each flag clears what it names and nothing else, and a flagged moved value needs no flag. Known false alarms:

- A count reworded so its noun is gone ("down from 19" for "19 minutes", "fixed 9" for "fixed 9 bugs"): `--allow-drop "40"`. "All 40 of them" after "enterprise teams" passes, since its clause still says the noun, and so do "6 of the 8 said" after "8 admins" and "32 of them said"
- A count said twice and merged ("3 bugs each in March and April" for "3 bugs in March and 3 bugs in April", reported as 1 of 2 gone): `--allow-drop "3 bugs"`
- A label line for a number whose sentence holds more than three numbers in one clause
- An abbreviation cut from a label ("Business plan uptime: 99.9%" for a table headed "Uptime SLA"), a lost name by its shape: `--allow-drop "SLA"`
- A table cell "none" said as "none in Free tier" in a list, read by `check --source` as a negation no source holds: `--allow-drop none`
- A menu path with a number after its `>` ("Menu > 3 dots" as "Menu, then 3 dots"), read as a bound: `--allow-drop "3"`
- A numbered label shortened ("Key result 1:" to "KR1:"), read as a lost number: `--allow-drop "1 (Objective)"`, as printed
- A negation said as its opposite word ("What did not go well" as "Went badly"), read as a dropped negation: `--allow-drop went`
- "Only" said as "nobody except" ("Nobody except owners can change the plan"), read as an added negation: `--allow-drop nobody`
- "Unless" with the "not" moved to the other half ("The job runs unless the queue is empty" as "The job does not run if the queue is empty"), read as an added negation
- "Do not ... unless" said as "only if" or "once" ("Do not merge unless the tests pass" as "Merge only if the tests pass"), read as a dropped negation
- "Unless" before a plain verb said as "if ... does not" ("Unless the customer pays" as "If the customer does not pay"), or said as "until" or "barring", read as a dropped negation. The refusal shows "unless" as "if not"; its flag clears it
- A count before "or" and a comparison word that opens another choice ("Hire 2 engineers or more work will slip" with a comma added), read as a bound: `--allow-drop "2 engineers"`, as printed
- "All ... except X" said as "all ..., but not X", read as an added negation
- "Do not ... before" or "do not ... until" said as "after" ("Do not deploy before Friday" as "Deploy after Friday"), read as a negation turned: `--allow-drop "deploy friday"`, as printed
- A clock time in another form ("3:00 pm" as "3pm", or "3 p.m." as "15:00"), read as a lost number: `--allow-drop "00 pm"`, as printed
- "The fourth quarter" of something other than a year, with its "of" cut or added ("the fourth quarter of play" as "the fourth quarter"), read as a date: `--allow-drop "Q4"`, as printed
- Two warnings on honest rewrites, never blocking: "3% compared to 5% in Q2" said as "3%, down from 5% in Q2", and a name and a date read as swapped when a sentence is reordered ("HubSpot (swapped with November)")

Known gaps:

- Ordinal words on the cut side ("we finished third") are not read, since "first" and "second" are mostly plain words (`3rd` is read, and "3rd" may become "third")
- Speed and length words ("faster", "slower", "longer", "shorter") are not read as a direction, since "12% longer" and "12% slower" often say the same thing: "3 minutes faster" turned into "3 minutes slower" is not refused
- Two values swapped with no words of their own next to them are not flagged ("Onboarding and review take 14 days and 3 days" turned into "... 3 days and 14 days")
- A direction is read only from one of the words listed above, right before the number or before "to" ("fell to 2.1%" is not "rose to 2.1%"; "Revenue moved 5% higher" has none)
- A name that is also a frequent English word ("Mark", "Will", "Free", "Team") is no name inside a sentence, so cutting it is not refused: add it to `known_names`
- "Or less", "or more" and the like are read after a unit of one word: "5 business days or less" turned into "5 business days or more", "$40 per seat or less" into "or more" and "2 GB and larger" into "and smaller" are not refused, and "5 business days or less" said as "at most 5 business days" is
- An exception is read only next to "all", "every" and the like, and only when it is cut: "Support answers within 4 hours, except on weekends" with its end cut, "Everyone but contractors", an exception cut from "always" or from a claim of one word ("Everyone except interns gets a laptop"), and an exception added are not refused. Nor is a condition cut ("If the sync fails, orders are kept for 48 hours" turned into "Orders are kept for 48 hours")
- "A few" turned into "many" is not read
- Two names or subjects traded inside one clause are not flagged ("Kestrel replaced Finch" and "Plan A is cheaper than Plan B" turned around)
- A plan or status that is an ordinary word ("Free", "Done") is no name, so two of them traded in prose are not flagged unless you add them to `known_names` (reading every capitalised cell as a name would refuse an honest table turned into prose, "| Billing | Done |" as "billing is done"); in a table or list whose labels are on both sides, the row check flags the trade
- An order is read only from "from" or "to" right next to it: a span after "between" turned around ("between March 3 and March 10" as "from March 10 to March 3") is not flagged, nor is an id's order said by a verb ("ENG-2041 blocks ENG-2056" turned around) or by "before" or "after" (an id has no bound)
- A yes/no cell is read by its row and column words: a sentence that says the same claim in other words ("Team plans come with SAML login" for an "SSO" row) is not matched to it, so a turned cell said that way is not refused
- A limit is checked only while the rest of the claim keeps its words: "Only owners can change the plan" turned into "Anyone can edit the plan" is not refused. Nor is a limit moved to another group ("Members can change the plan", "The whole company can change the plan"), one said with no word listed above ("Access is limited to owners" turned into "Access is open to everyone"), or one on days ("only on weekdays" turned into "on any day")
- "Before" and "after" are matched by the words right after them: "before the migration starts" turned into "after the migration" is not flagged, nor is an order said in other words ("then", "once", "first")
- Two quarters that share the word ("the first and second quarters") are not read as "Q1 and Q2"
- A changed noun, verb or adjective with no number, negation or limit on it is not read: "the customer pays" turned into "the vendor pays", "may" into "must", "approved" into "rejected", "rises" into "falls". Nor is a hedge verb cut: "The data suggests latency caused the drop" turned into "Latency caused the drop"
- "Not only" is read as "not": "The export is not only for admins" turned into "The export is for admins" is not refused
- A hedge cut whole is not always refused. It is refused when the claim comes back bare, in another number or without a tail word too ("Not every job has finished" as "Jobs have finished", "Not all plans include SSO yet" as "Plans include SSO"). It is not refused when the verb is swapped ("Not all plans include SSO" as "Plans come with SSO"), part of the claim is cut ("Not all jobs finish on time" as "Jobs finish"), a word is added before or after it ("Our plans include SSO", "Plans include SSO today"), or it comes right after a label the source did not have ("Note: plans include SSO")
- `check --source` alone looks only for what a rewrite adds, so a bound or a value it drops ("iOS 17 and later" turned into "iOS 17") needs `--before` (the skill always passes it)

How the cut side decides a capitalised word is a name:

- Inside a sentence, a capitalised word is a name ("we met Priya", "moved to Grafana") unless it is a frequent English word (`rules/common-words.txt`: "Mark", "Will", "Free", "Team"), with accented letters too ("José", "Åsa"), and so is a word that starts in lower case with a capital inside ("iOS", "iPhone", "jQuery"), a unit such as "kWh" aside
- At a sentence start, it is a name unless it reads as an ordinary word: a frequent English word or a form of one (plan and key-result words included: "Increase", "Reduce", "Deliver", "Hire", "Headcount", "Churn"), a direction word, or a word with an ordinary noun or adjective ending ("Attendees", "Deployments", "Readiness", "Annual"), or a prefix before a hyphen ("Pre-2023", "Post-launch"). A word ending in -ly counts as ordinary only when it is an adverb made from an ordinary word ("Quickly", "Surprisingly"), so a product name such as "Ledgerly" stays a name
- A name that holds a number is one name, number and all: "SOC 2 Type II", "Office 365 E5", "Tier 2 Support", "Stripe Billing 2026-11 API"; a quarter or half ("Q2", "H1") is never part of a name, so "Audit Logs Q2 2027" is the name "Audit Logs" and the quarter
- A one-word name read only at sentence starts is an ordinary word when the other text keeps it in any case or form: "Exports are limited" and "Export limits", "Seat count rose" and "Seats grew"
- In a Title Case line (a heading, a `Title:` line, or a first line with no full stop), every word is capitalised for its place, so a word there is a name only with evidence: it is in `known_names`, has a name's shape (`GitHub`, `AI`), or reads as a name somewhere outside the titles. A hype title on any line, 3 words or more all capitalised and ending on "!" ("Group By Is Here!", bold or not), is a Title Case line too, so cutting it loses no name. A word in it counts as a name unless it is ordinary twice over: a frequent English word or a form of one, and also written in lower case elsewhere in the text (an -s, -ed or -ing form counts: "Reports" next to "report"), a small word, or a stock title word ("Here", "Today", "Welcome", "Finally"). So "Welcome Maren Holt Today!" and "Welcome Rose Park Today!" both still count. An ordinary word the text writes only in the title ("Faster Exports Are Live!") counts too: clear it with `--allow-drop`
- In a table's header row (the row above `| --- |`), a column name is a label, so it is a name only with the same evidence
- A word the linter tells you to cut is never a lost name. A scene opener is cut as a whole clause, so "AI" in "In the age of AI," does not count
- A name in your `known_names` always counts, in a table cell too: add plan and tier names that are ordinary words ("Business", "Enterprise", "Starter") to have them checked

When verify still flags an ordinary word or flagged slop as a lost name, do not put it back to get a receipt: rerun with `--allow-drop "<that word>"` and say what you dropped. The rejection prints that command.
