"""The draft target (budget, verify --draft, check --draft), the voice profile command, hype titles
in the fact check, the interjection fix and the opt-in punctuation rules.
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
    def test_budget_counts_prose_words_at_the_target(self):
        n, k = F.budget(DRAFT, 40)
        self.assertEqual(n, F.prose_words(DRAFT))
        self.assertEqual(k, int(n * 40 / 100))
        self.assertEqual(F.budget("one two three four five six seven eight nine ten", 50), (10, 5))

    def test_cli_budget_uses_the_config_target_and_the_flag(self):
        p = self.write("draft.md", DRAFT)
        n = F.prose_words(DRAFT)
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

    def test_a_sentence_or_a_bullet_is_no_title(self):
        self.assertFalse(F._hype_title("We Shipped It, Finally!"))
        self.assertFalse(F._hype_title("- Group By Is Here!"))
        self.assertFalse(F._hype_title("Group By Is Here"))
        self.assertFalse(F._hype_title("Group by is here!"))
        self.assertTrue(F._hype_title("Group By Is Here!"))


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
