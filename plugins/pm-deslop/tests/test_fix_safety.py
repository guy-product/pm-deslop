"""What fix may touch, what the CLI says when an input or a setting cannot be read, and what the
learning loop keeps. Each class pairs the broken case with a control that must stay as it was.
Run: python -I tests/test_fix_safety.py"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as T  # noqa: E402
import deslop_config as C  # noqa: E402
import deslop_learn as LL  # noqa: E402
import deslop_lint as L  # noqa: E402
import deslop_vale as V  # noqa: E402

D = "\u2014"
CURLY = "\u2019"


def fixed(text):
    return L.fix(text)[0]


class Case(T.TempDir, unittest.TestCase):
    def config(self, text):
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "config.json").write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")

    def rules_file(self, *entries):
        self.store.mkdir(parents=True, exist_ok=True)
        (self.store / "rules.json").write_text(json.dumps({"rules": list(entries)}), encoding="utf-8")

    def cfg(self):
        return C.load(str(self.store))

    def cli(self, *args, stdin=None):
        return T.run(list(args), stdin=stdin, store=self.store)

    def learn(self, *args):
        r = self.cli("learn", *args)
        self.assertNotIn("Traceback", r.stderr)
        return r

    def patterns(self):
        return LL.load_patterns(LL.paths(str(self.store))["learned"])["patterns"]

    def bytes_file(self, name, data):
        p = self.tmp / name
        p.write_bytes(data)
        return p


class Grammar(unittest.TestCase):
    def test_have_the_ability_to_needs_a_finite_verb(self):
        for t in ("Users will have the ability to export.", "Viewers do not have the ability to export.",
                  "Do the admins have the ability to export?", "They need to have the ability to export.",
                  "Admins don't have the ability to export.", "You'll also have the ability to export.",
                  "Users will\nhave the ability to export.", "This lets users have the ability to export."):
            with self.subTest(text=t):
                self.assertEqual(fixed(t), t)
                f = [x for x in L.lint(t) if x["rule"] == "filler"]
                self.assertEqual([(x["fixable"], x["suggestion"]) for x in f], [(False, "be able to, or cannot")])

    def test_have_the_ability_to_is_still_fixed_where_it_reads(self):
        for a, b in (("Admins have the ability to export.", "Admins can export."),
                     ("Viewers will wait. Admins have the ability to export.", "Viewers will wait. Admins can export."),
                     ("- It will ship\n- Admins have the ability to export", "- It will ship\n- Admins can export"),
                     ("She has the ability to export.", "She can export.")):
            with self.subTest(text=a):
                self.assertEqual(fixed(a), b)

    def test_a_dash_before_a_contracted_clause_is_a_semicolon(self):
        for tail in ("we're on it.", f"we{CURLY}re on it.", "there's a fix coming.", "it's done.", "that's the plan.",
                     "we'll retry.", "they've shipped.", "let's wait.", "here's the plan."):
            with self.subTest(tail=tail):
                self.assertTrue(fixed(f"The export is slow {D} {tail}").startswith("The export is slow; "))

    def test_a_dash_before_a_bare_noun_is_left_alone(self):
        for t in (f"The deploy failed {D} customers noticed.", f"Reads grew {D} writes fell.",
                  f"The plan is safe {D} if it breaks, we roll back."):
            with self.subTest(text=t):
                self.assertEqual(fixed(t), t)
        self.assertEqual(fixed(f"The parser is old {D} with 3 forks."), "The parser is old, with 3 forks.")
        self.assertEqual(fixed(f"Ask Dana {D} which is slow."), "Ask Dana, which is slow.")

    def test_a_pair_of_dashes_changes_together(self):
        for t in (f"The export {D} 12 files in all {D} is done.", f"Run `sync` {D} it is fast {D} before you deploy.",
                  f"The export {D} the old one {D} is done {D} 12 files.",
                  f"The export {D} with all\nits files {D} is done."):
            with self.subTest(text=t):
                self.assertEqual(fixed(t), t)
        for a, b in ((f"The export {D} the old one {D} is done.", "The export, the old one, is done."),
                     (f"The export {D} the v2.1 build {D} is done.", "The export, the v2.1 build, is done."),
                     # A range dash is no half of a pair.
                     (f"Open 9{D}17 on weekdays {D} but not Friday.", f"Open 9{D}17 on weekdays, but not Friday."),
                     (f"- Old {D} but fast\n- 12 {D} 14 rows", f"- Old, but fast\n- 12 {D} 14 rows")):
            with self.subTest(text=a):
                self.assertEqual(fixed(a), b)

    def test_a_lower_case_name_keeps_its_case(self):
        for a, b in (("Additionally, iOS ships Friday.", "iOS ships Friday."),
                     ("It is worth noting that eBay pays late.", "eBay pays late."),
                     ("Furthermore, npm 9 is required.", "npm 9 is required."),
                     ("Moreover, config.json is read once.", "config.json is read once."),
                     ("Additionally, the export runs.", "The export runs."),
                     ("It is worth noting that on-call is Dana.", "On-call is Dana.")):
            with self.subTest(text=a):
                self.assertEqual(fixed(a), b)


class Protected(Case):
    """Code, link targets and front matter come out of fix byte for byte."""
    WORDS = "we utilize it in order to win"

    def test_code_links_and_front_matter_are_untouched(self):
        w = self.WORDS
        for t in (f"Run ``{w}`` now.", f"Run `` a ` {w} `` now.", f"Run `a\n{w}` now.",
                  f"````md\n```\n{w}\n```\n````\n", f"```\n~~~\n{w}\n~~~\n```\n", f"```md\n```js\n{w}\n```\n",
                  "[g]: ./utilize/a.md\n", '[g]: ./utilize/a.md "The title"\n', "[g]: <./my utilize a.md>\n",
                  "[n](./my utilize notes.md)", '[x](./utilize/a.md "Title")', "[x](./utilize/a_(utilize)_b.md)",
                  "[x](<./my utilize (old).md>)",
                  f"\ufeff---\ntitle: {w}\n---\n\nBody.\n", f"\ufeff```\n{w}\n```\n"):
            with self.subTest(text=t):
                self.assertEqual(fixed(t), t)
                self.assertNotIn("filler", {f["rule"] for f in L.lint(t)})

    def test_prose_beside_them_is_still_fixed(self):
        for a, b in (("Run ``x`` and utilize it.", "Run ``x`` and use it."),
                     ("````\n```\n````\nWe utilize it.", "````\n```\n````\nWe use it."),
                     ("```\nx\n```\nWe utilize it.\n```\ny\n```", "```\nx\n```\nWe use it.\n```\ny\n```"),
                     ("```x``` We utilize it.\nWe utilize it.", "```x``` We use it.\nWe use it."),
                     ("- a stray ` here\n- We utilize a ` there", "- a stray ` here\n- We use a ` there"),
                     ("A stray ` here.\n\nWe utilize a ` there.", "A stray ` here.\n\nWe use a ` there."),
                     ("[Dana]: we utilize it daily", "[Dana]: we use it daily"),
                     ("[x](./a.md) (we utilize it)", "[x](./a.md) (we use it)"),
                     ("\ufeffWe utilize it.", "\ufeffWe use it.")):
            with self.subTest(text=a):
                self.assertEqual(fixed(a), b)

    def test_a_bom_file_keeps_its_bom_and_front_matter(self):
        head = b"\xef\xbb\xbf---\ntitle: We utilize it\n---\n\n"
        p = self.bytes_file("b.md", head + b"We utilize it.\n")
        self.cli("fix", str(p))
        self.assertEqual(p.read_bytes(), head + b"We use it.\n")

    def test_each_line_keeps_its_own_line_end(self):
        for before, after in ((b"We utilize it.\nTwo.\r\nThree.\n", b"We use it.\nTwo.\r\nThree.\n"),
                              (b"We utilize it.\r\nTwo.\r\n", b"We use it.\r\nTwo.\r\n"),
                              (b"One.\r\nWe ship in order\nto win.\nTwo.\r\nThree.", b"One.\r\nWe ship to win.\nTwo.\r\nThree."),
                              (b"We utilize it.\nTwo.", b"We use it.\nTwo.")):
            with self.subTest(before=before):
                p = self.bytes_file("m.md", before)
                self.cli("fix", str(p))
                self.assertEqual(p.read_bytes(), after)

    def test_fix_lines_changes_only_those_lines(self):
        p = self.bytes_file("l.md", b"We utilize A.\nWe utilize B.\nWe utilize C.\n")
        r = self.cli("fix", "--lines", "2", str(p))
        self.assertEqual(p.read_bytes(), b"We utilize A.\nWe use B.\nWe utilize C.\n")
        self.assertIn("fixed 1; clean", r.stdout)
        # A fix that joins two lines moves the ones below it up.
        text, _n, lines = L.fix_lines("We ship in order\nto win.\nWe utilize B.\nWe utilize C.", lines={1, 2, 3})
        self.assertEqual((text, lines), ("We ship to win.\nWe use B.\nWe utilize C.", {1, 2}))
        self.assertEqual(L.fix("We ship in order\nto win.", lines={1})[0], "We ship in order\nto win.")

    def test_html_on_stdin_is_report_only(self):
        html = "<p>We utilize <code>utilize</code> now.</p>\n"
        r = self.cli("fix", "--format", "html", "-", stdin=html)
        self.assertEqual(r.stdout, html)
        self.assertIn("report-only", r.stderr)
        self.assertEqual(self.cli("fix", "-", stdin="We utilize it.\n").stdout, "We use it.\n")


class Html(unittest.TestCase):
    def rules(self, html):
        return {f["rule"] for f in L.lint(html, "html")}

    def test_code_and_quoted_blocks_are_not_read(self):
        for html in ("<p>Run <code>delve --utilize</code> now.</p>", "<pre><code>I hope this helps!</code></pre>",
                     "<blockquote>As of my last update, no.</blockquote>",
                     "<blockquote>a<blockquote>b</blockquote>As of my last update, no.</blockquote>",
                     '<PRE class="x">We delve into it.</PRE>'):
            with self.subTest(html=html):
                self.assertEqual(self.rules(html), set())

    def test_text_around_them_still_is(self):
        for html in ("<code>x</code><p>As of my last update, no.</p><code>y</code>", "<p><code>x As of my last update, no.</p>",
                     "<blockquote>a</blockquote><p>As of my last update, no.</p>", "<codex>As of my last update, no.</codex>"):
            with self.subTest(html=html):
                self.assertIn("cutoff-disclaimer", self.rules(html))
        self.assertIn("ai-leak", self.rules("<blockquote>https://x.test/?utm_source=chatgpt.com</blockquote>"))


class Settings(Case):
    def test_a_config_that_does_not_parse_is_named_and_writes_no_receipt(self):
        p = self.write("x.md", "The export runs nightly.\n")
        self.config('{"require_facts": true,}')
        for args in (["verify", p, p], ["facts", p, p], ["budget", p], ["names", p], ["receipt", p], ["voice"],
                     ["rules"], ["learn", "list"]):
            with self.subTest(cmd=args[0]):
                self.assertEqual(self.cli(*args).stderr.count("config.json"), 1)
        r = self.cli("check", p)
        self.assertEqual(r.returncode, 2)
        self.assertIn("config.json", r.stderr)
        self.assertFalse((self.store / "receipts").exists())
        self.config({"pass_mark": 80})
        r = self.cli("check", p)
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_a_rules_file_you_name_must_exist(self):
        p = self.write("x.md", "The export runs nightly.\n")
        r = self.cli("lint", "--rules", str(self.tmp / "no.json"), p)
        self.assertEqual(r.returncode, 2)
        self.assertIn("no.json", r.stderr)
        self.config({"rules_files": [str(self.tmp / "nope.json")]})
        self.assertIn("nope.json", self.cli("lint", p).stderr)
        self.config({})
        self.assertEqual(self.cli("lint", p).stderr, "")     # the store's own rules.json is optional

    def test_a_rules_file_saved_with_a_bom_is_read(self):
        p = self.write("x.md", "We leverage synergy.\n")
        text = json.dumps({"rules": [{"name": "house", "terms": {"synergy": "teamwork"}}]})
        for lead in ("", "\ufeff"):                     # PowerShell 5.1 writes the second kind
            self.store.mkdir(parents=True, exist_ok=True)
            (self.store / "rules.json").write_text(lead + text, encoding="utf-8")
            r = self.cli("lint", p)
            self.assertEqual(r.stderr, "")
            self.assertIn("house", r.stdout)

    def test_a_bad_allow_or_terms_entry_is_named_and_the_rest_runs(self):
        p = self.write("x.md", "We utilize it. It is really good.\n")
        self.config({"allow": {"filler": ["("], "intensifier": ["really"]}})
        self.rules_file({"name": "house", "terms": ["synergize"]}, {"name": "ai-vocab", "allow": ["(", "delve"]},
                        {"name": "hedge", "terms": ["x"]})
        r = self.cli("lint", p)
        self.assertNotIn("Traceback", r.stderr)
        for part in ("config allow: filler: '('", "house: terms must be", "ai-vocab: allow '('"):
            self.assertIn(part, r.stderr)
        self.assertIn("filler", r.stdout)
        self.assertNotIn("intensifier", r.stdout)
        rules = {x.name for x in L.load_rules(self.cfg(), str(self.store))}
        self.assertIn("ai-vocab", rules)

    def test_terms_as_a_list_over_a_default_rule(self):
        self.rules_file({"name": "filler", "terms": ["x"]})
        errors = []
        rules = {x.name for x in L.load_rules(self.cfg(), str(self.store), errors=errors)}
        self.assertEqual(len(errors), 1)
        self.assertIn("filler", rules)

    def test_a_rules_file_changes_the_names_rule(self):
        names = [{"canonical": "Billing Service", "aliases": ["payments backend"]}]
        text = "The Billing Service is up. The payments backend is slow."
        self.config({"names": names})

        def found():
            errors = []
            rules = L.load_rules(self.cfg(), str(self.store), errors=errors)
            self.assertEqual(errors, [])
            return [(f["level"], f["weight"]) for f in L.lint(text, rules=rules) if f["rule"] == "names"]
        self.assertEqual(found(), [("warning", 3)])
        self.rules_file({"name": "names", "level": "error", "weight": 9})
        self.assertEqual(found(), [("error", 9)])
        self.rules_file({"name": "names", "enabled": False})
        self.assertEqual(found(), [])


class Cli(Case):
    def test_usage_errors_exit_2(self):
        p = self.write("x.md", "The export runs nightly.\n")
        for args in (["check", p, "--floor", "abc"], ["check", p, "--pass-mark", "abc"], ["voice", "--store"],
                     ["facts", p], ["facts", p, str(self.tmp / "none.md")]):
            with self.subTest(args=args):
                r = self.cli(*args)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(self.cli("check", p, "--floor", "0", "--pass-mark", "80").returncode, 0)

    def test_a_text_inside_the_budget_passes_the_command_budget_prints(self):
        before = self.write("d.md", "the plan " * 50)
        for args, n in ((["--target", "60"], 60), (["--facts", "9"], 72), ([], 40), (["--target", "20"], 20)):
            with self.subTest(args=args):
                r = self.cli("budget", before, *args)
                self.assertIn(f"Write at most {n} words", r.stdout)
                after = self.write("a.md", "the plan " * (n // 2))
                opts = re.search(r"verify <before> <after> (.*?) \(", r.stdout).group(1).split()
                self.assertEqual(self.cli("verify", before, after, *opts).returncode, 0)
                over = self.write("o.md", "the plan " * (n // 2 + 1))
                self.assertEqual(self.cli("verify", before, over, *opts).returncode, 2)

    def test_command_help_prints_the_whole_options_block(self):
        self.assertIn("whatever the floor).", self.cli("verify", "-h").stdout)
        out = self.cli("budget", "-h").stdout
        self.assertIn("--facts N or FILE", out)
        self.assertIn("quotes included.", out)
        self.assertNotIn("Facts options", out)

    def test_rules_marks_what_the_strict_preset_turns_on(self):
        rows = {ln.split()[0]: ln for ln in self.cli("rules").stdout.split("Off by default")[1].splitlines()[1:] if ln}
        for name in ("semicolon", "exclamation", "exclamation-any"):
            self.assertNotIn("(strict)", rows[name])
        self.assertIn("(strict)", rows["long-bullet"])
        self.config({"presets": ["strict"]})
        self.assertNotIn("(strict)", self.cli("rules").stdout.split("Off by default")[1].split("\n", 1)[1])

    def test_measure_median_and_percentile(self):
        a, b = self.write("a.md", "One two three."), self.write("b.md", "One two three four five six seven eight nine ten.")
        self.assertIn("Words per text: median 6.5, longest 10", self.cli("voice", "measure", a, b).stdout)
        ten = self.write("t.md", "\n".join(" ".join(["Word"] * n) for n in range(1, 11)))
        self.assertIn("median 5.5, 90th percentile 9, longest 10", self.cli("voice", "measure", ten).stdout)
        self.assertIn("median 3, 90th percentile 3, longest 3", self.cli("voice", "measure", a).stdout)

    def test_measure_leaves_out_every_kind_of_code(self):
        p = self.write("a.md", "Run ``alpha ` beta`` now.\n````\n```\ngamma delta\n```\n````\n")
        self.assertIn("Words per text: median 2,", self.cli("voice", "measure", p).stdout)

    def test_a_pattern_the_shell_did_not_expand(self):
        self.write("chat/a.md", "Hi Dana, the export is done.")
        self.write("chat/b.md", "The import is next.")
        pat = os.path.join(str(self.tmp), "chat", "*.md")
        self.assertIn("Texts: 2,", self.cli("voice", "measure", pat).stdout)
        r = self.cli("score", "--pass-mark", "85", pat)
        self.assertEqual((r.returncode, r.stdout.count("score 100/100")), (0, 2))
        self.assertIn("2 file(s)", self.learn("accept", pat).stdout)
        self.assertEqual(self.cli("score", os.path.join(str(self.tmp), "*.none")).returncode, 2)
        self.assertEqual(L.expand_files(["-", "a.md"]), ["-", "a.md"])

    def test_receipt_answers_as_the_gate_does(self):
        p = self.write("m.md", "The nightly export writes one file per table.\n")
        self.assertEqual(self.cli("check", p).returncode, 0)
        self.assertEqual(self.cli("receipt", p).returncode, 0)
        self.config({"require_facts": True})
        self.assertEqual(self.cli("receipt", p).returncode, 1)
        self.assertEqual(self.cli("check", p, "--source", p).returncode, 0)
        self.assertEqual(self.cli("receipt", p).returncode, 0)

    def test_vale_patterns_use_escapes_re2_has(self):
        rules = L.load_rules(dict(C.load(), presets=["strict"]), learned=False)
        out = self.tmp / "vale"
        V.export(str(out), rules=rules)
        text = "".join(f.read_text(encoding="utf-8") for f in (out / "Deslop").glob("*.yml"))
        self.assertIsNone(re.search(r"\\[uU][0-9a-fA-F]", text))
        self.assertIn(r"\x{2600}-\x{27bf}\x{1f300}-\x{1faff}", text)
        self.assertEqual(V._re2_escapes(r"\\u2600 \w"), r"\\u2600 \w")


class Learned(Case):
    def level(self, phrase):
        return [(e["level"], bool(e.get("stated"))) for e in self.patterns() if e["word"] == phrase]

    def test_a_rule_stated_later_does_not_expire(self):
        self.learn("add", "--phrase", "touch base", "--quote", "say talk instead of touch base", "--today", "2026-01-01")
        self.learn("add", "--phrase", "circle back", "--quote", "say return", "--today", "2026-01-10")
        self.learn("add", "--phrase", "touch base", "--quote", "never write touch base", "--today", "2026-01-10")
        self.assertEqual(self.level("touch base"), [("error", True)])
        self.learn("maintain", "--today", "2026-06-15")
        self.assertEqual([e["word"] for e in self.patterns()], ["touch base"])

    def test_the_rule_flag_is_not_a_duplicate(self):
        for args in ([], ["--rule"]):
            self.learn("add", "--phrase", "touch base", *args)
        self.assertEqual(self.level("touch base"), [("error", True)])
        self.assertIn("already logged", self.learn("add", "--phrase", "touch base", "--rule").stdout)
        self.assertIn("already logged", self.learn("add", "--phrase", "touch base").stdout)

    def test_a_rule_statement_with_a_curly_apostrophe(self):
        self.learn("add", "--phrase", "touch base", "--quote", f"don{CURLY}t use touch base")
        self.learn("add", "--phrase", "circle back", "--quote", "say return")
        self.assertEqual(self.level("touch base"), [("error", True)])
        self.assertEqual(self.level("circle back"), [("warning", False)])

    def test_a_curly_phrase_is_the_straight_one(self):
        self.learn("add", "--phrase", f"we{CURLY}re super excited", "--rule")
        rules = L.load_rules(self.cfg(), str(self.store))
        for a in ("'", CURLY):
            self.assertIn("learned:we-re-super-excited",
                          {f["rule"] for f in L.lint(f"Hi, we{a}re super excited.", rules=rules)})
        self.assertIn("already logged", self.learn("add", "--phrase", "we're super excited", "--rule").stdout)
        self.assertEqual(self.learn("drop", "--phrase", "we're super excited").returncode, 0)
        self.assertEqual(self.patterns(), [])

    def test_a_stored_curly_pattern_fires(self):
        self.store.mkdir(parents=True)
        (self.store / "learned.json").write_text(json.dumps({"patterns": [
            {"word": f"let{CURLY}s sync", "slug": "x", "pattern": f"let{CURLY}s sync", "level": "error"}]}),
            encoding="utf-8")
        rules = L.load_rules(self.cfg(), str(self.store))
        self.assertIn("learned:x", {f["rule"] for f in L.lint(f"So let{CURLY}s sync.", rules=rules)})

    def test_a_phrase_in_curly_accepted_text_is_refused(self):
        self.learn("accept", self.write("mine.md", f"Well, that{CURLY}s wild stuff.\n"))
        self.assertIn("fires on your accepted text", self.learn("add", "--phrase", "that's wild stuff").stdout)

    def test_a_switched_off_rule_catches_nothing(self):
        self.assertIn("already caught by intensifier", self.learn("add", "--phrase", "really", "--rule").stdout)
        self.config({"disable": ["intensifier"]})
        self.learn("promote")
        self.assertEqual(self.level("really"), [("error", True)])

    def test_two_phrases_never_share_a_rule_name(self):
        ru = ["\u043f\u0440\u0438\u0432\u0435\u0442 \u043c\u0438\u0440", "\u0434\u043e\u0431\u0440\u044b\u0439 \u0434\u0435\u043d\u044c"]
        for p in ("touch base", "touch-base", *ru):
            self.learn("add", "--phrase", p, "--rule")
        self.assertEqual([e["slug"] for e in self.patterns()], ["touch-base", "touch-base-2", "phrase", "phrase-2"])
        self.learn("retire", "--rule", "learned:touch-base")
        self.learn("promote")
        self.assertEqual([e["word"] for e in self.patterns()], ["touch-base", *ru])
        self.learn("restore", "--rule", "learned:touch-base")
        self.assertEqual({e["slug"]: e["word"] for e in self.patterns()}["touch-base"], "touch base")

    def test_an_old_store_with_a_shared_name_loses_neither(self):
        for p in ("touch base", "touch-base"):
            self.learn("add", "--phrase", p, "--rule")
        P = LL.paths(str(self.store))
        data = LL.load_patterns(P["learned"])
        for e in data["patterns"]:
            e["slug"] = "touch-base"
        LL.save_patterns(P["learned"], data)
        self.learn("retire", "--rule", "learned:touch-base")
        self.learn("promote")
        self.assertEqual(self.patterns(), [])
        self.learn("restore", "--rule", "learned:touch-base")
        self.assertEqual({e["word"] for e in self.patterns()}, {"touch base", "touch-base"})

    def test_words_in_a_diffed_draft_state_no_rule(self):
        for i, word in enumerate(("always", "always")):
            tail = ("the sales leads in May", "our partner team in June")[i]
            a = self.write(f"a{i}.md", f"We {word} touch base with {tail}.\n")
            b = self.write(f"b{i}.md", f"We {word} meet with {tail}.\n")
            self.learn("diff", a, b, "--add", "--today", "2026-01-01")
        self.assertEqual(self.level("touch base"), [("warning", False)])
        self.assertNotIn("does not expire", self.learn("review", "--today", "2026-01-02").stdout)
        self.learn("maintain", "--today", "2026-06-15")
        self.assertEqual(self.patterns(), [])

    def overridden(self, rule):
        self.store.mkdir(parents=True, exist_ok=True)
        for name, n in (("hits", 4), ("overrides", 2)):
            (self.store / f"{name}.jsonl").write_text("".join(
                json.dumps({"date": f"2026-12-0{d}", "rule": rule, "n": n}) + "\n" for d in (1, 2, 3)), encoding="utf-8")
        LL.maintain(self.cfg(), "2026-12-10", force=True)
        return set(LL.load_proposals(str(self.store))), LL.load_patterns(LL.paths(str(self.store))["learned"])

    def test_a_rule_raised_to_error_is_major(self):
        self.config({"presets": ["strict"]})
        props, data = self.overridden("em-dash")
        self.assertEqual((props, data.get("retired_rules")), ({"em-dash"}, []))

    def test_a_rule_raised_by_your_rules_file_is_major_and_a_warning_is_not(self):
        self.rules_file({"name": "em-dash", "level": "error"})
        self.assertIn("em-dash", LL.major_rules(self.cfg()))
        self.rules_file({"name": "em-dash", "level": "error", "major": False})
        self.assertNotIn("em-dash", LL.major_rules(self.cfg()))
        self.rules_file()
        _props, data = self.overridden("em-dash")
        self.assertEqual([r["name"] for r in data["retired_rules"]], ["em-dash"])

    def test_old_hits_are_archived_not_deleted(self):
        self.store.mkdir(parents=True)
        old, new = {"date": "2025-01-01", "rule": "filler", "n": 1}, {"date": "2026-12-01", "rule": "filler", "n": 2}
        for name in ("hits", "overrides"):
            (self.store / f"{name}.jsonl").write_text(json.dumps(old) + "\n" + json.dumps(new) + "\n", encoding="utf-8")
        self.learn("maintain", "--today", "2026-12-10")
        for name in ("hits", "overrides"):
            self.assertEqual(LL.read_rows(self.store / f"{name}.jsonl"), [new])
            self.assertEqual(LL.read_rows(self.store / f"{name}-archive-2025.jsonl"), [old])

    def test_a_long_expiry_keeps_the_hits_it_reads(self):
        self.config({"learn": {"expire_days": 500}})
        self.learn("add", "--phrase", "touch base", "--today", "2025-01-01")
        (self.store / "hits.jsonl").write_text(
            json.dumps({"date": "2025-12-01", "rule": "learned:touch-base", "n": 1}) + "\n", encoding="utf-8")
        for day in ("2026-12-10", "2026-12-11"):
            self.learn("maintain", "--today", day)
        self.assertEqual([e["word"] for e in self.patterns()], ["touch base"])


if __name__ == "__main__":
    unittest.main()
