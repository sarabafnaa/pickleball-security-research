"""The two H3 calculations against each other, against published values and, if installed, SciPy.
Made-up groups only."""

import itertools
import json
import random
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import check_exp3 as check
import exp3_rules as rules

HERE = Path(__file__).resolve().parent
STATES = {"clean": rules.CLEAN, "stand-ins": rules.WITH_STAND_INS, "failed": rules.FAILED, "not-processed": rules.NOT_PROCESSED,
          "infrastructure": rules.INFRASTRUCTURE, "crash": rules.UNIDENTIFIED}


def both(entries, explained=()):
    """entries: [(status P4, covered P4, status P6, covered P6)]. Returns the differences and the first result."""
    names = [f"g{i}" for i in range(len(entries))]
    first = rules.h3({n: {"P4": {"status": a, "covered": b}, "P6": {"status": c, "covered": d}} for n, (a, b, c, d) in zip(names, entries)}, set(explained))
    say = lambda v: "yes" if v else "no"
    second = check.calculate([{"group": n, "status_p4": a, "covered_p4": say(b), "status_p6": c, "covered_p6": say(d)}
                              for n, (a, b, c, d) in zip(names, entries)], set(explained))
    return check.differences(second, json.loads(json.dumps(first, default=float))), first


def table(covered_loads, covered_fails, uncovered_loads, uncovered_fails):
    ok, bad = rules.CLEAN, rules.FAILED
    return ([(ok, True) * 2] * covered_loads + [(bad, True) * 2] * covered_fails
            + [(ok, False) * 2] * uncovered_loads + [(bad, False) * 2] * uncovered_fails)


class SecondCalculation(unittest.TestCase):
    def test_borders_of_the_registered_verdicts(self):
        """Section 8: disagreements allowed for "supported", and needed for "not supported"."""
        for n, allowed, refuted in ((29, 0, 7), (46, 1, 9), (60, 1, None), (61, 2, 11), (76, 3, 13)):
            for k, expected in ((allowed, "Supported"), (allowed + 1, "Inconclusive"),
                                *(((refuted - 1, "Inconclusive"), (refuted, "Not supported")) if refuted else ())):
                found, first = both(table(n - 10 - k, 0, k, 10) if n - 10 - k >= 0 else [])
                self.assertEqual(found, [])
                self.assertEqual(first["policies"]["P4"]["verdict"], expected, (n, k))

    def test_support_is_impossible_below_29_groups(self):
        self.assertFalse(check.below_ten_percent(0, 28))
        self.assertTrue(check.below_ten_percent(0, 29))
        for n in range(29):
            for uncovered in range(n + 1):
                found, first = both(table(n - uncovered, 0, 0, uncovered))
                self.assertEqual((found, first["policies"]["P4"]["verdict"]), ([], "Inconclusive"))

    def test_small_samples_expected_here(self):
        for n, needed in ((6, 3), (7, 3), (10, 4), (11, 4)):
            for k in range(n + 1):
                found, first = both(table(n - k, k, 0, 0))
                self.assertEqual((found, first["policies"]["P4"]["verdict"]), ([], "Not supported" if k >= needed else "Inconclusive"), (n, k))

    def test_every_table_of_up_to_12_groups(self):
        count = 0
        for n in range(13):
            for a, b, c in itertools.product(range(n + 1), repeat=3):
                if a + b + c <= n:
                    self.assertEqual(both(table(a, b, c, n - a - b - c))[0], [])
                    count += 1
        self.assertEqual(count, 1820)

    def test_random_samples_with_every_status(self):
        draw = random.Random(3)
        verdicts = set()
        for number in range(600):
            weights = draw.choice(((90, 4, 8, 0, 0, 0), (80, 5, 10, 2, 2, 1), (40, 10, 40, 4, 3, 3), (1, 1, 1, 1, 1, 1)))
            entries, right = [], draw.choice((.99, .985, .7))
            for _ in range(draw.randint(0, 110)):
                same = draw.random() < 0.9
                pick = lambda: draw.choices(list(STATES.values()), weights)[0]
                agree = lambda s: (s != rules.FAILED) if draw.random() < right else draw.random() < 0.5
                a, c = pick(), pick()
                entries.append((a, agree(a), a if same else c, agree(a if same else c)))
            explained = {f"g{i}" for i in range(len(entries))} if number % 2 else ()
            found, first = both(entries, explained)
            self.assertEqual(found, [], entries)
            verdicts |= {v["verdict"] for v in first["policies"].values()}
        self.assertEqual(verdicts, {"Supported", "Not supported", "Inconclusive"})

    def test_second_result_in_both_calculations(self):
        """Random samples with loads that our own limits stopped, under one or both policies."""
        import random
        chance = random.Random(3)
        kinds = [rules.CLEAN] * 12 + [rules.FAILED] * 3 + [rules.WITH_STAND_INS, rules.NOT_PROCESSED, rules.UNIDENTIFIED] + [rules.INFRASTRUCTURE] * 3
        differ = 0
        for _ in range(300):
            made = {f"g{i}": {p: {"status": chance.choice(kinds), "covered": chance.random() < .8, "own_limit": chance.random() < .6}
                              for p in ("P4", "P6")} for i in range(chance.choice((3, 7, 20, 45)))}
            first = json.loads(json.dumps(rules.h3(made), default=float))
            rows = [{"group": n, **{f"{k}_{p.lower()}": v for p, e in g.items() for k, v in (
                ("status", e["status"]), ("covered", "yes" if e["covered"] else "no"), ("own_limit", "yes" if e["own_limit"] else "no"))}} for n, g in made.items()]
            self.assertEqual(check.differences(check.calculate(rows), first), [])
            differ += len(first["limits_as_failed"]["put_back"]) > 0
        self.assertGreater(differ, 100)

    def test_published_values(self):
        self.assertEqual(check.fisher(3, 4, 4, 8), Fraction(17, 70))  # Fisher's tea tasting
        self.assertAlmostEqual(check.limits(0, 60)[1], .049, delta=.0006)  # table in section 8
        self.assertAlmostEqual(check.limits(1, 60)[1], .077, delta=.0006)
        self.assertAlmostEqual(check.limits(0, 7)[1], .348, delta=.0005)  # section 1, 7 groups
        self.assertAlmostEqual(check.limits(10, 10)[0], .05 ** .1, places=8)

    def test_against_scipy(self):
        try:
            from scipy.stats import binomtest, fisher_exact
        except ImportError:
            self.skipTest("SciPy is not installed")
        for n in (1, 6, 7, 29, 61, 76, 110):
            for k in range(n + 1):
                for side, mine in (("greater", check.limits(k, n)[0]), ("less", check.limits(k, n)[1])):
                    interval = binomtest(k, n, alternative=side).proportion_ci(.95, "exact")
                    self.assertAlmostEqual(interval.low if side == "greater" else interval.high, mine, places=6, msg=(k, n, side))
        draw = random.Random(5)
        for _ in range(500):
            a, b, c, d = (draw.randint(0, 30) for _ in range(4))
            if a + b + c + d:
                expected = fisher_exact([[a, b], [c, d]], alternative="greater").pvalue
                self.assertAlmostEqual(float(check.fisher(a, a + b, a + c, a + b + c + d)), expected, places=9)
                self.assertAlmostEqual(float(rules.fisher_greater(a, b, c, d)), expected, places=9)

    def test_a_wrong_result_is_found(self):
        first = json.loads(json.dumps(both(table(50, 0, 1, 10))[1], default=float))
        rows = [{"group": str(i), "status_p4": a, "covered_p4": "yes" if b else "no", "status_p6": c, "covered_p6": "yes" if d else "no"}
                for i, (a, b, c, d) in enumerate(table(50, 0, 1, 10))]
        for change in ({"disagree": 2}, {"upper": .2}, {"registered_verdict": "Inconclusive"}, {"fisher_p": .5}):
            wrong = json.loads(json.dumps(first))
            wrong["policies"]["P6"].update(change)
            self.assertEqual(len(check.differences(check.calculate(rows), wrong)), 1, change)

    def test_a_judgement_in_an_exploratory_result_is_found(self):
        """Amendment 9, F: no verdict, test or limit is stored, in whatever field."""
        states = table(5, 1, 1, 3) + [(rules.CLEAN, True, rules.FAILED, True)]
        rows = [{"group": f"g{i}", "status_p4": a, "covered_p4": "yes" if b else "no", "status_p6": c, "covered_p6": "yes" if d else "no"}
                for i, (a, b, c, d) in enumerate(states)]
        mine, registered = check.calculate(rows), both(states)[1]
        plain = lambda value: json.loads(json.dumps(value, default=float))
        full = plain(registered)
        first = plain(rules.without_verdict(registered))
        self.assertEqual(check.differences(mine, first, True), [])
        self.assertTrue(check.differences(mine, first))         # the settings say registered
        self.assertTrue(check.differences(mine, full, True))    # the settings say exploratory
        self.assertTrue(check.differences(mine, {**full, "exploratory": True}, True))
        changes = {
            "verdict": lambda x: x["policies"]["P4"].update(verdict="Supported"),
            "second verdict": lambda x: x["limits_as_failed"]["policies"]["P6"].update(verdict="Not supported"),
            "verdicts differ": lambda x: x["limits_as_failed"].update(verdicts_differ=["P4"]),
            "registered verdict": lambda x: x["policies"]["P4"].update(registered_verdict="Supported"),
            "p": lambda x: x["policies"]["P4"].update(fisher_p=.01),
            "limit": lambda x: x["policies"]["P4"].update(upper=0),
            "limit with excluded groups": lambda x: x["policies"]["P4"]["visibility"]["left_out"].update(upper=.07),
            "note": lambda x: x["policies"]["P4"]["notes"].append("the registered rule gives: Supported"),
            "a new field": lambda x: x.update(rate=.125),
            "a count": lambda x: x["policies"]["P4"].update(disagree=0),
        }
        for name, change in changes.items():
            with self.subTest(name):
                wrong = plain(first)
                change(wrong)
                self.assertTrue(check.differences(mine, wrong, True))

    def test_command_for_made_up_groups(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "groups.json"
            entry = lambda status, covered: {p: {"status": status, "covered": covered} for p in ("P4", "P6")}
            path.write_text(json.dumps({"groups": {**{f"a{i}": entry("clean", True) for i in range(55)}, **{f"b{i}": entry("failed", False) for i in range(6)}}}))
            done = subprocess.run([sys.executable, HERE / "exp3_rules.py", path], capture_output=True, text=True)
            self.assertEqual(json.loads(done.stdout)["policies"]["P6"]["verdict"], "Supported", done.stderr)

    def test_no_shared_code(self):
        text = (HERE / "check_exp3.py").read_text(encoding="utf-8")
        self.assertFalse([line for line in text.splitlines() if line.startswith(("import exp", "from exp", "import repro", "from repro"))])


if __name__ == "__main__":
    unittest.main()
