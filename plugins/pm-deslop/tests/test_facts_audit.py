"""Fact checks from the December 2026 review: each fault with a case that must be refused or
passed, and controls that were right before and must stay so.
Run: python -I tests/test_facts_audit.py

Kinds as in test_regression.py: L (a fact lost or invented: check refuses), V (verify alone refuses),
H (the same facts in other words: verify and check pass), src-L and src-H (a source and no --before).
"""
from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common as T  # noqa: E402,F401
import deslop_facts as F  # noqa: E402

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
    "degrees": [
        ("L", "Keep the rack at 20 \u00b0C.", "Keep the rack at 20 \u00b0F."),
        ("L", "Keep the rack at 20\u00b0C.", "Keep the rack at 20\u00b0F."),
        ("H", "Keep the rack at 20 \u00b0C.", "Keep the rack at 20\u00b0C."),
        ("H", "Keep the rack at 20 \u00b0C.", "Keep the rack at 20 degrees Celsius."),
        ("H", "Keep the rack at 20 \u00b0C.", "Keep the rack at 20C."),
        ("H", "Keep the rack between 20 and 25 \u00b0C.", "Keep the rack at 20\u00b0C to 25\u00b0C."),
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


if __name__ == "__main__":
    unittest.main(verbosity=1)
