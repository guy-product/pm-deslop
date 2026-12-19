"""The draft target (budget, verify --draft, check --draft), word caps per kind of text, the voice
profile command, hype titles in the fact check, the weekday check, the interjection fix and the opt-in
punctuation rules.
Run: python -I tests/test_draft.py"""
from __future__ import annotations

import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as T  # noqa: E402
import deslop_config as C  # noqa: E402
import deslop_facts as F  # noqa: E402

# Invented text. 50 words of draft; the rewrite keeps every fact in 17.
DRAFT = ("Great question! I wanted to reach out and share some exciting news with the whole team today. "
         "As many of you know, the usage report has been a big ask for a while now. You can now group "
         "the usage report by team. It ships on December 21 for all 40 workspaces. Questions to Dana.\n")
CUT = "You can group the usage report by team from December 21, in all 40 workspaces. Questions to Dana.\n"


class Budget(T.TempDir, unittest.TestCase):
    def test_budget_counts_the_whole_text_at_the_target(self):
        n, k = F.budget(DRAFT, 40)
        self.assertEqual(n, F.words(DRAFT))
        self.assertEqual(k, int(n * 40 / 100))
        self.assertEqual(F.budget("one two three four five six seven eight nine ten", 50), (10, 5))
        # A quote counts toward the length: the reader reads it.
        self.assertEqual(F.budget('one two three "four five six seven" eight nine ten', 40), (10, 4))

    def test_a_fact_list_lifts_a_cap_that_cannot_hold_its_facts(self):
        self.assertEqual(F.budget_k(359, 143, cap=55, facts=11)[0], 88)
        self.assertEqual(F.budget_k(359, 143, cap=55, facts=3)[0], 55)
        self.assertEqual(F.budget_k(30, 12, cap=None, facts=9)[0], 30)  # never above the input
        self.assertEqual(F.budget_k(359, 143), (143, "the draft target"))
        facts = self.write("facts.txt", "# facts\nNorthwind\n\n1,200 seats\nFriday\n")
        self.assertEqual(F.fact_count(facts), 3)
        self.assertEqual(F.fact_count("7"), 7)
        p = self.write("long.md", " ".join(f"w{i}" for i in range(100)) + "\n")
        r = T.run(["budget", p, "--target", "40", "--cap", "15", "--facts", facts], store=self.store)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Write at most 24 words (3 facts at 8 words each", r.stdout)
        self.assertIn("--cap 24", r.stdout)
        self.assertEqual(T.run(["budget", p, "--facts", str(self.tmp / "none.txt")], store=self.store).returncode, 2)

    def test_cli_budget_uses_the_config_target_and_the_flag(self):
        p = self.write("draft.md", DRAFT)
        n = F.words(DRAFT)
        r = T.run(["budget", p], store=self.store)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"Input: {n} words. Write at most {int(n * 0.4)} words", r.stdout)
        r = T.run(["budget", p, "--target", "25"], store=self.store)
        self.assertIn(f"Write at most {int(n * 0.25)} words", r.stdout)
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "config.json").write_text(json.dumps({"draft_target": 50}), encoding="utf-8")
        r = T.run(["budget", p], store=self.store)
        self.assertIn(f"Write at most {int(n * 0.5)} words", r.stdout)
        self.assertEqual(T.run(["budget", p, "--target", "0"], store=self.store).returncode, 2)

    def test_config_default_is_40(self):
        self.assertEqual(C.load(str(self.store))["draft_target"], 40)

    def test_verify_draft_sets_the_floor_to_100_minus_the_target(self):
        b = self.write("before.md", DRAFT)
        light = self.write("light.md", DRAFT.replace("Great question! ", ""))
        hard = self.write("hard.md", CUT)
        self.assertEqual(T.run(["verify", b, light], store=self.store).returncode, 0)
        r = T.run(["verify", b, light, "--draft"], store=self.store)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("floor is 60%", r.stdout)
        r = T.run(["verify", b, hard, "--draft"], store=self.store)
        self.assertEqual(r.returncode, 0, r.stdout)
        # An explicit --floor still wins.
        self.assertEqual(T.run(["verify", b, light, "--draft", "--floor", "0"], store=self.store).returncode, 0)

    def test_check_draft_needs_the_cut(self):
        b = self.write("before.md", DRAFT)
        light = self.write("light.md", DRAFT.replace("Great question! ", ""))
        hard = self.write("hard.md", CUT)
        self.assertEqual(T.run(["check", light, "--before", b, "--draft"], store=self.store).returncode, 1)
        r = T.run(["check", hard, "--before", b, "--draft"], store=self.store)
        self.assertEqual(r.returncode, 0, r.stdout)


class Voice(T.TempDir, unittest.TestCase):
    def test_no_profile_says_how_to_make_one(self):
        r = T.run(["voice"], store=self.store)
        self.assertEqual(r.returncode, 1)
        self.assertIn("docs/voice.md", r.stdout)

    def test_profile_is_printed(self):
        prof = self.write("voice.md", "# Voice profile\n\nOpener: the news first.\n")
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "config.json").write_text(json.dumps({"voice_profile": prof}), encoding="utf-8")
        r = T.run(["voice"], store=self.store)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Opener: the news first.", r.stdout)

    def test_measure_counts_sentences_punctuation_and_words(self):
        a = self.write("a.md", "Exports now finish in 4 minutes. Nothing to change; ask Dana!\n")
        b = self.write("b.md", "Hi Sam, can you approve the regions by Thursday? The cost is in the sheet.\n"
                               "```\nnot; counted!\n```\n")
        r = T.run(["voice", "measure", a, b], store=self.store)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Texts: 2, sentences: 4", r.stdout)
        self.assertIn("semicolon 25, exclamation 25, question 25", r.stdout)
        self.assertIn("exports 1", r.stdout)
        self.assertEqual(T.run(["voice", "measure"], store=self.store).returncode, 2)

    def test_the_example_profile_is_readable(self):
        prof = T.PLUGIN / "examples" / "voice-profile.md"
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "config.json").write_text(json.dumps({"voice_profile": str(prof)}), encoding="utf-8")
        r = T.run(["voice"], store=self.store)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("## Checks", r.stdout)

    def test_missing_file_is_an_error(self):
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "config.json").write_text(json.dumps({"voice_profile": str(self.tmp / "none.md")}),
                                                encoding="utf-8")
        self.assertEqual(T.run(["voice"], store=self.store).returncode, 2)


class HypeTitle(unittest.TestCase):
    BODY = "You can now group the usage report by team. It ships on December 21.\n"

    def test_cutting_a_hype_title_loses_no_name(self):
        for title in ("Group By Is Here!", "**Group By Is Here!**", "Team Reports Are Finally Here!!"):
            with self.subTest(title=title):
                ok, rc, lines = F.verify(title + "\n\n" + self.BODY, self.BODY)
                self.assertTrue(ok, lines)

    def test_a_real_name_in_a_hype_title_still_counts(self):
        ok, rc, lines = F.verify("Welcome Maren Holt Today!\n\n" + self.BODY, self.BODY)
        self.assertEqual(rc, 1, lines)
        self.assertTrue(any("Maren" in x for x in lines), lines)

    def test_a_name_used_in_the_body_still_counts(self):
        before = "Northwind Exports Are Here!\n\nNorthwind Exports runs nightly.\n"
        ok, rc, lines = F.verify(before, "Exports run nightly.\n")
        self.assertEqual(rc, 1, lines)

    def test_a_name_made_of_ordinary_words_in_a_hype_title_still_counts(self):
        # "Rose" and "Park" are on the frequent-word list, but this text never writes them in lower
        # case, so in a title they are a name.
        ok, rc, lines = F.verify("Welcome Rose Park Today!\n\n" + self.BODY, self.BODY)
        self.assertEqual(rc, 1, lines)
        self.assertTrue(any("Rose" in x for x in lines), lines)

    def test_an_inflected_body_word_in_a_hype_title_is_ordinary(self):
        self.assertTrue(F._title_ordinary("Reports", {"report"}))
        self.assertTrue(F._title_ordinary("Finally", set()))
        self.assertFalse(F._title_ordinary("Rose", {"team"}))

    def test_a_sentence_or_a_bullet_is_no_title(self):
        self.assertFalse(F._hype_title("We Shipped It, Finally!"))
        self.assertFalse(F._hype_title("- Group By Is Here!"))
        self.assertFalse(F._hype_title("Group By Is Here"))
        self.assertFalse(F._hype_title("Group by is here!"))
        self.assertTrue(F._hype_title("Group By Is Here!"))


class KindCaps(T.TempDir, unittest.TestCase):
    """config.json "caps": a word cap per kind of text. budget --kind prints the lower of the cap and
    the draft target; verify --kind and check --kind fail a text over its cap."""
    LONG = " ".join(f"w{i}" for i in range(200)) + " Northwind needs 1,200 seats.\n"

    def test_defaults_are_plain_and_set_in_config(self):
        cfg = C.load(str(self.store))
        self.assertEqual(cfg["caps"], {"message": 80, "email": 80, "status": 80, "post": 90, "section": 90})
        self.assertEqual(C.kind_cap(cfg, "Email"), 80)
        with self.assertRaises(ValueError):
            C.kind_cap(cfg, "tweet")
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "config.json").write_text(json.dumps({"caps": {"email": 55, "tweet": 30, "post": 0}}),
                                                encoding="utf-8")
        cfg = C.load(str(self.store))
        self.assertEqual((C.kind_cap(cfg, "email"), C.kind_cap(cfg, "tweet"), C.kind_cap(cfg, "status")), (55, 30, 80))
        self.assertIsNone(C.kind_cap(cfg, "post"))

    def test_budget_takes_the_lower_of_cap_and_target(self):
        p = self.write("long.md", self.LONG)
        n, k = F.budget(self.LONG, 40)
        r = T.run(["budget", p, "--kind", "email"], store=self.store)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Write at most 80 words (the cap for this kind", r.stdout)
        r = T.run(["budget", p, "--cap", "500"], store=self.store)
        self.assertIn(f"Write at most {k} words", r.stdout)
        self.assertEqual(T.run(["budget", p, "--kind", "tweet"], store=self.store).returncode, 2)
        self.assertEqual(T.run(["budget", p, "--kind", "email", "--cap", "9"], store=self.store).returncode, 2)

    def test_verify_fails_over_the_cap_whatever_the_floor(self):
        b = self.write("before.md", self.LONG)
        a = self.write("after.md", " ".join(["word"] * 20) + " Northwind needs 1,200 seats.\n")
        n = F.words(pathlib.Path(a).read_text(encoding="utf-8"))
        r = T.run(["verify", b, a, "--floor", "0", "--cap", "20"], store=self.store)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("the cap for this kind of text is 20", r.stdout)
        # No slack: one word over the cap fails.
        self.assertEqual(T.run(["verify", b, a, "--floor", "0", "--cap", str(n - 1)], store=self.store).returncode, 2)
        self.assertEqual(T.run(["verify", b, a, "--floor", "0", "--cap", str(n)], store=self.store).returncode, 0)
        self.assertEqual(T.run(["verify", b, a, "--floor", "0"], store=self.store).returncode, 0)

    def test_verify_cap_never_hides_a_lost_fact(self):
        b = self.write("before.md", self.LONG)
        a = self.write("after.md", " ".join(["word"] * 40) + "\n")
        self.assertEqual(T.run(["verify", b, a, "--cap", "20"], store=self.store).returncode, 1)

    def test_check_kind_blocks_the_receipt(self):
        p = self.write("post.md", "The usage report groups by team from December 21, in all 40 workspaces. " * 12)
        r = T.run(["check", p, "--kind", "post"], store=self.store)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("length: REJECTED", r.stdout)
        self.assertIn("NO RECEIPT", r.stdout)


class Weekdays(T.TempDir, unittest.TestCase):
    """A weekday named with a date must be that date's weekday. A note, never a failure."""
    TODAY = __import__("datetime").date(2026, 12, 18)

    def probs(self, text):
        return [(p[1], p[2], p[3]) for p in F.weekday_problems(text, self.TODAY)]

    def test_a_wrong_weekday_is_flagged(self):
        self.assertEqual(self.probs("- Launches Tuesday the 6th (January)"),
                         [("Tuesday the 6th", "Tuesday", "Wednesday")])
        self.assertEqual(self.probs("Dev starts Monday the 29th"), [("Monday the 29th", "Monday", "Tuesday")])
        self.assertEqual(len(self.probs("Tuesday, January 6, 2027 and Tue 2027-01-06")), 2)
        self.assertEqual(self.probs("Thu 24 Dec"), [])
        self.assertEqual(self.probs("Wed 24 Dec"), [("Wed 24 Dec", "Wednesday", "Thursday")])

    def test_a_right_weekday_or_no_date_passes(self):
        for ok in ("Launches Wednesday the 6th", "Monday, December 21, 2026", "Sunday the 20th",
                   "handed over in Tuesday's review", "Friday 9:30 standup", "Fri 25 Dec",
                   "Launches Wednesday the 6th. The feed, muted since March, is back."):
            with self.subTest(text=ok):
                self.assertEqual(self.probs(ok), [])

    def test_verify_notes_it_above_the_verdict_and_passes(self):
        before = "The alert digest launches Tuesday the 6th (January) for every workspace we have today, all of them."
        after = "The alert digest launches Tuesday the 6th (January)."
        ok, rc, lines = F.verify(before, after, 10, today=self.TODAY)
        self.assertTrue(ok, lines)
        self.assertTrue(any("is a Wednesday, not a Tuesday" in x for x in lines), lines)
        self.assertTrue(lines[-1].startswith("PASSED"), lines)

    def test_facts_and_check_note_it_without_failing(self):
        src = self.write("src.md", "Launch: Monday, December 29, 2026.\n")
        out = self.write("out.md", "We launch Monday, December 29, 2026.\n")
        r = T.run(["facts", out, src], store=self.store)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("WEEKDAY DOES NOT MATCH THE DATE", r.stdout)
        self.assertIn("is a Tuesday, not a Monday", r.stdout)
        r = T.run(["check", out, "--source", src], store=self.store)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("facts: WEEKDAY DOES NOT MATCH THE DATE", r.stdout)


class Interjection(unittest.TestCase):
    def test_cli_fix_drops_a_lone_interjection_and_keeps_the_sentence(self):
        for before, after in (("Certainly! The export runs nightly.\n", "The export runs nightly.\n"),
                              ("Good question! It ships Friday.\n", "It ships Friday.\n"),
                              ("It ships Friday. Sure! The export runs nightly.\n",
                               "It ships Friday. The export runs nightly.\n"),
                              ("Of course! Dana owns it.\n", "Dana owns it.\n")):
            with self.subTest(before=before):
                r = T.run(["fix", "-"], stdin=before)
                self.assertEqual(r.stdout, after, r.stderr)

    def test_more_than_the_interjection_is_left(self):
        r = T.run(["fix", "-"], stdin="Sure! Here's the plan for the export.\n")
        self.assertEqual(r.stdout, "Sure! Here's the plan for the export.\n")


class OptInPunctuation(T.TempDir, unittest.TestCase):
    TEXT = ("# Exports are live!\n\nHi Dana!\n\n**Group By Is Here!**\n\n"
            "The export is late; we know it. TL;DR: late. Tom &amp; Dana. It is live! See ![chart](c.png).\n\n"
            "```\na != b; c\n```\n")

    def lint(self, rules):
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "rules.json").write_text(json.dumps({"rules": [{"name": n, "enabled": True} for n in rules]}),
                                               encoding="utf-8")
        p = self.write("e.md", self.TEXT)
        return [ln for ln in T.run(["lint", p], store=self.store).stdout.splitlines() if ": warning " in ln]

    def test_off_by_default(self):
        hits = self.lint([])
        self.assertFalse([h for h in hits if "semicolon" in h or "exclamation" in h], hits)

    def test_semicolon_flags_prose_only(self):
        hits = [h for h in self.lint(["semicolon"]) if " semicolon:" in h]
        self.assertEqual(len(hits), 1, hits)
        self.assertIn(":7:", hits[0])

    def test_exclamation_allows_greetings_and_titles(self):
        hits = [h for h in self.lint(["exclamation"]) if " exclamation:" in h]
        self.assertEqual(len(hits), 1, hits)
        self.assertIn(":7:", hits[0])

    def test_exclamation_any_flags_every_one_but_images(self):
        hits = [h for h in self.lint(["exclamation-any"]) if " exclamation-any:" in h]
        self.assertEqual(len(hits), 4, hits)


if __name__ == "__main__":
    unittest.main()
