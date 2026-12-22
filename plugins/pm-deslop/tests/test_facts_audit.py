"""Fact and name checks from the December 2026 review: each fault with a case that must be refused or
passed, and controls that were right before and must stay so.
Run: python -I tests/test_facts_audit.py

Kinds as in test_regression.py: L (a fact lost or invented: check refuses), V (verify alone refuses),
H (the same facts in other words: verify and check pass), src-L and src-H (a source and no --before).
"""
from __future__ import annotations

import datetime
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as T  # noqa: E402
import deslop_facts as F  # noqa: E402
import deslop_names as N  # noqa: E402

CASES = {
    "scale": [
        ("src-L", "The budget is $1.2M.", "The budget is $1.2B."),
        ("src-L", "The budget is $1.2M.", "The budget is $1.2K."),
        ("src-L", "The budget is $12M.", "The budget is $12."),
        ("src-L", "We have 5M users.", "We have 5K users."),
        ("src-L", "We shipped 12 thousand units.", "We shipped 12 units."),
        ("src-L", "We shipped 1.5K units.", "We shipped 1.5M units."),
        ("src-L", "The deal is worth $1.2 trillion.", "The deal is worth $1.2 billion."),
        ("src-H", "The budget is $1.2M.", "The budget is $1.2 million."),
        ("src-H", "The budget is $1.2M.", "The budget is $1,200,000."),
        ("src-H", "The budget is $5M.", "The budget is $5m."),
        ("src-H", "The budget is $5 Million.", "The budget is $5M."),
        ("src-H", "We have 5K users.", "We have 5,000 users."),
        ("src-H", "We have 1.2-1.5M users.", "We have 1.2M to 1.5M users."),
        ("src-H", "We have 1.2M to 1.5M users.", "We have 1.2-1.5M users."),
        ("src-H", "The cable is 5m long.", "The cable is 5 m long."),
    ],
    "percent": [
        ("src-L", "We have 40 teams.", "We have 40% of teams."),
        ("src-L", "We have 40 teams.", "We grew 40%."),
        ("src-L", "We reached 40% of teams.", "We reached 40 teams."),
        ("src-L", "It costs $40.", "We have 40 teams."),
        ("src-H", "Churn is 40%.", "Churn is 40 percent."),
        ("src-H", "Churn is forty percent.", "Churn is 40%."),
        ("src-H", "Churn is 40%.", "Churn is forty percent."),
        ("src-H", "Churn fell from 8 to 11 percent.", "Churn fell from 8% to 11%."),
        ("src-H", "| Churn, % |\n| --- |\n| 40 |\n", "Churn is 40%."),
        ("src-H", "We have 40 teams and 40% of seats.", "40% of seats, 40 teams."),
        ("src-H", "Between 40 and 50% of teams use it.", "40% to 50% of teams use it."),
    ],
    "leading dot": [
        ("L", "The fee is .5% per call.", "The fee is .7% per call."),
        ("L", "The fee is .5% per call.", "The fee is 5% per call."),
        ("L", "It costs $.50 per call.", "It costs $.70 per call."),
        ("H", "The fee is .5% per call.", "The fee is 0.5% per call."),
        ("H", "It costs $.50 per call.", "It costs $0.50 per call."),
        ("H", "It took a while...5 teams waited.", "It took a while...5 teams waited, all told."),
    ],
    "currency after": [
        ("L", "The plan costs 49 \u20ac a month.", "The plan costs 49 \u00a3 a month."),
        ("L", "The plan costs 49\u20ac a month.", "The plan costs 49 a month."),
        ("L", "The plan costs 49k \u20ac a year.", "The plan costs 49k \u00a3 a year."),
        ("H", "The plan costs 49 \u20ac a month.", "The plan costs \u20ac49 a month."),
        ("H", "The plan costs 49 \u20ac a month.", "The plan costs 49 euros a month."),
        ("H", "The plan costs \u20ac 49 a month.", "The plan costs \u20ac49 a month."),
    ],
    "dollar of a country": [
        ("L", "It costs US$49 a seat.", "It costs US$59 a seat."),
        ("L", "It costs A$49 a seat.", "It costs A$59 a seat."),
        ("L", "It costs C$49 a seat.", "It costs C$59 a seat."),
        ("L", "It costs HK$49 a seat.", "It costs HK$59 a seat."),
        ("L", "It costs NZ$49 a seat.", "It costs NZ$59 a seat."),
        ("L", "It costs US$49 a seat.", "It costs A$49 a seat."),
        ("L", "It costs US$49 a seat.", "It costs $49 a seat."),
        ("L", "It costs $49 a seat.", "It costs US$49 a seat."),
        ("L", "It costs USD49 a seat.", "It costs USD59 a seat."),
        ("L", "It costs EUR49 a seat.", "It costs EUR59 a seat."),
        ("src-L", "It costs US$49 a seat.", "It costs US$59 a seat."),
        ("src-L", "The budget is US$1.2M.", "The budget is US$1.2B."),
        ("H", "It costs US$49 a seat.", "Each seat costs US$49."),
        ("H", "It costs US$49 a seat.", "It costs US$ 49 per seat."),
        ("H", "It costs C$49 a seat.", "It costs CA$49 a seat."),
        ("H", "It costs from US$49 to US$99.", "The cost runs from US$49 to US$99."),
        ("H", "It costs USD 49 a seat.", "It costs $49 a seat."),
    ],
    "degrees": [
        ("L", "Keep the rack at 20 \u00b0C.", "Keep the rack at 20 \u00b0F."),
        ("L", "Keep the rack at 20\u00b0C.", "Keep the rack at 20\u00b0F."),
        ("H", "Keep the rack at 20 \u00b0C.", "Keep the rack at 20\u00b0C."),
        ("H", "Keep the rack at 20 \u00b0C.", "Keep the rack at 20 degrees Celsius."),
        ("H", "Keep the rack at 20 \u00b0C.", "Keep the rack at 20C."),
        ("H", "Keep the rack between 20 and 25 \u00b0C.", "Keep the rack at 20\u00b0C to 25\u00b0C."),
    ],
    "curly apostrophe": [
        ("H", "Meet at 5 o\u2019clock to plan.", "Meet at 5 o'clock to plan."),
        ("L", "Meet at 5 o\u2019clock to plan.", "Meet at 6 o'clock to plan."),
        ("H", "The launch is Q1 \u201928.", "The launch is Q1 2028."),
        ("L", "The launch is Q1 \u201928.", "The launch is Q1 2029."),
    ],
    "number words": [
        ("V", "Two million users joined.", "Two users joined."),
        ("L", "Two million users joined.", "Two thousand users joined."),
        ("L", "Three hundred users joined.", "Three users joined."),
        ("H", "2 million users joined.", "Two million users joined."),
        ("H", "Two million users joined.", "2M users joined."),
        ("H", "Three hundred users joined.", "300 users joined."),
        ("H", "Three hundred and fifty users joined.", "350 users joined."),
        ("H", "Two thousand five hundred users joined.", "2,500 users joined."),
        ("H", "One hundred users joined.", "100 users joined."),
        ("H", "Two dozen teams joined.", "24 teams joined."),
        ("H", "2 dozen teams joined.", "24 teams joined."),
        ("H", "A dozen teams joined.", "12 teams joined."),
        ("H", "We added twenty-one teams.", "We added 21 teams."),
        ("H", "We added 21 teams.", "We added twenty-one teams."),
        ("L", "We added twenty-one teams.", "We added 20 teams."),
        ("L", "One team asked.", "The team asked."),
        ("H", "Two three-person teams joined.", "2 three-person teams joined."),
        ("L", "Two hundred five-person teams joined.", "205 teams joined."),
        ("H", "6 of the two hundred users left.", "6 of the 200 users left."),
    ],
    "symbol bounds": [
        ("L", "Error rate must stay <2%.", "Error rate must stay >2%."),
        ("L", "Error rate must stay <2%.", "Error rate must stay 2%."),
        ("L", "The plan needs \u22655 seats.", "The plan needs \u22645 seats."),
        ("L", "Latency is <= 200 ms.", "Latency is >= 200 ms."),
        ("H", "Error rate must stay <2%.", "Error rate must stay under 2%."),
        ("H", "Error rate must stay < 2%.", "Error rate must stay below 2%."),
        ("H", "The plan needs \u22655 seats.", "The plan needs at least 5 seats."),
        ("H", "The plan needs >= 5 seats.", "The plan needs 5 or more seats."),
        ("H", "Latency is \u2264200 ms.", "Latency is up to 200 ms."),
        ("H", "> 5 teams asked for it.", "5 teams asked for it."),
        ("H", "The flow goes from 3 -> 5 steps.", "The flow goes from 3 to 5 steps."),
        ("src-H", "We have 5 teams.", "We have <b>5</b> teams."),
    ],
    "accented names": [
        ("L", "We met Jos\u00e9 in M\u00fcnchen on Friday.", "We met Andr\u00e9 in K\u00f6ln on Friday."),
        ("L", "We met Jos\u00e9 on Friday.", "We met on Friday."),
        ("L", "We met Ren\u00e9e Dupont on Friday.", "We met Marie Dupont on Friday."),
        ("L", "\u00c5sa owns the plan.", "Lena owns the plan."),
        ("L", "We met Jos\u00e9 on Friday.", "We met Jos on Friday."),
        ("H", "We met Jos\u00e9 in M\u00fcnchen on Friday.", "On Friday we met Jos\u00e9 in M\u00fcnchen."),
        ("H", "We met Jos\u00e9 on Friday.", "We met Jose\u0301 on Friday."),
        ("H", "R\u00e9sum\u00e9 uploads rose.", "Uploads of r\u00e9sum\u00e9s rose."),
        ("H", "The caf\u00e9 list is long.", "The list of caf\u00e9s is long."),
        ("src-L", "We met Jos\u00e9 on Friday.", "We met Andr\u00e9 on Friday."),
    ],
    "lower case first names": [
        ("L", "The app runs on iOS.", "The app runs on macOS."),
        ("L", "It covers the iPhone app and the iPad app.", "It covers the iPhone app."),
        ("src-L", "The app runs on iOS.", "The app runs on macOS."),
        ("H", "The app runs on iOS.", "It runs on iOS."),
        ("H", "It covers iPhones.", "It covers the iPhone."),
        ("H", "The meter reads 40 kWh.", "The meter reads 40kWh."),
        ("H", "We dropped iOS 15 support.", "We dropped support for iOS 15."),
    ],
    "links and paths": [
        ("L", "Edit config/app.js now.", "Edit config/app.json now."),
        ("L", "Read docs/setup.md now.", "Read docs/setup.mdx now."),
        ("V", "See https://a.test/guide now.", "See https://a.test/guide-old now."),
        ("V", "It ships March 3.", "It ships March 30."),
        ("src-L", "See https://a.test/guide-old now.", "See https://a.test/guide now."),
        ("H", "See https://a.test/guide now.", "See **https://a.test/guide**."),
        ("H", "See https://a.test/guide now.", "See https://a.test/guide/ now."),
        ("H", "See https://a.test/guide.", "Did you see [it](https://a.test/guide)?"),
        ("H", "Edit config/app.js now.", "Now edit _config/app.js_."),
        ("H", "Edit config/app.js now.", "Edit `config/app.js`."),
        ("H", "Edit config/app.js now.", "Edit ./config/app.js."),
        ("L", "The export runs nightly.", "The export runs nightly. See docs/plan/roadmap.md."),
        ("L", "The export runs nightly.", "The export runs nightly. Run `rm -rf build`."),
        ("H", "Run npm install and read docs/setup.md.", "Run `npm install`; read `docs/setup.md`."),
        ("L", "Open C:\\logs\\export.txt now.", "Open C:\\logs\\import.txt now."),
        ("L", "Open C:\\logs\\export now.", "Open C:\\logs\\import now."),
        ("L", "Open .\\docs\\guide.md now.", "Open .\\docs\\setup.md now."),
        ("L", "Open C:/logs/export.txt now.", "Open D:/logs/export.txt now."),
        ("H", "Please open C:\\logs\\export.txt now.", "Open C:\\logs\\export.txt."),
        ("H", "Open C:\\Program Files\\App\\run.exe now.", "Now open C:\\Program Files\\App\\run.exe."),
    ],
    "dates": [
        ("L", "Accounts made after 2024.", "Accounts made before 2024."),
        ("L", "Ships before 2024, then stops.", "Ships in 2024, then stops."),
        ("H", "It ships by 2024.", "It ships in 2024."),
        ("H", "Accounts made after 2024.", "It covers accounts made after 2024."),
        ("L", "We ship before H2 for Acme.", "We ship after H2 for Acme."),
        ("H", "We ship before H2 for Acme.", "For Acme we ship before H2."),
        ("H", "We ship in the first half.", "We ship in H1."),
        ("H", "The plan is for FY26 H2.", "The plan is for H2 FY26."),
        ("src-L", "We ship soon.", "We ship in H2."),
        ("L", "The audit is due 3/4/2026.", "The audit is due 4/3/2026."),
        ("src-L", "The audit is due 3/4/2026.", "The audit is due 4/3/2026."),
        ("H", "The audit is due 03/04/2026.", "The audit is due 3/4/2026."),
        ("H", "The audit is due 3/4/2026.", "The audit is due March 4, 2026."),
        ("H", "The audit is due 03/14/2026.", "The audit is due March 14, 2026."),
        ("H", "The audit is due 03/14/2026.", "The audit is due 2026-03-14."),
        ("H", "The audit is due 14/3/2026.", "The audit is due 3/14/2026."),
        ("L", "The audit is due 03/14/2026.", "The audit is due 03/15/2026."),
        ("H", "3/4 of teams use it.", "It is used by 3/4 of teams."),
    ],
    "billing term": [
        ("L", "It is $29 per seat per month, when billed annually.", "It is $29 per seat per month, when billed monthly."),
        ("L", "It is $29 per seat per month, if billed annually.", "It is $29 per seat per month."),
        ("L", "It is $29 per seat per month (billed annually).", "It is $29 per seat per month."),
        ("H", "It is $29 per seat per month, when billed annually.", "It is $29 per seat per month, billed annually."),
        ("H", "It is $29 per seat per month (billed annually).", "It is $29 per seat per month, billed annually."),
    ],
    "version zero": [
        ("L", "Upgrade to version 3.10 first.", "Upgrade to version 3.1 first."),
        ("L", "It needs Python 3.10 or later.", "It needs Python 3.1 or later."),
        ("L", "Release 7.20 adds logs.", "Release 7.2 adds logs."),
        ("V", "Upgrade to v3.10 first.", "Upgrade to v3.1 first."),
        ("src-L", "It needs Python 3.10.", "It needs Python 3.1."),
        ("src-L", "It needs Python 3.1.", "It needs Python 3.10."),
        ("H", "It needs Python 3.10 or later.", "On Python, it needs 3.10 or later."),
        ("H", "Upgrade to version 3.0 first.", "Upgrade to v3 first."),
        ("H", "Upgrade to version 3.10 first.", "Upgrade to v3.10 first."),
        ("H", "It costs $3.50 a seat.", "It costs $3.5 a seat."),
    ],
    "missing and minus": [
        ("H", "The API returns 404 for missing files.", "Missing files return a 404 from the API."),
        ("H", "The build fails on missing fonts.", "Missing fonts break the build."),
        ("H", "The API returns an error for a missing invoice.", "A missing invoice triggers an error from the API."),
        ("L", "The API returns 404 for missing files.", "The API returns 404 for files."),
        ("H", "Team lacks SSO support.", "Team does not support SSO."),
        ("L", "Team is missing SSO support.", "Team has SSO support."),
        ("H", "Churn moved minus 3 points.", "Churn is down 3 points."),
        ("H", "Churn moved minus 3 points.", "Churn moved -3 points."),
        ("L", "Churn moved minus 3 points.", "Churn is up 3 points."),
        ("L", "It ships minus the export.", "It ships with the export."),
    ],
}


class Cases(unittest.TestCase):
    pass


def _case_test(cases):
    def test(self):
        import deslop_config as C  # noqa: PLC0415
        import deslop_gate as G  # noqa: PLC0415
        cfg = C.load()
        for kind, before, after in cases:
            with self.subTest(kind=kind, before=before, after=after):
                if kind.startswith("src-"):
                    new = F.added(after, F.Sources([before]))
                    self.assertEqual(bool(new), kind == "src-L", new)
                    continue
                _ok, rc, lines = F.verify(before, after)
                passed, out, _rp = G.run_check(after, cfg, before=before, floor=0, write=False)
                if kind == "H":
                    self.assertEqual(rc, 0, lines)
                    self.assertTrue(passed, out)
                else:
                    self.assertFalse(passed, out)
                    if kind == "V":
                        self.assertEqual(rc, 1, lines)
    return test


for _name, _cases in CASES.items():
    setattr(Cases, "test_" + _name.replace(" ", "_"), _case_test(_cases))


class NoMoney(unittest.TestCase):
    def test_a_shell_variable_or_a_cell_is_no_price(self):
        for text in ("Set path$2 first.", "Set PATH$2 first.", "Set MENUS$2 first.", "Set x_US$2 first.",
                     "Sum =A$1 here.", "Sum A$1:C$9 here."):
            with self.subTest(text=text):
                self.assertEqual([n.cur for n in F.number_occurrences(text) if n.cur], [])

    def test_a_country_dollar_is_its_own_currency(self):
        for text, cur in (("US$5", "us$"), ("AU$5", "a$"), ("-HK$5", "hk$"), ("$5", "usd"), ("USD5", "usd")):
            with self.subTest(text=text):
                self.assertEqual([n.cur for n in F.number_occurrences(text)], [cur])


class Weekday(unittest.TestCase):
    TODAY = datetime.date(2026, 12, 22)

    def test_a_time_or_a_count_is_no_day_of_the_month(self):
        for text in ("Meet Friday 3 pm at the office.", "On Friday 12 teams met.", "Friday 3pm works.",
                     "Send it Friday the 3 pm slot."):
            with self.subTest(text=text):
                self.assertEqual(F.weekday_problems(text, self.TODAY), [])

    def test_a_wrong_weekday_is_still_noted(self):
        for text in ("Meet Tuesday the 6th.", "Meet Tuesday 6.", "Meet on Friday 3, at noon.", "Meet Tue 29 Dec.",
                     "Meet Tuesday the 6th at 3 pm."):
            with self.subTest(text=text):
                got = F.weekday_problems(text, self.TODAY)
                self.assertEqual(len(got), 0 if "29" in text else 1, got)
        self.assertEqual(len(F.weekday_problems("Meet Fri 29 Dec.", self.TODAY)), 1)


class NameSets(T.TempDir, unittest.TestCase):
    SETS = [{"canonical": "Billing Service", "aliases": ["BS"]}]

    def _both(self, name, text):
        """(names rc, lint names a mix) for one file."""
        self.store.mkdir(exist_ok=True)
        (self.store / "config.json").write_text(json.dumps({"names": self.SETS}), encoding="utf-8")
        p = self.write(name, text)
        return T.run(["names", p], store=self.store).returncode, \
            "warning names" in T.run(["lint", p], store=self.store).stdout

    def test_front_matter_is_not_read(self):
        self.assertEqual(self._both("n.md", "---\ntags: BS\n---\n\nBilling Service is up.\n"), (0, False))

    def test_text_after_front_matter_or_a_rule_is_read(self):
        self.assertEqual(self._both("n.md", "---\ntags: x\n---\n\nBilling Service is up. BS is down.\n"), (1, True))
        self.assertEqual(self._both("n.md", "Billing Service is up.\n\n---\nBS is down.\n---\n"), (1, True))
        self.assertEqual(N.find_mixes("---\ntags: x\n---\nBS\nBilling Service", self.SETS)[0]["names"]["BS"], [4])

    def test_lint_skips_the_html_blocks_names_skips(self):
        for tag in ("pre", "code", "blockquote", "a"):
            with self.subTest(tag=tag):
                self.assertEqual(self._both("n.html", f"<p>Billing Service is up.</p><{tag}>BS</{tag}>"), (0, False))

    def test_code_is_skipped_as_the_lint_skips_it(self):
        fence = "`" * 4
        for code in (f"{fence}\n```\nBS\n```\nBS\n{fence}\n", "```\n~~~\nBS\n```\n", "Run ``BS `x` BS`` now.\n",
                     "Run `BS` now.\n", "```\nBS\n```\n"):
            with self.subTest(code=code):
                self.assertEqual(self._both("n.md", "Billing Service is up.\n\n" + code), (0, False))
                self.assertEqual(self._both("n.md", "Billing Service is up.\n\n" + code + "\nBS is down.\n"), (1, True))

    def test_html_text_and_markdown_are_still_read(self):
        self.assertEqual(self._both("n.html", "<p>Billing Service is up.</p><p>BS is down.</p>"), (1, True))
        self.assertEqual(self._both("n.md", "Billing Service is up. BS is down.\n"), (1, True))


if __name__ == "__main__":
    unittest.main(verbosity=1)
