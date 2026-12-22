"""Calls settled in the December 2026 review: each changed behaviour, with controls that were right before
and must stay so.
Run: python -I tests/test_review_calls.py"""
from __future__ import annotations

import json
import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as T  # noqa: E402
import deslop_auto as A  # noqa: E402
import deslop_config as C  # noqa: E402
import deslop_facts as F  # noqa: E402
import deslop_gate as G  # noqa: E402
import deslop_lint as L  # noqa: E402

BY_HAND = "CHECK THESE BY HAND"


class WrappedQuotes(unittest.TestCase):
    """fix leaves a quotation that wraps over a line end; lint still reads it."""

    def test_fix_leaves_the_quoted_words(self):
        for text in ('She said "we\nutilize the tool in order to win" and left.\n',
                     'She said \u201cwe\nutilize the tool in order to win\u201d and left.\n',
                     '- She said "we\n  utilize the tool in order to win" and left.\n',
                     'She said "we\nutilize it" and "they\nutilize it" too.\n'):
            with self.subTest(text=text):
                got = L.fix(text)[0]
                self.assertEqual(got.replace("\u201c", '"').replace("\u201d", '"'),
                                 text.replace("\u201c", '"').replace("\u201d", '"'))

    def test_lint_still_reads_it_and_calls_nothing_there_fixable(self):
        found = L.lint('She said "we\nutilize the tool" and left.\n')
        self.assertTrue(found)
        self.assertFalse(any(f["fixable"] for f in found))

    def test_text_outside_a_quotation_is_still_fixed(self):
        for text in ('She said "we\nwon" and we utilize the tool.\n',       # after the closing mark
                     'The 5" screen is up.\n\nWe utilize the tool.\n',       # one stray mark, another paragraph
                     'The 5" screen is up.\n- We utilize the 6" tool.\n',    # and another list item
                     'We utilize the tool.\n'):
            with self.subTest(text=text):
                self.assertEqual(L.fix(text)[0], text.replace("utilize", "use"))


class Allow(T.TempDir, unittest.TestCase):
    TEXT = "In today's fast-paced world, exports matter.\n"

    def lint(self, config=None, rules=None):
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "config.json").write_text(json.dumps(config or {}), encoding="utf-8")
        (self.store / "rules.json").write_text(json.dumps({"rules": rules or []}), encoding="utf-8")
        return T.run(["lint", self.write("x.md", self.TEXT)], store=self.store)

    def test_allow_clears_a_scene_opener(self):
        self.assertIn("scene-opener", self.lint().stdout)
        for kw in ({"config": {"allow": {"scene-opener": ["In today"]}}},
                   {"rules": [{"name": "scene-opener", "allow": ["In today"]}]}):
            with self.subTest(**kw):
                r = self.lint(**kw)
                self.assertNotIn("scene-opener", r.stdout)
                self.assertEqual(r.stderr, "")

    def test_another_phrase_or_a_broken_regex_clears_none(self):
        r = self.lint({"allow": {"scene-opener": ["In the age"]}})
        self.assertIn("scene-opener", r.stdout)
        for kw in ({"config": {"allow": {"scene-opener": ["("]}}}, {"rules": [{"name": "scene-opener", "allow": ["("]}]}):
            with self.subTest(**kw):
                r = self.lint(**kw)
                self.assertIn("scene-opener", r.stdout)
                self.assertIn("does not compile", r.stderr)

    def test_allow_on_a_rule_with_no_phrase_is_named(self):
        for name in ("long-sentence", "even-length", "long-bullet", "names"):     # on, on, off, not set up
            for kw in ({"config": {"allow": {name: ["x"]}}}, {"rules": [{"name": name, "allow": ["x"]}]}):
                with self.subTest(name=name, **kw):
                    r = self.lint(**kw)
                    self.assertIn(name, r.stderr)
                    self.assertIn("has no effect", r.stderr)
        self.assertEqual(self.lint({"allow": {"ai-vocab": ["fast-paced"]}}).stderr, "")


class SharedDates(unittest.TestCase):
    PAY = "Pay Acme on {}. Pay Globex on {}. Pay Initech on {}."

    def verify(self, before, after):
        ok, _rc, lines = F.verify(before, after)
        return ok, "\n".join(lines)

    def test_a_shared_date_given_to_one_item_less_warns_and_passes(self):
        for x, y in (("March 3, 2026", "April 7, 2026"), ("Feb 9", "Feb 12"), ("Q1 2027", "Q2 2027")):
            with self.subTest(date=x):
                ok, out = self.verify(self.PAY.format(x, x, y), self.PAY.format(x, y, y))
                self.assertTrue(ok, out)
                self.assertIn(BY_HAND + " (1)", out)
                self.assertIn(f"{x} (said 2 times, now once; {y} is said 2 times, was once)", out)

    def test_the_receipt_is_still_written(self):
        x, y = "March 3, 2026", "April 7, 2026"
        cfg = C.load(T.FAKE_HOME)
        passed, out, _rp = G.run_check(self.PAY.format(x, y, y), cfg, before=self.PAY.format(x, x, y), floor=0,
                                       write=False)
        self.assertTrue(passed, out)
        self.assertIn(BY_HAND, "\n".join(out))

    def test_honest_rewrites_do_not_warn(self):
        x, y = "March 3, 2026", "April 7, 2026"
        before = self.PAY.format(x, x, y)
        for after in ("Pay Acme and Globex on March 3, 2026. Pay Initech on April 7, 2026.",
                      self.PAY.format("3 March 2026", "March 3", y), self.PAY.format(x, "2026-03-03", "April 7")):
            with self.subTest(after=after):
                ok, out = self.verify(before, after)
                self.assertTrue(ok, out)
                self.assertNotIn(BY_HAND, out)
        ok, out = self.verify(self.PAY.format("3/4/2026", "3/4/2026", y), self.PAY.format("3/4/2026", "March 4, 2026", y))
        self.assertNotIn("said 2 times", out)

    def test_a_row_that_says_it_is_not_said_twice(self):
        _ok, out = self.verify("- Acme: Feb 9\n- Globex: Feb 9\n- Initech: Feb 12",
                               "- Acme: Feb 9\n- Globex: Feb 12\n- Initech: Feb 12")
        self.assertIn(BY_HAND + " (1)", out)


class QuarterYear(unittest.TestCase):
    def test_verify_refuses_another_year_on_a_quarter(self):
        for q in ("Q1", "H1"):
            before = f"Audit Logs ships in {q} 2027 and SSO ships in Q2 2027."
            after = before.replace(f"{q} 2027", f"{q} 2031")
            with self.subTest(q=q):
                ok, rc, lines = F.verify(before, after)
                self.assertEqual((ok, rc), (False, 1))
                self.assertIn(f"    {q} 2027 (now {q} 2031)", lines)
                for flag in (f"{q} 2027", f"{q} 2027 (now {q} 2031)"):
                    self.assertTrue(F.verify(before, after, allow_drop=(flag,))[0])

    def test_the_same_quarters_said_another_way_pass(self):
        before = "Audit Logs ships in Q1 2027 and SSO ships in Q2 2027."
        for after in ("In 2027, Audit Logs ships in Q1 and SSO in Q2.", before.replace("Q1 2027", "Q1 '27"),
                      "Audit Logs (Q1) and SSO (Q2) ship in 2027."):
            with self.subTest(after=after):
                self.assertTrue(F.verify(before, after)[0], F.verify(before, after)[2])
        # A sentence cut whole is not a changed year.
        self.assertTrue(F.verify("A ships in Q1 2027. B ships in Q1 2028. C ships in Q2 2027.",
                                 "B ships in Q1 2028. C ships in Q2 2027.")[0])


class NotAll(unittest.TestCase):
    """"Not all", "not every" and "not always" that lose their "not"."""

    def both(self, before, after, allow=()):
        """(verify passes, the added-fact check passes)."""
        return F.verify(before, after, allow_drop=allow)[0], not F.added(after, F.Sources([before]), allow=allow)

    LOST = [("Not all plans include SSO.", "All plans include SSO."),
            ("Not every team needs SSO.", "Every team needs SSO."),
            ("Not every team needs SSO.", "All teams need SSO."),
            ("The export does not always finish.", "The export always finishes."),
            ("The export doesn\u2019t always finish.", "The export always finishes."),
            ("Plans don't all include SSO.", "Plans all include SSO."),
            ("Not all of the jobs finished.", "All of the jobs finished."),
            ("Not all plans\ninclude SSO yet.", "All plans include SSO."),
            ("- Not all plans include SSO\n- Exports run nightly", "- All plans include SSO\n- Exports run nightly"),
            ("Not all plans include SSO. All plans include export.", "All plans include SSO. All plans include export."),
            ("Not all plans include SSO. Not all plans include SCIM.",
             "All plans include SSO. Not all plans include SCIM.")]

    KEPT = [("Not all plans include SSO.", "Some plans don't include SSO."),
            ("Not all plans include SSO.", "Only some plans include SSO."),
            ("Not all plans include SSO.", "Some plans include SSO."),
            ("Not all plans include SSO. All plans include export.",
             "Only some plans include SSO. Every plan includes export."),
            ("Not all plans include SSO: only Enterprise plans do.", "All Enterprise plans include SSO."),
            ("The export does not always finish. It finishes when retries are on.",
             "The export always finishes when retries are on."),
            ("The export does not always finish.", "The export usually finishes."),
            ("Not every team needs SSO. Teams need training.", "Some teams need SSO. All teams need training."),
            ("It is not at all slow and all teams use it.", "It is fast and all teams use it."),
            ("Not all jobs finish. Exports run nightly.", "Exports run nightly."),
            ("Not only admins can export.", "Admins can export.")]

    def test_the_lost_not_is_refused_in_both_checks(self):
        for before, after in self.LOST:
            with self.subTest(before=before, after=after):
                self.assertEqual(self.both(before, after), (False, False))

    def test_an_honest_rewrite_passes(self):
        for before, after in self.KEPT:
            with self.subTest(before=before, after=after):
                self.assertEqual(self.both(before, after), (True, True))

    def test_a_narrowed_or_asked_universal_is_no_flip(self):
        for after in ("All plans except Free include SSO.", "All plans but Free include SSO.",
                      "Do all plans include SSO?", "Almost all plans include SSO."):
            with self.subTest(after=after):
                self.assertEqual(F._universal_flips("Not all plans include SSO.", after), [])

    def test_the_printed_flag_clears_that_claim_only(self):
        before = "Not all plans include SSO. Not every team needs training."
        after = "All plans include SSO. Every team needs training."
        out = "\n".join(F.verify(before, after)[2])
        flags = ("all plans include sso", "every team needs training")
        for f in flags:
            self.assertIn(f'--allow-drop "{f}"', out)
            self.assertEqual(self.both(before, after, (f,)), (False, False))
        self.assertEqual(self.both(before, after, flags), (True, True))

    def test_a_long_text_of_one_claim_stays_fast(self):
        for before in ("Not all plans include SSO. " * 7000, "not " * 50000, "not all " * 25000):
            t = time.perf_counter()
            F._universal_flips(before, before.replace("Not all", "All").replace("not", "all") + "All done here.")
            self.assertLess(time.perf_counter() - t, 10.0)


class AutoSlash(T.TempDir, unittest.TestCase):
    def reason(self, prompt, path=None):
        call = {"type": "tool_use", "name": "Write", "input": {"file_path": path}} if path else \
            {"type": "tool_use", "name": "Read", "input": {}}
        entries = [{"type": "user", "message": {"content": prompt}},
                   {"type": "assistant", "message": {"content": [call]}}]
        return A.stop_reason(entries, {"extensions": [".md"], "gate_paths": ["*/drafts/*"], "min_words": 20})

    def test_a_gated_file_is_held_after_another_slash_command(self):
        gated = self.write("drafts/p.md", "word " * 30)
        wrapped = "<command-message>weekly-post</command-message>\n<command-name>/weekly-post</command-name>"
        for prompt in ("What is this?", "/weekly-post", "/weekly-post write a post", wrapped):
            with self.subTest(prompt=prompt):
                self.assertIn("p.md", self.reason(prompt, gated) or "")

    def test_deslop_and_a_command_that_wrote_no_gated_file_are_not_held(self):
        gated, other = self.write("drafts/p.md", "word " * 30), self.write("notes/p.md", "word " * 30)
        self.assertIsNone(self.reason("/deslop drafts/p.md", gated))
        self.assertIsNone(self.reason("/weekly-post write a post for the team", other))
        self.assertIsNone(self.reason("/weekly-post write a post for the team"))


class LiftedBudget(T.TempDir, unittest.TestCase):
    """A text inside a budget the fact list lifted passes with the flags budget prints, which the
    skill's check step now uses in place of --draft."""

    def test_the_printed_flags_write_a_receipt(self):
        facts = ("Priya owns the export. Marco owns the search page. The beta opens May 4. The launch is on June 9. "
                 "The price is $49. The limit is 200 rows. Support moves to Berlin. The old API closes in October.")
        d = self.write("d.md", "Hello everyone, I hope the week is going well so far and that people had time to rest. "
                       + facts + " We are looking forward to it and thank you all so much again for the hard work "
                       "that went into this plan.\n")
        n = self.write("n.md", facts + "\n")
        out = T.run(["budget", d, "--kind", "message", "--facts", "8"], store=self.store).stdout
        self.assertIn("--floor 0 --cap 64", out)
        base = ["check", n, "--before", d]
        drop = ["--allow-drop", "Hello"]
        r = T.run(base + ["--floor", "0", "--cap", "64"] + drop, store=self.store)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(T.run(base + ["--floor", "0", "--cap", "30"] + drop, store=self.store).returncode, 1)
        skill = (T.PLUGIN / "skills" / "deslop" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("--floor 0 --cap <budget>", skill)


class ReceiptCalls(T.TempDir, unittest.TestCase):
    TEXT = ("The nightly export for ACME now writes one file per table to the shared folder, and the finance "
            "team at ACME reads it each morning.\n")

    def test_case_is_compared(self):
        G.write_receipt(self.TEXT + "\nIt ends at nine.\n", self.store)
        self.assertTrue(G.has_receipt(self.TEXT, self.store))
        self.assertTrue(G.has_receipt("- **" + self.TEXT.strip() + "**", self.store))     # marks still fold
        for other in (self.TEXT.lower(), self.TEXT.upper(), self.TEXT.replace("ACME", "Acme")):
            with self.subTest(other=other[:40]):
                self.assertFalse(G.has_receipt(other, self.store))

    def test_a_receipt_that_folded_case_is_not_read(self):
        low = self.TEXT.lower()
        p = G.write_receipt(low, self.store)       # version 2 filed "ACME" under the hash of "acme"
        self.assertTrue(G.has_receipt(low, self.store))
        row = json.loads(p.read_text(encoding="utf-8"))
        p.write_text(json.dumps(dict(row, v=2)), encoding="utf-8")
        (G.receipt_dir(self.store) / G.INDEX_NAME).write_text(json.dumps({"v": 2, "r": {}, "l": {}}), encoding="utf-8")
        self.assertFalse(G.has_receipt(low, self.store))
        G.write_receipt(low, self.store)
        self.assertTrue(G.has_receipt(low, self.store))

    def test_a_failed_check_removes_the_receipt_of_that_text_only(self):
        draft = self.write("b.md", "The nightly export finishes in 4 minutes for Priya and the finance team.\n")
        text = self.write("c.md", "The nightly export finishes in 9 minutes for Priya and the finance team.\n")
        other = self.write("o.md", "Priya reads the finance report each morning.\n")
        for f in (text, other):
            self.assertEqual(T.run(["check", f], store=self.store).returncode, 0)
        r = T.run(["check", text, "--before", draft], store=self.store)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("removed", r.stdout)
        self.assertEqual(T.run(["receipt", text], store=self.store).returncode, 1)
        self.assertEqual(T.run(["receipt", other], store=self.store).returncode, 0)
        # A text with no receipt says nothing of one, and a check that passes files it again.
        self.assertNotIn("removed", T.run(["check", text, "--before", draft], store=self.store).stdout)
        self.assertEqual(T.run(["check", text], store=self.store).returncode, 0)
        self.assertEqual(T.run(["receipt", text], store=self.store).returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
