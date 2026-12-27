"""Calls settled in the December 2026 review: each changed behaviour, with controls that were right before
and must stay so.
Run: python -I tests/test_review_calls.py"""
from __future__ import annotations

import ast
import json
import pathlib
import sys
import tempfile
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
        with tempfile.TemporaryDirectory() as store:
            cfg = C.load(store)
            passed, out, rp = G.run_check(self.PAY.format(x, y, y), cfg, before=self.PAY.format(x, x, y), floor=0,
                                          store=store)
            self.assertTrue(passed, out)
            self.assertIn(BY_HAND, "\n".join(out))
            self.assertTrue(rp and pathlib.Path(rp).is_file(), rp)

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
    """"Not all", "not every" and "not always" that lose or gain their "not", or are cut whole."""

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

    ADDED = [("All plans include SSO.", "Not all plans include SSO."),
             ("Every team needs SSO.", "Not every team needs SSO."),
             ("Each team needs SSO.", "Not every team needs SSO."),
             ("The export always finishes.", "The export does not always finish."),
             ("The export always finishes.", "The export doesn\u2019t always finish."),
             ("- All plans include SSO\n- Exports run nightly", "- Not all plans include SSO\n- Exports run nightly"),
             ("All plans include SSO. All plans include export.",
              "Not all plans include SSO. All plans include export.")]

    CUT = [("Not all plans include SSO.", "Plans include SSO."),
           ("Not all plans include SSO yet.", "Plans include SSO and exports run nightly."),
           ("Not every team needs SSO.", "Teams need SSO."),
           ("Not every job has finished.", "Jobs have finished."),
           ("Not all of the jobs finished.", "The jobs finished."),
           ("Not all data is encrypted.", "Data is encrypted."),
           ("The export does not always finish.", "The export finishes."),
           ("- Not all plans include SSO\n- Exports run nightly", "- Plans include SSO\n- Exports run nightly"),
           ("Not all plans include SSO: only Enterprise plans do.", "Plans include SSO.")]

    # What BEFORE already says of a part, said as "not all".
    PARTLY = ["All plans except Free include SSO.", "All plans include SSO, but Free does not.",
              "All plans include SSO. Free does not.", "All plans include SSO. The Free plan is the exception.",
              "Some plans don't include SSO.", "Most plans include SSO.",
              "Only some plans include SSO. All plans include export."]

    # A bare plural that is another claim, or that says its limit itself.
    LIMITED = ["Most plans include SSO.", "All plans except Free include SSO.", "Enterprise plans include SSO.",
               "Plans may include SSO.", "Plans include SSO, but not Free.", "Plans include SSO, except on Free.",
               "Plans include SSO. Free does not.", "Plans include SSO: Pro and Enterprise.",
               "Plans include SSO (Pro and up).", "On Enterprise, plans include SSO.",
               "Plans include SSO, starting with Pro.", "Do plans include SSO?", "Plans with SSO.",
               "Check which plans include SSO.", "Plans that include SSO cost more.", "| Plans include SSO | Partly |",
               "Plans include export.", "Pro, Business and Enterprise plans include SSO."]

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
        for before, after in self.LOST + self.ADDED + self.CUT:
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

    def test_a_part_said_as_not_all_or_a_limited_plural_is_no_flip(self):
        for before in self.PARTLY:
            with self.subTest(before=before):
                self.assertEqual(self.both(before, "Not all plans include SSO."), (True, True))
        for after in self.LIMITED:
            with self.subTest(after=after):
                self.assertEqual(F._universal_flips("Not all plans include SSO.", after), [])
        for before, after in (
                ("Not all plans include SSO. Plans include export.", "Only some plans include SSO. Plans include export."),
                ("Not all plans include SSO. Plans include export.", "Plans include export."),
                ("Not all export jobs finish.", "Export jobs."), ("Not every team needs SSO.", "Team needs SSO."),
                ("SSO is on Enterprise. All plans include export.", "Not all plans include SSO."),
                ("All Enterprise plans include SSO.", "Not all plans include SSO.")):
            with self.subTest(before=before, after=after):
                self.assertEqual(F._universal_flips(before, after), [])

    def test_the_printed_flag_clears_that_claim_only(self):
        hedged = "Not all plans include SSO. Not every team needs training."
        stated = "All plans include SSO. Every team needs training."
        universal = ("all plans include sso", "every team needs training")
        for before, after, flags in ((hedged, stated, universal), (stated, hedged, universal),
                                     (hedged, "Plans include SSO. Teams need training.",
                                      ("plans include sso", "teams need training"))):
            out = "\n".join(F.verify(before, after)[2])
            new = {v.token for _no, _k, v, _l in F.added(after, F.Sources([before]))}
            self.assertEqual(new, set(flags))
            for f in flags:
                with self.subTest(after=after, flag=f):
                    self.assertIn(f'--allow-drop "{f}"', out)
                    self.assertEqual(self.both(before, after, (f,)), (False, False))
            self.assertEqual(self.both(before, after, flags), (True, True))

    def test_the_three_commands_refuse_and_the_flag_clears(self):
        for before, after, flag in (("All plans include SSO.", "Not all plans include SSO.", "all plans include sso"),
                                    ("Not all plans include SSO.", "Plans include SSO.", "plans include sso")):
            tmp = pathlib.Path(tempfile.mkdtemp(dir=T.FAKE_HOME))
            old, new = tmp / "old.md", tmp / "new.md"
            old.write_text(before + "\n", encoding="utf-8")
            new.write_text(after + "\n", encoding="utf-8")
            for args in (["verify", str(old), str(new)], ["facts", str(new), str(old)],
                         ["check", str(new), "--before", str(old)], ["check", str(new), "--source", str(old)]):
                with self.subTest(after=after, args=args[0]):
                    r = T.run(args)
                    self.assertNotEqual(r.returncode, 0, r.stdout)
                    self.assertIn(flag, r.stdout + r.stderr)
                    r = T.run(args + ["--allow-drop", flag])
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_long_text_of_one_claim_stays_fast(self):
        def work(unit, n):
            before = unit * n
            for after in (before.replace("Not all", "All").replace("not", "all") + "All done here.",
                          before.replace("Not all plans", "Plans").replace("not all", "plans")):
                F._universal_flips(before, after)
                F._universal_flips(after, before)
        for unit, count in (("Not all plans include SSO. ", 7000), ("not ", 50000), ("not all ", 25000)):
            with self.subTest(unit=unit):
                T.assert_fast(self, lambda n: work(unit, n), count, 10.0, unit)


class NumberSentences(unittest.TestCase):
    """The number checks end a sentence their own way: at "3." before a line end, and not at a colon."""

    def test_a_list_mark_before_the_line_end_counts_nothing(self):
        before, after = "1. Fix 2 bugs\n3.", "1. Ship the export\n2. Fix 2 bugs\n3. Hire 3 people\n"
        self.assertTrue(F.verify(before, after, floor=0)[0])
        self.assertEqual(F.added(after, F.Sources([before])), [])

    def test_a_day_after_a_label_backs_no_invented_count(self):
        before = "Press briefing with 3 analysts (owner: Ines, due May 7)"
        got = F.added(before + ". Error rate stays low for 7 days.", F.Sources([before]))
        self.assertIn("7 days", [str(v) for _no, _k, v, _l in got])


class NamesSetOnce(unittest.TestCase):
    """A second assignment of a module-level name replaces the first for every function that reads it."""
    MEANT = set()       # (file, name) of a name set twice on purpose

    @staticmethod
    def names(tree):
        for n in tree.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                yield n.name, n.lineno
            elif isinstance(n, (ast.Assign, ast.AnnAssign)):
                for target in n.targets if isinstance(n, ast.Assign) else [n.target]:
                    for x in ast.walk(target):
                        if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                            yield x.id, n.lineno

    def twice(self, source):
        seen, out = {}, []
        for name, line in self.names(ast.parse(source)):
            if name in seen:
                out.append((name, seen[name], line))
            seen[name] = line
        return out

    def test_no_script_sets_a_name_twice(self):
        for p in sorted(T.SCRIPTS.glob("*.py")):
            with self.subTest(file=p.name):
                self.assertEqual([x for x in self.twice(p.read_text(encoding="utf-8"))
                                  if (p.name, x[0]) not in self.MEANT], [])

    def test_the_reader_sees_a_second_one(self):
        self.assertEqual(self.twice("A = 1\nB, C = 2, 3\ndef B():\n    A = 2\nA = 4\nx = {}\nx[A] = 1\n"),
                         [("B", 2, 3), ("A", 1, 5)])


class SpeedHelper(unittest.TestCase):
    """common.assert_fast: a slow machine passes, a quadratic step does not. The clock counts steps
    of the work, so these never depend on the machine."""

    def setUp(self):
        self.now, self.sizes = 0.0, []

    def fast(self, cost, limit=1.0, size=1000):
        def work(n):
            self.sizes.append(n)
            self.now += cost(n, len(self.sizes))
        T.assert_fast(self, work, size, limit, "x", clock=lambda: self.now)

    def test_a_quadratic_function_fails(self):
        def steps(n, _try):
            return sum(1 for _i in range(n) for _j in range(n)) * 2e-6       # 2 s at 1000, 0.5 s at 500
        with self.assertRaisesRegex(self.failureException, "slower than linear"):
            self.fast(steps)
        self.assertEqual(len(set(self.sizes)), 4)

    def test_a_quadratic_function_fails_on_a_slow_first_half_try_too(self):
        with self.assertRaises(self.failureException):
            self.fast(lambda n, k: n * n * 2e-6 * (3 if k == 3 else 1))

    def test_a_slow_first_try_passes(self):
        self.fast(lambda n, k: n * 5e-4 * (4 if k == 1 else 1))
        self.assertEqual(len(self.sizes), 2)

    def test_a_slow_machine_passes_when_the_work_is_linear(self):
        self.fast(lambda n, _k: n * 2e-3)
        self.assertEqual(len(self.sizes), 4)

    def test_work_far_over_the_limit_fails_at_once(self):
        with self.assertRaisesRegex(self.failureException, "over 5 times"):
            self.fast(lambda n, _k: n * 1e-2)
        self.assertEqual(len(self.sizes), 1)

    def test_no_other_test_compares_a_clock_with_a_limit(self):
        for p in sorted(pathlib.Path(__file__).resolve().parent.glob("test_*.py")):
            with self.subTest(file=p.name):
                self.assertNotRegex(p.read_text(encoding="utf-8"), r"time\.(?:perf_counter|time|monotonic)\(")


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
