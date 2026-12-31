"""Amendment 9 on made-up data: from the listing to the second calculation, with planted faults."""
import csv
import itertools
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import exp1
import exp2_first as first
from repro import Stop
from test_exp2_chain import HERE, Chain

APPROVED = "\n## Amendment 9 — made up\n\n**Date:** 1 January 2000\n**Approved by:** nobody, this is a test\n"


class WholeWay(Chain, unittest.TestCase):
    """The made-up world of test_exp2_chain.py, without the labelling."""

    # These tests of the full route need the labelling.
    for name in [n for n in dir(Chain) if n.startswith("test_")]:
        locals()[name] = None
    del name

    @classmethod
    def steps(cls):
        show, image = cls.outputs, ["--image", os.environ.get("EXP2_IMAGE") or "made-up@sha256:0"]
        for name in ("check_first.py",):
            shutil.copy(HERE / name, cls.pilot)
        cls.policies()
        cls.start("exp2_listing", "collect", stops="could not be read completely")
        cls.start("exp2_listing", "collect")
        cls.start("exp2_listing", "select")
        cls.start("exp2_collect", "files")
        cls.start("exp2_collect", "snapshot", stops="temporary errors")
        cls.start("exp2_collect", "snapshot")
        work, part = cls.root / "work", cls.root / "traces-0.jsonl"
        work.mkdir()
        for _ in range(6):
            if part.exists():
                break
            cls.try_start("exp2_collect", "trace-each", "--models", work, "--out", part, "--part", 0, "--parts", 1, *image)
        cls.start("exp2_collect", "merge", "--inputs", part, "--out", cls.data / "traces.jsonl")
        cls.start("exp2_first", "groups", stops="has no Amendment 9")
        amendments = cls.pilot / "amendments.md"
        amendments.write_text(amendments.read_text() + APPROVED.replace("nobody, this is a test", "[TO BE CONFIRMED]"))
        cls.start("exp2_first", "groups", stops="Amendment 9")
        amendments.write_text(amendments.read_text().replace("[TO BE CONFIRMED]", "nobody, this is a test"))
        cls.start("exp2_first", "run", "--core59", cls.core59, stops="run groups again")
        show["groups"] = cls.start("exp2_first", "groups")
        cls.start("exp2_first", "run", "--core59", cls.core59, stops="did not match any file")
        cls.commit()
        subprocess.run(["git", "-C", str(cls.repository), "rm", "-rq", "--cached", "pilot/data/exp2/hf_snapshot/cards"], check=True)
        subprocess.run(["git", "-C", str(cls.repository), "commit", "-qm", "without cards"], check=True)
        show["run"] = cls.start("exp2_first", "run", "--core59", cls.core59)
        cls.clean = cls.root / "clean"
        subprocess.run(["git", "clone", "-q", str(cls.repository), str(cls.clean)], check=True)
        cls.start("exp2_first", "run", "--core59", cls.core59, pilot=cls.clean / "pilot", stops="The model cards are missing")
        shutil.copytree(cls.pilot / "data/exp2/hf_snapshot/cards", cls.clean / "pilot/data/exp2/hf_snapshot/cards")
        cls.start("exp2_first", "run", "--core59", cls.clean / "evaluation/weights-only/weightsonly.json", pilot=cls.clean / "pilot")
        show["check"] = cls.check(cls.pilot)
        if os.environ.get("EXP2_KEEP"):
            shutil.copytree(cls.pilot / "results/exp2-first", Path(os.environ["EXP2_KEEP"]) / "first")

    @classmethod
    def check(cls, pilot, stops=None):
        return cls.start("check_first", "--pilot", pilot, "--core59", cls.core59, mode=None) if stops is None else subprocess.run(
            ["python3", "-B", str(HERE / "check_first.py"), "--pilot", str(pilot), "--core59", str(cls.core59)], capture_output=True, text=True)

    def table(self, name):
        with open(self.pilot / "results/exp2-first" / name, newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def test_both_calculations_agree_and_repeat(self):
        self.assertIn(" 0 differences", self.outputs["check"])
        one, two = ({p.name: p.read_bytes() for p in (base / "results/exp2-first").iterdir()} for base in (self.pilot, self.clean / "pilot"))
        self.assertEqual(one, two)
        self.assertEqual(set(one), {"limits.csv", "means.csv", "added_permissions.csv", "repositories.csv", "summary.md"})

    def test_values_by_hand(self):
        """yolov5: 12 repositories. Publishers 0 to 6 share a name, 7 and 8 use names only the analyzer finds, 9 its own."""
        found = {(r["test_case"], r["row"]): r for r in self.table("limits.csv") if (r["analysis"], r["part"]) == ("main", "all")}
        for row, value in (("P1", "0"), ("P4", "9"), ("P6", "11"), ("rescue by P6", "2")):
            self.assertEqual((found["yolov5", row]["in_every_case"], found["yolov5", row]["at_most"]), (value, value), row)
        self.assertEqual((found["yolov5", "rescue by P6"]["repositories"], found["yolov5", "rescue by P6"]["publishers_in_every_case"]), ("12", "2"))

    def test_no_decision_and_the_right_words(self):
        text = (self.pilot / "results/exp2-first/summary.md").read_text()
        self.assertIn("H2 was not tested as registered", text)
        for label in ("static analysis helps", "adds little", "no benefit observed", "inconclusive", "ata gate"):
            self.assertNotIn(label, text)
        for line in text.splitlines():
            if line.startswith("## ") and line != "## Gaps and limitations":
                self.assertIn("exploratory", line)
        self.assertFalse((self.pilot / "results/exp2").exists())
        entry = json.loads(next(p for p in self.pilot.rglob("*manifest*.json") if "exp2" in json.loads(p.read_text()).get("experiments", {})).read_text())
        self.assertIn("exploratory", entry["experiments"]["exp2"]["extra"]["analysis"])

    def test_most_links_holds_every_other_link(self):
        with open(self.data / "first/links.csv", newline="", encoding="utf-8") as handle:
            links = [tuple(r.values()) for r in csv.DictReader(handle)]
        few, many = ({k[1:] for k in links if k[0] == way} for way in first.WAYS)
        self.assertLess(few, many)

    def test_the_check_finds_planted_faults(self):
        def swap(name, column, change, where=lambda r: True):
            def fault(pilot):
                path = pilot / name
                with open(path, newline="", encoding="utf-8") as handle:
                    table = list(csv.DictReader(handle))
                row = next(r for r in table if where(r) and change(r[column]) != r[column])
                row[column] = change(row[column])
                path.write_bytes(exp1.csv_bytes(tuple(table[0]), [tuple(r.values()) for r in table]))
            return fault
        R, D = "results/exp2-first/", "data/exp2/first/"
        more = lambda v: str(int(v) + 1) if v else v
        def drop(name):
            def fault(pilot):
                lines = (pilot / name).read_bytes().splitlines(True)
                (pilot / name).write_bytes(b"".join(lines[:-1]))
            return fault
        def policy(pilot):
            path = pilot / "policies/p5/yolov5.json"
            value = json.loads(path.read_text())
            next(iter(value.values()))["globals"] = []
            path.write_text(json.dumps(value))
        faults = {
            "limit": swap(R + "limits.csv", "in_every_case", more), "at most": swap(R + "limits.csv", "at_most", more),
            "publishers": swap(R + "limits.csv", "publishers_at_most", more), "size": swap(R + "limits.csv", "repositories", more),
            "mean": swap(R + "means.csv", "mean_over_groups", lambda v: "0.123456"), "groups": swap(R + "means.csv", "publisher_groups", more),
            "added": swap(R + "added_permissions.csv", "most_in_a_fold", more),
            "one repository": swap(R + "repositories.csv", "P6, most links", lambda v: {"yes": "no", "no": "yes"}.get(v, v)),
            "a group": swap(D + "groups.csv", "group", lambda v: v + "+x"), "a link": drop(D + "links.csv"),
            "a missing line": drop(R + "limits.csv"), "a policy": policy,
        }
        for name, fault in faults.items():
            with self.subTest(name):
                pilot = self.root / "broken"
                shutil.copytree(self.pilot, pilot)
                fault(pilot)
                done = self.check(pilot, stops=True)
                shutil.rmtree(pilot)
                self.assertEqual((done.returncode, done.stderr), (1, ""), done.stdout)
                self.assertNotIn(" 0 differences", done.stdout)

    def test_changed_inputs_and_a_missing_settings_policy(self):
        pilot = self.root / "other/pilot"
        shutil.copytree(self.repository, self.root / "other")
        with open(pilot / "data/exp2/first/groups.csv", "ab") as handle:
            handle.write(b"x")
        self.start("exp2_first", "run", "--core59", pilot.parent / "evaluation/weights-only/weightsonly.json", pilot=pilot, stops="run groups again")
        self.git(pilot.parent, "checkout", "--", ".")
        for folder in ("p2", "p3", "p5", "p5_59"):  # failed 5 times, with a class list
            path = pilot / "policies" / folder / "generation.json"
            record = json.loads(path.read_text())
            record["libraries"]["transformers_settings"].update(status="missing", attempts=5, policy_sha256=None)
            path.write_text(json.dumps(record))
            (path.parent / "transformers_settings.json").unlink()
        self.git(pilot.parent, "add", "-A")
        self.git(pilot.parent, "commit", "-qm", "missing")
        self.start("exp2_first", "run", "--core59", pilot.parent / "evaluation/weights-only/weightsonly.json", pilot=pilot)
        text = (pilot / "results/exp2-first/summary.md").read_text()
        self.assertIn("P5 for transformers_settings. For", text)
        self.assertNotIn("C1 for transformers_settings", text)
        self.assertIn(" 0 differences", self.check(pilot))
        self.git(pilot.parent, "checkout", "-q", "--", ".")
        for folder in ("p2", "p3", "p5", "p5_59"):  # as if this case had never been generated
            path = pilot / "policies" / folder / "generation.json"
            record = json.loads(path.read_text())
            record["libraries"].pop("transformers_settings")
            path.write_text(json.dumps(record))
        (pilot / "policies/c1/transformers_settings.json").unlink()
        self.git(pilot.parent, "add", "-A")
        self.git(pilot.parent, "commit", "-qm", "without it")
        self.start("exp2_first", "run", "--core59", pilot.parent / "evaluation/weights-only/weightsonly.json", pilot=pilot)
        text = (pilot / "results/exp2-first/summary.md").read_text()
        self.assertIn("P5 for transformers_settings; C1 for transformers_settings", text)
        self.assertIn("transformers_settings: P6 could not be made", text)
        self.assertIn(" 0 differences", self.check(pilot))
        shutil.copy(HERE / "exp1.py", pilot / "data/exp2/rule4_decisions.csv")
        self.start("exp2_first", "groups", pilot=pilot, stops="Use exp2.py")


class Limits(unittest.TestCase):
    def test_every_set_of_answers_lies_between(self):
        """Tries all answers to six listed pairs, in 60 made-up studies."""
        rng = random.Random(20261227)
        for _ in range(60):
            own = {f"p{rng.randrange(7)}/r{i}": {"m.pt": frozenset(
                ("global", f"n{min(int(rng.expovariate(.35)), 11)}") for _ in range(rng.randint(1, 4)))} for i in range(12)}
            pairs = [p for p in itertools.combinations(sorted(own), 2) if exp1.publisher(p[0]) != exp1.publisher(p[1])]
            few = [("flair", *p, "1", "x") for p in rng.sample(pairs, rng.randint(0, 1))]
            listed = [("flair", *p, "4", "x") for p in rng.sample(pairs, 6)]
            core, static = frozenset([("global", "n0")]), {
                "P2": None, "P5": frozenset(("global", f"n{i}") for i in rng.sample(range(12), 4)), "C1": ["n3", "n4"]}
            one = lambda links: first.one_way(own, exp1.build_groups(own, links), links, core, static)["covered"]
            found = first.limits(one(few), one(sorted({*few, *listed})))
            self.assertIsNone(found["P2"])
            for n in range(7):
                for yes in itertools.combinations(listed, n):
                    now = one(sorted({*few, *yes}))
                    now.update({"rescue by P6": now["P6"] - now["P4"], "rescue by C1": now["C1"] - now["P4"]})
                    for row, sets in found.items():
                        if sets:
                            self.assertTrue(sets[0] <= now[row] <= sets[1], row)

    def test_second_calculation_on_random_studies(self):
        """Studies in which the two calculations really differ, written to files and calculated by both scripts."""
        rng, apart, silent = random.Random(9), 0, 0
        for study in range(25):
            with tempfile.TemporaryDirectory() as folder:
                pilot, data = Path(folder), {"repositories": {}, "links": {way: [] for way in first.WAYS}, "groups": {way: {} for way in first.WAYS},
                                             "gone": [], "unreachable": [], "untraceable": [], "official_left_out": [], "cards_unread": []}
                kind = lambda: rng.choice(("global", "invocation"))
                name = lambda: rng.choice(("", "yolov5.models.", "models.")) + f"n{min(int(rng.expovariate(.3)), 9)}"
                some = lambda n: frozenset((kind(), name()) for _ in range(n))
                core, core59, static, static59, candidates = some(3), some(2), {}, {}, []
                lists = lambda p: {"x": {"globals": sorted(n for k, n in p if k == "global"), "reduces": sorted(n for k, n in p if k == "invocation")}}

                def write(path, value):
                    (pilot / path).parent.mkdir(parents=True, exist_ok=True)
                    (pilot / path).write_text(value if isinstance(value, str) else json.dumps(value))
                for case in (*first.MODELS, exp1.SETTINGS_CASE):
                    own = {f"p{rng.randrange(8)}/r{i}": {f"m{j}.pt": some(rng.randint(1, 3)) for j in range(rng.randint(1, 2))} for i in range(rng.randint(2, 14))}
                    pairs = [p for p in itertools.combinations(sorted(own), 2)]
                    few = sorted({(case, *p, "1", "x") for p in rng.sample(pairs, min(len(pairs), rng.randint(0, 2)))})
                    asked = [] if case == exp1.SETTINGS_CASE else rng.sample(pairs, min(len(pairs), rng.randint(0, 8)))
                    data["repositories"][case] = own
                    candidates += [(case, *p, "card", "words") for p in asked]
                    for way, links in ((first.FEWEST, few), (first.MOST, sorted({*few, *((case, *p, "4", "words") for p in asked)}))):
                        data["links"][way] += links
                        data["groups"][way][case] = exp1.build_groups(own, links)
                    file = {"ultralytics": "yolov11"}.get(case, case)
                    static[case], static59[case] = {"C1": [name(), name()]}, {}
                    write(f"policies/c1/{file}.json", {"classes": static[case]["C1"]})
                    static59[case]["C1"] = static[case]["C1"]
                    for policy in ("P2", "P3", "P5"):
                        static[case][policy] = None if rng.random() < .1 else some(4)
                        if policy != "P5":
                            static59[case][policy] = static[case][policy]
                    static59[case]["P5"] = None if static[case]["P5"] is None else some(3)
                    for where, value in (*((p.lower(), static[case][p]) for p in ("P2", "P3", "P5")), ("p5_59", static59[case]["P5"])):
                        if value is not None:
                            write(f"policies/{where}/{file}.json", lists(value))
                write("policies/p1_core.json", lists(core))
                write("core59.json", lists(core59))
                write("data/traces.jsonl", "".join(json.dumps({"repository": r}) + "\n" for r in list(data["repositories"]["flair"])[:2]))
                write("data/exp2/first/clean_traces.jsonl", "".join(json.dumps({
                    "test_case": case, "repository": r, "globals": [n for k, n in f if k == "global"], "invocations": [n for k, n in f if k == "invocation"]}) + "\n"
                    for case, own in data["repositories"].items() for r, files in own.items() for f in files.values()))
                write("data/exp2/first/rule4_candidates.csv", exp1.csv_bytes(exp1.CANDIDATE_HEADER, candidates).decode())
                write("data/exp2/first/links.csv", exp1.csv_bytes(first.LINK_HEADER, [(w, *k) for w in first.WAYS for k in data["links"][w]]).decode())
                write("data/exp2/first/groups.csv", exp1.csv_bytes(first.GROUP_HEADER, [
                    (w, case, r, exp1.publisher(r), g) for w in first.WAYS for case, own in data["groups"][w].items() for r, g in own.items()]).decode())
                results = first.calculate(data, {"core": core, "core59": core59, "static": static, "static59": static59})
                files = first.result_files(data, results, {r.lower() for r in list(data["repositories"]["flair"])[:2]}, [], True)
                for path, content in files.items():
                    write(path, content.decode())
                done = subprocess.run([sys.executable, "-B", str(HERE / "check_first.py"), "--pilot", folder, "--core59", str(pilot / "core59.json")],
                                      capture_output=True, text=True)
                self.assertIn(" 0 differences", done.stdout, done.stdout + done.stderr)
                rows = [r for r in csv.DictReader(files["results/exp2-first/limits.csv"].decode().splitlines()) if r["row"] == "rescue by P6"]
                apart += sum(r["in_every_case"] != r["at_most"] for r in rows)
                silent += sum(r["at_most"] == "" for r in rows)
        self.assertGreater(apart, 50)  # otherwise this test would show little
        self.assertGreater(silent, 5)

    def test_more_coverage_with_more_links_stops(self):
        few = {p: set() for p in first.POLICIES}
        with self.assertRaises(Stop):
            first.limits(few, {**few, "P4": {"a/b"}})

    def test_prefix(self):
        names = frozenset(("global", n) for n in ("yolov5.models.common.Conv", "yolov5.utils.x", "yolov5.other", "a.yolov5.models.b"))
        self.assertEqual({n for _, n in first.shorten(names)}, {"models.common.Conv", "utils.x", "yolov5.other", "a.yolov5.models.b"})


if __name__ == "__main__":
    unittest.main()
