"""Tests for Experiment 1 on small made-up data with known answers.

    python3 -m unittest -v test_exp1

Nothing here reads the real trace file or uses the network.
"""

import contextlib
import csv
import hashlib
import http.client
import io
import itertools
import json
import random
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
import urllib.response
from fractions import Fraction as F
from pathlib import Path
from unittest import mock

import collect_hf_metadata as collect
import exp1
import export_p1
import repro

CORE = {"torch.A"}
U = "ultralytics"

# Ten made-up repositories in five publisher groups. Worked by hand:
#   publisher hold-out, P4: A 1, B 1/2 (y is only in b2), C 1, D 0 (w is only in D), E 1 -> 0.7
#   leave-one-model-out, P4: as above, but D 1 -> 0.9
#   P1: only c1 needs nothing beyond the core -> 0.1
TOY = {
    "pubA/a1": "x", "pubA/a2": "x", "pubB/b1": "x", "pubB/b2": "xy", "pubC/c1": "",
    "pubC/c2": "z", "pubD/d1": "w", "pubD/d2": "w", "pubE/e1": "x", "pubE/e2": "z",
}


def toy_repositories():
    return {r: {"best.pt": {"torch.A"} | {f"lib.{c}" for c in letters}} for r, letters in TOY.items()}


def line(repository, tags, files):
    cells = "".join(f"{n}|{', '.join(i)}|[]|" for n, i in files.items())
    return f"{repository}|{tags!r}|{cells}"


def toy_trace():
    lines = [
        line(r, ["Ultralytics"], {"best.pt": ["from torch import A"] + [f"from lib import {c}" for c in letters]})
        for r, letters in TOY.items()
    ]
    lines.append(line("other/nothing", ["bert"], {"model.bin": ["from q import Q"]}))
    return ("\n".join(lines) + "\n").encode()


def record(repository, files=(), card=None, base_model=None, status="ok"):
    return {
        "repository": repository, "status": status, "base_model": base_model, "card": card, "card_text": "",
        "files": [{"path": p, "size": 1, "sha256": s} for p, s in files],
    }


class Reading(unittest.TestCase):
    def test_trailing_separator_is_optional(self):
        with_end = exp1.parse_line("a/b|['T']|f.pt|from x import y|[]|")
        self.assertEqual(with_end, exp1.parse_line("a/b|['T']|f.pt|from x import y|[]"))
        self.assertEqual(with_end, ("a/b", {"t"}, {"f.pt": {"from x import y"}}))

    def test_unreadable_row_stops(self):
        good = b"a/a|['t']|f.pt|from x import y|[]|\n"
        for bad in (b"a/b|['t']|f.pt|from x import y", b"a/b|not a list|f.pt|from x import y|[]|", b"a/b"):
            with self.assertRaises(exp1.UnreadableRow) as caught:
                exp1.read_trace(good + bad + b"\n" + good)
            self.assertEqual(caught.exception.row[:2], (2, "a/b"))

    def test_windows_line_endings(self):
        """The frozen file uses them; a kept carriage return would break every row."""
        unix = toy_trace() + b"x/y|['t']|f.pt|from x import y|[]\n"  # last row without trailing separator
        windows = unix.replace(b"\n", b"\r\n")
        self.assertEqual(exp1.read_trace(windows), exp1.read_trace(unix))
        self.assertEqual(len(exp1.read_trace(windows)[0]), 12)

    def test_import_names(self):
        self.assertEqual(exp1.permission("from a.b import C"), "a.b.C")
        self.assertEqual(exp1.permission("from __main__ import C"), "__main__.C")
        for bad in ("import a", "from a import b as c", "a.b"):
            with self.assertRaises(exp1.Stop):
                exp1.permission(bad)

    def test_repeated_rows(self):
        data = "\n".join([
            "a/One|['x']|f.pt|from m import p, from m import q|[]|",
            "A/one|['y']|f.pt|from m import q,from m import p|[1]|",  # same, other order
            "a/two|['x']|f.pt|from m import p|[]|",
            "a/two|['x']|f.pt|from m import q|[]|",  # differs
        ]).encode()
        rows, exclusions, counts = exp1.read_trace(data)
        self.assertEqual([r[1] for r in rows], ["a/One"])
        self.assertEqual([e[0] for e in exclusions], [2, 3, 4])
        self.assertEqual((counts["identical"], counts["conflicting"]), (1, {"a/two"}))

    def test_same_file_twice_stops(self):
        with self.assertRaises(exp1.Stop):
            exp1.parse_line("a/b|[]|f.pt|from x import y|[]|f.pt|from x import z|[]|")


class Selection(unittest.TestCase):
    def select(self, repository, tags, files):
        return exp1.select([(1, repository, set(tags), {n: set(i) for n, i in files.items()})])

    def test_cases(self):
        self.assertEqual(exp1.cases_by_tag_or_name("a/b", {"yolov5", U}), [U])
        self.assertEqual(exp1.cases_by_tag_or_name("a/b", {"yolov5"}), ["yolov5"])
        self.assertEqual(exp1.cases_by_tag_or_name("a/My-PyAnnote", set()), ["pyannote"])
        self.assertEqual(exp1.cases_by_tag_or_name("flair/x", set()), [])

    def test_files(self):
        i = ["from m import p"]
        files = {"a.pt": i, "optimizer.pt": i, "empty.pt": [], "training_args.bin": i, "A.PT": i}
        selected, exclusions = self.select("a/b", [U], files)
        self.assertEqual(list(selected[U]["a/b"]), ["a.pt"])
        self.assertEqual(list(selected["transformers_settings"]["a/b"]), ["training_args.bin"])
        self.assertEqual([e[3] for e in exclusions], ["empty.pt", "optimizer.pt", "training_args.bin"])

    def test_no_files(self):
        self.assertEqual(self.select("a/b", [U], {})[1][0][4], "no traced files")

    def test_matching_repository_without_eligible_file(self):
        selected, exclusions = self.select("a/b", ["flair"], {"other.bin": ["from m import p"]})
        self.assertEqual(selected["flair"], {})
        self.assertEqual([e[1:] for e in exclusions],
                         [("a/b", "flair", "", "matching repository with no eligible file")])
        self.assertEqual(self.select("a/b", ["bert"], {"other.bin": ["from m import p"]})[1], [])

    def test_agrees_with_metadata_script(self):
        """Two separately written readers must give the same sample."""
        generator = random.Random(1)
        tags = ["flair", "pyannote", "yolov5", "ultralytics", "ultralyticsplus", "other"]
        names = ["pytorch_model.bin", "best.pt", "x.pt", "training_args.bin", "y.txt"]
        lines = [
            line(f"p{i % 40}/{generator.choice(['m', 'pyannote-m'])}{i % 90}", generator.sample(tags, 2),
                 {n: [f"from m import {generator.choice('ab')}"] for n in generator.sample(names, 2)})
            for i in range(300)
        ]
        data = "\r\n".join(lines).encode()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "t.csv")
            path.write_bytes(data)
            kept, _, conflicting = collect.remove_repeats(collect.read_rows(path))
        theirs = {
            (case, r, tuple(sorted(files)))
            for _, r, t, traced in kept
            for case, files in collect.test_cases(r, t, [n for n, _ in traced]).items()
        }
        rows, _, counts = exp1.read_trace(data)
        selected, _ = exp1.select(rows)
        ours = {(c, r, tuple(sorted(f))) for c in selected for r, f in selected[c].items()}
        self.assertEqual(ours, theirs)
        self.assertEqual(counts["conflicting"], {c.lower() for c in conflicting})
        self.assertGreater(len(ours), 50)


class LinksAndGroups(unittest.TestCase):
    def rules(self, files_a, files_b, snapshot=None, names=("a/m", "b/n"), case=U):
        repositories = {names[0]: dict.fromkeys(files_a, {"p"}), names[1]: dict.fromkeys(files_b, {"p"})}
        return [link[3] for link in exp1.automatic_links(case, repositories, snapshot or {})]

    def test_rule_1_uses_only_traced_names_in_any_folder(self):
        def snapshot(path):
            return {"a/m": record("a/m", [("best.pt", "h1")]), "b/n": record("b/n", [(path, "h1")])}
        self.assertEqual(self.rules(["best.pt"], ["best.pt"], snapshot("sub/best.pt")), ["1"])
        self.assertEqual(self.rules(["best.pt"], ["best.pt"], snapshot("other.pt")), [])
        none = {"a/m": record("a/m", [("best.pt", None)]), "b/n": record("b/n", [("best.pt", None)])}
        self.assertEqual(self.rules(["best.pt"], ["best.pt"], none), [])

    def test_rule_2(self):
        self.assertEqual(self.rules(["Yolo-X.pt"], ["yolo-x.pt"]), ["2"])
        self.assertEqual(self.rules(["Best.pt"], ["best.pt"]), [])

    def test_rule_3(self):
        self.assertEqual(self.rules(["best.pt"], ["best.pt"], names=("a/M", "b/m")), ["3"])

    def test_rule_4_base_model_never_links_by_itself(self):
        snapshot = {"a/m": record("a/m", base_model=["B/N", "outside/x"]), "b/n": record("b/n", base_model="outside/x")}
        self.assertEqual(self.rules(["best.pt"], ["best.pt"], snapshot), [])
        repositories = {"a/m": {}, "b/n": {}}
        signal = (U, "a/m", "b/n", "base_model", "B/N")
        self.assertEqual(exp1.rule4_candidates(U, repositories, snapshot), [signal])
        self.assertEqual(exp1.rule4_candidates(exp1.SETTINGS_CASE, repositories, snapshot), [])
        yes = dict(decision_labeller_1="yes", decision_labeller_2="yes", final_decision="yes", resolution="")
        row = dict(zip(exp1.CANDIDATE_HEADER, signal), **yes)
        with self.assertRaisesRegex(exp1.Stop, "base_model alone"):
            exp1.rule4_links([row], [signal], {U: repositories}, snapshot)
        with self.assertRaisesRegex(exp1.Stop, "base_model alone"):
            disputed = dict(row, decision_labeller_1="no", resolution="settled as yes")
            exp1.rule4_links([disputed], [signal], {U: repositories}, snapshot)
        snapshot["b/n"]["card_text"] = "The files in m are a conversion of this model."
        card = dict(row, repository_a="b/n", repository_b="a/m", source="card", evidence=snapshot["b/n"]["card_text"])
        links = exp1.rule4_links([row, card], [signal], {U: repositories}, snapshot)
        self.assertEqual([link[:4] for link in links], [(U, "a/m", "b/n", "4")])
        self.assertIn("card of b/n", links[0][4])
        no = dict(row, decision_labeller_1="no", decision_labeller_2="no", final_decision="no")
        self.assertEqual(exp1.rule4_links([no], [signal], {U: repositories}, snapshot), [])

    def test_rule_4_needs_a_decision_and_real_evidence(self):
        selected = {U: {"a/m": {}, "b/yolo-n": {}}}
        snapshot = {"a/m": record("a/m"), "b/yolo-n": record("b/yolo-n")}
        snapshot["a/m"]["card_text"] = "Hello. This mirrors yolo-n exactly. Bye."
        candidates = exp1.rule4_candidates(U, selected[U], snapshot)
        self.assertEqual(candidates, [(U, "a/m", "b/yolo-n", "card", "This mirrors yolo-n exactly.")])
        with self.assertRaises(exp1.Stop):
            exp1.rule4_links([], candidates, selected, snapshot)
        row = dict(zip(exp1.CANDIDATE_HEADER, candidates[0]), decision_labeller_1="no", decision_labeller_2="no", final_decision="no", resolution="")
        yes = dict(decision_labeller_1="yes", decision_labeller_2="yes", final_decision="yes")
        self.assertEqual(exp1.rule4_links([row], candidates, selected, snapshot), [])
        self.assertEqual(len(exp1.rule4_links([dict(row, **yes)], candidates, selected, snapshot)), 1)
        for bad in ([row, row], [dict(row, decision_labeller_2="")], [dict(row, decision_labeller_1="maybe")],
                    [dict(row, decision_labeller_1="", decision_labeller_2="", final_decision="")],
                    [dict(row, final_decision="")], [dict(row, final_decision="yes")],
                    [dict(row, decision_labeller_2="yes")], [dict(row, decision_labeller_2="yes", resolution=" ")]):
            with self.assertRaises(exp1.Stop):
                exp1.rule4_links(bad, candidates, selected, snapshot)
        settled = dict(row, decision_labeller_2="yes", resolution="Discussed; the card says so")
        self.assertEqual(exp1.rule4_links([settled], candidates, selected, snapshot), [])
        self.assertEqual(
            len(exp1.rule4_links([dict(settled, final_decision="yes")], candidates, selected, snapshot)), 1)
        invented = dict(row, evidence="This is a copy.", **yes)
        with self.assertRaises(exp1.Stop):
            exp1.rule4_links([row, invented], candidates, selected, snapshot)

    def test_fine_tune_links_and_shares_a_fold(self):
        repositories = toy_repositories()
        a, b = "pubC/c2", "pubE/e2"  # each is the only other source of z
        snapshot = {r: record(r) for r in repositories}
        snapshot[b]["base_model"] = a
        snapshot[b]["card_text"] = "Fine-tuned from pubC/c2 on made-up data."
        candidates = exp1.rule4_candidates(U, repositories, snapshot)
        self.assertEqual({c[3] for c in candidates}, {"base_model", "card"})
        yes = dict(decision_labeller_1="yes", decision_labeller_2="yes", final_decision="yes", resolution="")
        no = dict(yes, decision_labeller_1="no", decision_labeller_2="no", final_decision="no")

        def decide(card, base_model):
            answers = {"card": card, "base_model": base_model}
            rows = [dict(zip(exp1.CANDIDATE_HEADER, c), **answers[c[3]]) for c in candidates]
            return exp1.rule4_links(rows, candidates, {U: repositories}, snapshot)

        links = decide(yes, yes)
        groups = exp1.build_groups(repositories, links)
        self.assertEqual(groups[a], groups[b])
        result = exp1.analyse(repositories, groups, links, CORE)
        for fold in result["splits"][exp1.PRIMARY].values():
            self.assertEqual(a in fold["P4"]["scores"], b in fold["P4"]["scores"])
        self.assertEqual(result["groups"], 4)
        with self.assertRaisesRegex(exp1.Stop, "base_model alone"):
            decide(no, yes)
        self.assertEqual(decide(no, no), [])
        with self.assertRaisesRegex(exp1.Stop, "no recorded resolution"):
            decide(dict(yes, decision_labeller_2="no"), no)  # one yes is not agreement

    def test_unresolved_pairs_are_not_linked_but_reported(self):
        repositories = {"a/m": {}, "b/n": {}, "c/o": {}}
        snapshot = {r: record(r) for r in repositories}
        snapshot["a/m"]["card_text"] = "Perhaps fine-tuned from n. Maybe like o."
        signals = exp1.rule4_candidates(U, repositories, snapshot)
        self.assertEqual([c[2] for c in signals], ["b/n", "c/o"])
        split = dict(decision_labeller_1="yes", decision_labeller_2="no", final_decision="unresolved",
                     resolution="Discussed, no agreement")
        rows = [dict(zip(exp1.CANDIDATE_HEADER, c), **split) for c in signals]
        links = exp1.rule4_links(rows, signals, {U: repositories}, snapshot)
        self.assertEqual(links, [])
        groups = {U: exp1.build_groups(repositories, links)}
        self.assertEqual(len(set(groups[U].values())), 3)
        self.assertEqual(exp1.unresolved_pairs(rows, links, groups), [(U, "a/m", "b/n", False), (U, "a/m", "c/o", False)])
        # Linked by another rule: still reported, and marked as sharing a group.
        other = [(U, "a/m", "b/n", "1", "hash")]
        groups = {U: exp1.build_groups(repositories, other)}
        self.assertEqual(exp1.unresolved_pairs(rows, other, groups)[0], (U, "a/m", "b/n", True))
        # Settled as a yes by another statement: no longer unresolved.
        settled = [(U, "a/m", "b/n", "4", "card")]
        self.assertEqual(exp1.unresolved_pairs(rows, settled, groups), [(U, "a/m", "c/o", False)])
        for bad in (dict(rows[0], decision_labeller_2="yes"), dict(rows[0], resolution=""),
                    dict(rows[0], decision_labeller_1="unresolved"), dict(rows[0], final_decision="unresolvd")):
            with self.assertRaises(exp1.Stop):
                exp1.rule4_links([bad, rows[1]], signals, {U: repositories}, snapshot)

    def test_groups_chain(self):
        direct = [(U, "a/1", "b/1", "3", ""), (U, "b/1", "C/1", "2", "")]  # a and C have no direct link
        self.assertEqual(set(exp1.build_groups(["a/1", "b/1", "C/1"], direct).values()), {"a+b+c"})
        links = [(U, "a/1", "b/1", "3", ""), (U, "b/2", "C/1", "2", "")]
        groups = exp1.build_groups(["a/1", "b/1", "b/2", "C/1", "d/1"], links)
        self.assertEqual({groups[r] for r in ("a/1", "b/1", "b/2", "C/1")}, {"a+b+c"})
        self.assertEqual(groups["d/1"], "d")

    def test_missing_publisher_stops(self):
        with self.assertRaises(exp1.Stop):
            exp1.publisher("gpt2")


class Coverage(unittest.TestCase):
    def analyse(self, repositories=None, links=(), **options):
        repositories = repositories or toy_repositories()
        return exp1.analyse(repositories, exp1.build_groups(repositories, links), list(links), CORE, **options)

    def test_hand_worked_answers(self):
        r = self.analyse()
        self.assertEqual(r["metrics"][exp1.PRIMARY, "P1", "covered"], F(1, 10))
        self.assertEqual(r["metrics"][exp1.PRIMARY, "P4", "covered"], F(7, 10))
        self.assertEqual(r["metrics"][exp1.SECONDARY, "P4", "covered"], F(9, 10))
        self.assertEqual((r["gain"], r["headroom"], r["inflation"]), (F(6, 10), F(3, 10), F(2, 10)))
        self.assertEqual((r["newly_covered"], r["newly_covered_groups"]), (6, 4))
        # b2 needs torch.A, x and y: 2 of 3. D has 1 of 2 each. Mean of 1, 5/6, 1, 1/2, 1.
        self.assertEqual(r["metrics"][exp1.PRIMARY, "P4", "recall"], F(13, 15))
        self.assertEqual(r["verdict"], "Supported")

    def test_two_source_check(self):
        training = {
            "p/1": "x", "q/1": "x",  # linked copies: one source
            "p/2": "y", "p/3": "y",  # one publisher, not linked: one source
            "p/4": "z", "q/2": "z",  # not linked, but p and q are joined by p/1 = q/1: one source
            "r/1": "v", "s/1": "v",  # joined only through a held-out repository: one source
            "p/5": "w", "t/1": "w",  # independent: two sources
        }
        training = {name: {"f": {letter}} for name, letter in training.items()}
        links = [(U, "p/1", "q/1", "1", ""), (U, "r/1", "held/out", "1", ""), (U, "held/out", "s/1", "1", "")]
        groups = exp1.build_groups([*training, "held/out"], links)
        self.assertEqual(exp1.learn(CORE, training, 2, groups), CORE | {"w"})
        self.assertEqual(exp1.learn(CORE, training, 1, groups), CORE | set("vwxyz"))

    def test_two_source_check_in_a_full_analysis(self):
        # Links inside one publisher change nothing, because it is one source already.
        links = [(U, "pubA/a1", "pubA/a2", "1", ""), (U, "pubB/b1", "pubB/b2", "1", "")]
        self.assertEqual(self.analyse(minimum=2, links=links)["metrics"][exp1.PRIMARY, "P4", "covered"], F(1, 2))
        # With e1 a copy of a1, B sees only one independent source of x and loses b1.
        r = self.analyse(minimum=2, links=[*links, (U, "pubA/a1", "pubE/e1", "1", "")])
        # A+E: x only from B, so a1, a2, e1 and e2 are all uncovered. B 0, C 1/2, D 0.
        self.assertEqual(r["metrics"][exp1.PRIMARY, "P4", "covered"], F(1, 8))
        main = self.analyse(links=links)["metrics"][exp1.PRIMARY, "P4", "covered"]
        self.assertEqual(main, F(7, 10))  # the main analysis is not affected

    def test_two_source_check_without_links(self):
        # z now needs two independent sources but has one, so C and E drop to 1/2.
        self.assertEqual(self.analyse(minimum=2)["metrics"][exp1.PRIMARY, "P4", "covered"], F(1, 2))

    def test_every_file_must_be_covered(self):
        repositories = toy_repositories()
        repositories["pubA/a1"]["second.pt"] = {"lib.only_here"}
        self.assertEqual(self.analyse(repositories)["metrics"][exp1.PRIMARY, "P4", "covered"], F(6, 10))

    def test_links_move_groups_out_of_training(self):
        r = self.analyse(links=[(U, "pubC/c2", "pubE/e2", "3", "")])
        self.assertEqual(r["groups"], 4)
        # C+E: c1 and e1 covered, both z repositories not: 1/2. Mean of 1, 1/2, 0, 1/2.
        self.assertEqual(r["metrics"][exp1.PRIMARY, "P4", "covered"], F(1, 2))
        self.assertTrue(r["verdict"].startswith("No verdict"))

    def test_leak_check(self):
        repositories = toy_repositories()
        groups = exp1.build_groups(repositories, [])
        links = [(U, "pubC/c2", "pubE/e2", "3", "")]  # a link the group table missed
        with self.assertRaisesRegex(exp1.Stop, "linked copies"):
            exp1.score_split(repositories, groups, links, CORE, exp1.PRIMARY)
        exp1.score_split(repositories, groups, links, CORE, exp1.SECONDARY)
        with self.assertRaisesRegex(exp1.Stop, "publisher"):
            exp1.score_split(repositories, dict(groups, **{"pubA/a1": "z"}), [], CORE, exp1.PRIMARY)
        with self.assertRaisesRegex(exp1.Stop, "repository"):
            exp1.check_no_leak(["a/B"], ["A/b"], [], exp1.SECONDARY)

    def test_one_group_has_no_primary_result(self):
        r = self.analyse({"a/1": {"f.pt": {"q"}}, "a/2": {"f.pt": {"q"}}})
        self.assertFalse(r["splits"][exp1.PRIMARY])
        self.assertEqual(r["metrics"][exp1.SECONDARY, "P4", "covered"], 1)

    def test_h1_limits(self):
        rule = exp1.h1_rule
        self.assertEqual(rule(5, 10, F(10, 100), 2), "Supported")
        self.assertEqual(rule(5, 10, F(999, 10000), 2), "Not supported")
        self.assertEqual(rule(5, 10, F(50, 100), 1), "Not supported")
        self.assertIn("little or no gain", rule(5, 10, F(2, 100), 2))
        self.assertTrue(rule(4, 10, F(1), 4).startswith("No verdict"))
        self.assertTrue(rule(5, 9, F(1), 4).startswith("No verdict"))

    def test_against_brute_force(self):
        """A second, deliberately plain calculation on 200 random data sets."""
        generator = random.Random(2)
        for _ in range(200):
            repositories = {
                f"p{generator.randrange(5)}/r{i}": {
                    f"{f}.pt": set(generator.sample("abcdefgh", generator.randint(1, 3)))
                    for f in range(generator.randint(1, 2))
                }
                for i in range(generator.randint(6, 12))
            }
            groups = {r: r.split("/")[0] for r in repositories}
            if len(set(groups.values())) < 2:
                continue
            core = set(generator.sample("abcdefgh", 2))
            for split, same_fold in (
                (exp1.PRIMARY, lambda a, b: groups[a] == groups[b]), (exp1.SECONDARY, lambda a, b: a == b),
            ):
                total = F(0)
                for group in set(groups.values()):
                    members = [r for r in repositories if groups[r] == group]
                    for r in members:
                        policy = set(core)
                        for other in repositories:
                            if not same_fold(r, other):
                                for wanted in repositories[other].values():
                                    policy |= wanted
                        if all(p in policy for wanted in repositories[r].values() for p in wanted):
                            total += F(1, len(members))
                result = exp1.analyse(repositories, groups, [], core)
                self.assertEqual(result["metrics"][split, "P4", "covered"], total / len(set(groups.values())))

    def test_intervals(self):
        constant = exp1.intervals({"m": {f"g{i}": F(1, 2) for i in range(20)}})
        self.assertEqual(constant["m"], (0.5, 0.5))
        half = {"m": {f"g{i:02}": F(i % 2) for i in range(100)}}
        low, high = exp1.intervals(half)["m"]
        self.assertAlmostEqual(low, 0.40, delta=0.02)  # normal approximation: 0.5 +/- 0.098
        self.assertAlmostEqual(high, 0.60, delta=0.02)
        self.assertEqual(exp1.intervals(half), exp1.intervals(half))
        thirds = {"m": {f"g{i:03}": F(i % 4, 3) for i in range(119)}}
        self.assertEqual(repr(exp1.intervals(thirds)["m"]), "(0.42857142857142855, 0.5630252100840336)")  # same on every Python version


class Causes(unittest.TestCase):
    def test_agreement(self):
        a, b = exp1.CAUSES[:2]
        # Agreement 70/100. Chance 0.5 x 0.6 + 0.5 x 0.4 = 0.5. Kappa (0.7 - 0.5) / 0.5.
        pairs = [(a, a)] * 40 + [(a, b)] * 10 + [(b, a)] * 20 + [(b, b)] * 30
        self.assertEqual(exp1.agreement(pairs), (F(7, 10), F(2, 5)))
        self.assertEqual(exp1.agreement([(a, a)] * 3), (1, None))

    def test_labels_must_match_the_misses(self):
        key = (U, "a/b", "lib.x")
        good = dict(zip(exp1.LABEL_KEY + exp1.LABELS, key + ("library class",) * 3))
        self.assertEqual(exp1.match_labels([good], [key]), {key: ("library class",) * 3})
        for rows in ([], [good, good], [dict(good, agreed_cause="")], [good, dict(good, permission="lib.y")]):
            with self.assertRaises(exp1.Stop):
                exp1.match_labels(rows, [key])


class SensitivityToUnresolvedPairs(unittest.TestCase):
    """The secondary analysis links every unresolved pair and never replaces the main one."""

    def results(self, permissions, pair):
        """One repository per publisher; pair is unresolved, or None."""
        repositories = {f"p{i:02}/r{i:02}": {"best.pt": {p}} for i, p in enumerate(permissions)}
        decisions = []
        if pair:
            a, b = (f"p{i:02}/r{i:02}" for i in pair)
            decisions = [dict(zip(exp1.DECISION_HEADER, (U, a, b, "card", "x", "yes", "no", "unresolved", "no agreement")))]
        data = {
            "rows": [], "selected": {c: repositories if c == U else {} for c in exp1.CASES}, "links": [],
            "groups": {c: exp1.build_groups(repositories, []) if c == U else {} for c in exp1.CASES},
            "decisions": decisions,
        }
        files = exp1.result_files(data, CORE, CORE, {}, True)
        folds = list(csv.DictReader(io.StringIO(files["results/exp1/coverage_by_fold.csv"].decode())))
        return files["results/exp1/summary.md"].decode(), folds

    def main_rows(self, folds):
        return [row for row in folds if row["analysis"] == exp1.MAIN]

    def test_outcome_changes(self):
        # Only repositories 0 and 1 share a permission. Unlinked, each covers the other:
        # gain 2/12, 2 groups. Linked, neither is covered: gain 0 in 11 groups.
        wanted = ["z", "z", *(f"only{i}" for i in range(10))]
        text, folds = self.results(wanted, (0, 1))
        self.assertIn("| ultralytics | 12 | 12 | 0.0% (0 of 12) | 16.7% (2 of 12) | 83.3% (10 of 12) | +16.7 points"
                      " | 2 in 2 groups | Supported; differs under: 2 independent sources, unresolved pairs linked |", text)
        self.assertIn("| ultralytics | unresolved pairs linked | 11 | 0.0% (0 of 12) | 0.0% (0 of 12) | +0.0 points"
                      " | Not supported (little or no gain) | **YES** |", text)
        # The main result is exactly what it is without any unresolved pair.
        self.assertEqual(self.main_rows(folds), self.main_rows(self.results(wanted, None)[1]))

    def test_outcome_does_not_change(self):
        # Repository 2 also has z, so linking 0 and 1 still leaves an independent source.
        wanted = ["z", "z", "z", *(f"only{i}" for i in range(9))]
        text, folds = self.results(wanted, (0, 1))
        self.assertIn("| 3 in 3 groups | Supported |", text)
        self.assertIn("| ultralytics | unresolved pairs linked | 11 | 0.0% (0 of 12) | 18.2% (3 of 12) | +18.2 points"
                      " | Supported | no |", text)
        self.assertEqual(self.main_rows(folds), self.main_rows(self.results(wanted, None)[1]))

    def test_no_unresolved_pairs(self):
        text, folds = self.results(["z"] * 12, None)
        self.assertNotIn(exp1.PAIRS_LINKED, {row["analysis"] for row in folds})
        self.assertIn("There are no unresolved pairs", text)

    def test_only_one_group_left(self):
        text, _ = self.results(["z", "z"], (0, 1))
        self.assertIn("| ultralytics | unresolved pairs linked | 1 | n/a | n/a | n/a"
                      " | No verdict (no primary split) | no |", text)


# The 10 Ultralytics repositories by publisher, as listed in the preregistration. All
# permissions given to them in these tests are made up.
ULTRALYTICS = {
    "anzhc": ["Anzhc/a"], "bingsu": ["Bingsu/b1", "Bingsu/b2"], "foduucom": ["foduucom/f1", "foduucom/f2"],
    "jameslahm": ["jameslahm/j"], "keremberke": ["keremberke/k"], "lewiswatson": ["lewiswatson/l"],
    "ultralytics": ["Ultralytics/YOLOv8"], "ultralyticsplus": ["ultralyticsplus/yolov8s"],
}
OFFICIAL_LINK = (U, "Ultralytics/YOLOv8", "ultralyticsplus/yolov8s", "2", "yolov8s.pt")
B, L, K, D = "bingsu", "lewiswatson", "keremberke", "foduucom"
SCENARIOS = [  # written out by hand: name, publishers, publisher groups
    ("S0", (), 7), ("S1", (B,), 6), ("S2", (L,), 6), ("S3", (K,), 6), ("S4", (D,), 6),
    ("S5", (B, L), 5), ("S6", (B, K), 5), ("S7", (B, D), 5), ("S8", (L, K), 5), ("S9", (L, D), 5), ("S10", (K, D), 5),
    ("S11", (B, L, K), 4), ("S12", (B, L, D), 4), ("S13", (B, K, D), 4), ("S14", (L, K, D), 4), ("S15", (B, L, K, D), 3),
]


def ultralytics_case(**permissions):
    """One file per repository. Unnamed repositories want something nobody else has."""
    names = [r for own in ULTRALYTICS.values() for r in own]
    wanted = {r: permissions.get(r.split("/")[1], f"only-{r}") for r in names}
    return {r: {"m.pt": {wanted[r]} if isinstance(wanted[r], str) else set(wanted[r])} for r in names}


def group_sizes(total, largest):
    """Every way to split `total` repositories into groups."""
    if total == 0:
        yield ()
    for first in range(min(total, largest), 0, -1):
        for rest in group_sizes(total - first, first):
            yield (first, *rest)


class HypotheticalLinks(unittest.TestCase):
    """Section 5: 15 scenarios, always all of them, never mixed with the primary result."""

    def rows(self, repositories, links=(OFFICIAL_LINK,)):
        return exp1.link_scenarios(repositories, list(links), CORE)

    def output(self, repositories, links=(OFFICIAL_LINK,)):
        data = {
            "rows": [], "selected": {c: repositories if c == U else {} for c in exp1.CASES}, "links": list(links),
            "groups": {c: exp1.build_groups(repositories, links) if c == U else {} for c in exp1.CASES},
            "decisions": [],
        }
        before = repr(data)
        results = exp1.result_files(data, CORE, {"only-Anzhc/a"}, {}, True)  # a different 59-entry core
        files = {n.split("/")[-1]: t.decode() for n, t in results.items()}
        self.assertEqual(repr(data), before)  # the real links and groups were not touched
        return files

    def plain(self, repositories, publishers):
        """The whole scenario again, written plainly and without exp1's functions."""
        together = {"ultralytics", "ultralyticsplus", *publishers}
        group = {r: "official" if r.split("/")[0].lower() in together else r.split("/")[0].lower() for r in repositories}
        total_p1, total_p4, newly = F(0), F(0), set()
        for name in set(group.values()):
            own = [r for r in repositories if group[r] == name]
            policy = set(CORE)
            for other in repositories:
                if group[other] != name:
                    policy |= repositories[other]["m.pt"]
            for r in own:
                p1, p4 = repositories[r]["m.pt"] <= CORE, repositories[r]["m.pt"] <= policy
                total_p1 += F(p1, len(own))
                total_p4 += F(p4, len(own))
                if p4 and not p1:
                    newly.add(name)
        n = len(set(group.values()))
        gain = (total_p4 - total_p1) / n
        if n < 5:
            verdict = "Not assessable"
        elif gain >= F(1, 10) and len(newly) >= 2:
            verdict = "Supported"
        else:
            verdict = "Not supported" + (" (little or no gain)" if gain <= F(1, 50) else "")
        return n, total_p1 / n, total_p4 / n, gain, len(newly), verdict

    def random_case(self, generator):
        letters = "abcdefghijklmnop"[:generator.randint(4, 16)]
        return {
            r: {"m.pt": set(generator.sample(letters, generator.randint(1, 3))) | set(CORE)}
            if generator.random() > 0.1 else {"m.pt": set(CORE)}
            for own in ULTRALYTICS.values() for r in own
        }

    def test_all_15_in_the_documented_order(self):
        rows = self.rows(ultralytics_case())
        self.assertEqual([(r["scenario"], r["publishers"], r["groups"]) for r in rows], SCENARIOS)
        self.assertEqual([r["same_as"] for r in rows], [name for name, _, _ in SCENARIOS])
        for name, _, groups in SCENARIOS:
            verdict = next(r["verdict"] for r in rows if r["scenario"] == name)
            self.assertEqual(verdict == "Not assessable", groups < 5, name)

    def test_order_and_number_never_depend_on_results(self):
        generator, seen = random.Random(3), set()
        for _ in range(60):
            repositories = self.random_case(generator)
            rows = self.rows(repositories)
            self.assertEqual([(r["scenario"], r["publishers"], r["groups"]) for r in rows], SCENARIOS)
            seen |= {(r["scenario"], r["verdict"].split(" (")[0]) for r in rows}
            shuffled = generator.sample(sorted(repositories), len(repositories))
            self.assertEqual(self.rows({r: repositories[r] for r in shuffled}), rows)
        # Every scenario that can have a verdict was seen with both verdicts.
        self.assertEqual(seen, {(n, v) for n, _, g in SCENARIOS
                                for v in (("Supported", "Not supported") if g >= 5 else ("Not assessable",))})

    def test_every_scenario_against_a_plain_calculation(self):
        generator = random.Random(4)
        for _ in range(150):
            repositories = self.random_case(generator)
            for r in self.rows(repositories):
                self.assertEqual(
                    (r["groups"], r["p1"], r["p4"], r["gain"], r["newly_covered_groups"], r["verdict"]),
                    self.plain(repositories, r["publishers"]), r["scenario"])

    def test_hand_worked_change_of_verdict(self):
        # b1, YOLOv8 and nobody else want z. Unlinked, each covers the other: b1 is half of
        # Bingsu and YOLOv8 half of the official group. Gain (1/2 + 1/2) / 7 in 2 groups.
        repositories = ultralytics_case(b1="z", YOLOv8="z")
        files = self.output(repositories)
        rows = list(csv.DictReader(io.StringIO(files["link_scenarios.csv"])))
        self.assertEqual(len(rows), 16)
        # The primary verdict stays Supported although S1, S5, S6 and S7 say otherwise.
        self.assertIn("| ultralytics | 10 | 7 | 0.0% (0 of 10) | 14.3% (2 of 10) | 85.7% (8 of 10) | +14.3 points"
                      " | 2 in 2 groups | Supported", files["summary.md"])
        self.assertEqual([rows[0][c] for c in ("status", "coverage_difference", "newly_covered_groups", "h1_verdict")],
                         ["primary, for reference", "0.142857", "2", "Supported"])
        # Every scenario with Bingsu loses both. The others keep both: b1 1/2 and YOLOv8 1/so.
        for row, (name, publishers, groups) in zip(rows[1:], SCENARIOS[1:]):
            size = 2 + sum(len(ULTRALYTICS[p]) for p in publishers)
            gain = F(0) if B in publishers else (F(1, 2) + F(1, size)) / groups
            verdict = "Not assessable" if groups < 5 else "Supported" if gain else "Not supported (little or no gain)"
            self.assertEqual(
                [row[c] for c in ("scenario", "status", "linked_publishers", "groups", "coverage_difference",
                                  "change_from_primary", "newly_covered_groups", "h1_verdict", "same_groups_as")],
                [name, "hypothetical", "; ".join(publishers), str(groups), f"{float(gain):.6f}",
                 f"{float(gain - F(1, 7)):.6f}", "0" if B in publishers else "2", verdict, ""])
        self.assertIn("Of 10 different assessable scenarios, 6 give the primary verdict. Scenarios with another"
                      " verdict: S1, S5, S6, S7. Not assessable: 5.", files["summary.md"])
        self.assertIn("**Hypothetical. These scenarios are not the H1 result and do not show that any link exists.**",
                      files["summary.md"])

    def test_primary_result_is_the_same_with_and_without_scenarios(self):
        generator = random.Random(6)
        for _ in range(20):
            repositories = self.random_case(generator)
            files = self.output(repositories)
            with mock.patch.object(exp1, "link_scenarios", lambda *_: []):
                without = self.output(repositories)
            for name in ("coverage_by_fold.csv", "missing_permissions.csv", "possible_missing_traces.csv"):
                self.assertEqual(files[name], without[name])
                self.assertNotIn("hypothetical", files[name].lower())
            table = [text.split("## Main results")[1].split("\n\n")[1] for text in (files["summary.md"], without["summary.md"])]
            self.assertEqual(table[0], table[1])
            self.assertIn("| ultralytics | 10 | 7 |", table[0])
            primary = next(csv.DictReader(io.StringIO(files["link_scenarios.csv"])))
            self.assertIn(f"| {primary['h1_verdict']}", table[0])  # S0 repeats the primary result
            self.assertIn(f"{float(primary['coverage_difference']) * 100:+.1f} points", table[0])

    def test_an_established_link_belongs_to_the_primary_groups(self):
        real = (U, "Bingsu/b1", "Ultralytics/YOLOv8", "1", "same hash")
        rows = self.rows(ultralytics_case(), [OFFICIAL_LINK, real])
        self.assertEqual([r["groups"] for r in rows], [6, 6, 5, 5, 5, 5, 5, 5, 4, 4, 4, 4, 4, 4, 3, 3])
        self.assertEqual([r["same_as"] for r in rows], ["S0", "S0", "S2", "S3", "S4", "S2", "S3", "S4", "S8", "S9",
                                                        "S10", "S8", "S9", "S10", "S14", "S14"])
        # S2, S3, S4 are assessable; S8, S9, S10, S14 are not. Repeats are not counted.
        text = exp1.scenario_conclusion(rows)
        self.assertIn("Of 3 different assessable scenarios, 3 give the primary verdict.", text)
        self.assertIn("Not assessable: 4.", text)

    def test_primary_without_a_verdict(self):
        nine = ultralytics_case()
        del nine["jameslahm/j"]
        rows = self.rows(nine)
        self.assertEqual({r["verdict"] for r in rows}, {"Not assessable"})
        self.assertIn("no scenario supplies one", exp1.scenario_conclusion(rows))
        one_group = [(U, "Ultralytics/YOLOv8", own[0], "1", "h") for p, own in ULTRALYTICS.items() if p != "ultralytics"]
        self.assertIn("| S15 | bingsu, lewiswatson, keremberke, foduucom | 1 | n/a | n/a | n/a | Not assessable | S0 |",
                      self.output(ultralytics_case(), one_group)["summary.md"])

    def test_official_repository_missing(self):
        files = self.output(toy_repositories(), [])
        self.assertIn("Not possible: `Ultralytics/YOLOv8` is not in the sample.", files["summary.md"])

    def test_same_table_in_the_preregistration(self):
        text = next(p for p in DRAFTS if p.exists()).read_text(encoding="utf-8")
        listed = [line.split(" | ")[:3] for line in text.splitlines() if line.startswith("| S") and line[3].isdigit()]
        expected = [["| " + n, ", ".join("Bingsu" if p == B else p for p in names), str(g)] for n, names, g in SCENARIOS]
        expected[0][1] = "None: the primary analysis"
        self.assertEqual(listed, expected)

    # ---- The claim that a scenario can only weaken the H1 verdict ----

    def flips(self, total):
        """Merge groups in every structure of `total` repositories, in the way most
        favourable to H1 (nothing is lost). Returns cases that become Supported, and
        cases with 2 newly covered groups that still miss 10 points."""
        verdicts, flips, short, checked = {}, 0, 0, 0

        def verdict(sizes, covered):
            gain = sum((F(c, s) for c, s in zip(covered, sizes)), F(0)) / len(sizes)
            key = (len(sizes), gain, sum(c > 0 for c in covered))
            if key not in verdicts:
                verdicts[key] = exp1.h1_rule(key[0], total, gain, key[2]).split(" (")[0]
            return verdicts[key]

        for sizes in group_sizes(total, total):
            if len(sizes) < 5:
                continue
            for covered in itertools.product(*(range(s + 1) for s in sizes)):
                if verdict(sizes, covered) != "Not supported":
                    continue
                short += sum(c > 0 for c in covered) >= 2
                for count in range(2, len(sizes) - 3):  # at least 5 groups must remain
                    for merged in itertools.combinations(range(len(sizes)), count):
                        rest = [i for i in range(len(sizes)) if i not in merged]
                        checked += 1
                        flips += verdict(
                            [sizes[i] for i in rest] + [sum(sizes[i] for i in merged)],
                            [covered[i] for i in rest] + [sum(covered[i] for i in merged)]) == "Supported"
        self.assertGreater(checked, 10_000)
        return flips, short

    def test_claim_holds_for_every_grouping_of_10_repositories(self):
        self.assertEqual(self.flips(10), (0, 0))

    def test_claim_fails_for_11_repositories(self):
        flips, short = self.flips(11)
        self.assertGreater(flips, 0)
        self.assertGreater(short, 0)

    def test_counterexample_through_the_whole_calculation(self):
        # 11 repositories in 7 groups. a1 and j1 share z, so 1 of 3 is newly covered in two
        # groups: (1/3 + 1/3) / 7 = 9.5 points. Linking Bingsu, which gains nothing: / 6 = 11.1.
        names = ["Anzhc/a1", "Anzhc/a2", "Anzhc/a3", "jameslahm/j1", "jameslahm/j2", "jameslahm/j3",
                 "Bingsu/b", "foduucom/f", "keremberke/k", "lewiswatson/l", "Ultralytics/YOLOv8"]
        repositories = {r: {"m.pt": {"z" if r[-2:] in ("a1", "j1") else f"only-{r}"}} for r in names}
        rows = self.rows(repositories, [])
        self.assertEqual((rows[0]["gain"], rows[0]["verdict"]), (F(2, 21), "Not supported"))
        self.assertEqual((rows[1]["gain"], rows[1]["verdict"]), (F(1, 9), "Supported"))

    def test_claim_in_random_full_calculations(self):
        """10 repositories, also with random extra real links. Checks the two steps of the
        reasoning as well: nothing becomes newly covered, and the verdict never improves."""
        generator, weakened, gain_rose = random.Random(7), 0, 0
        for _ in range(400):
            repositories = self.random_case(generator)
            links = [OFFICIAL_LINK]
            if generator.random() < 0.5:
                a, b = generator.sample(sorted(repositories), 2)
                links.append((U, a, b, "1", "h"))
            rows = self.rows(repositories, links)
            for r in rows[1:]:
                self.assertLessEqual(r["newly_covered_groups"], rows[0]["newly_covered_groups"])
                if rows[0]["verdict"].startswith("Not supported"):
                    self.assertNotEqual(r["verdict"], "Supported")
                weakened += rows[0]["verdict"] == "Supported" and r["verdict"].startswith("Not supported")
                gain_rose += r["gain"] > rows[0]["gain"]
        self.assertGreater(weakened, 0)
        self.assertGreater(gain_rose, 0)  # the coverage difference itself can rise

    def test_claim_needs_one_supporting_repository(self):
        """What a link removes: with one source enough, other groups keep their policy."""
        repositories = ultralytics_case(b1="z", YOLOv8="z", a="z")
        both = [exp1.analyse(repositories, exp1.build_groups(repositories, links), links, CORE, minimum)
                for minimum in (1, 2)
                for links in ([OFFICIAL_LINK], [OFFICIAL_LINK, (U, "Bingsu/b1", "Ultralytics/YOLOv8", "h", "")])]
        covered = [r["splits"][exp1.PRIMARY]["anzhc"]["P4"]["scores"]["Anzhc/a"]["covered"] for r in both]
        self.assertEqual(covered, [True, True, True, False])


class ZeroWidthIntervals(unittest.TestCase):
    """Section 7: identical groups give an interval of zero width, which must not look like certainty."""

    NOTE = "; zero width, which is not evidence of certainty"

    def summary(self, groups, learnable):
        """One settings file per publisher. The first `learnable` share a permission, the rest need a unique one."""
        case = exp1.SETTINGS_CASE
        repositories = {
            f"p{i:02}/r": {"training_args.bin": {"lib.shared" if i < learnable else f"lib.only{i}"}} for i in range(groups)}
        data = {
            "rows": [], "selected": {c: repositories if c == case else {} for c in exp1.CASES}, "links": [],
            "groups": {c: exp1.build_groups(repositories, []) if c == case else {} for c in exp1.CASES},
            "decisions": [],
        }
        return exp1.result_files(data, set(), CORE, {}, True)["results/exp1/summary.md"].decode()

    def lines(self, text):
        """The main result line, and the interval table by quantity."""
        case = exp1.SETTINGS_CASE
        table = text.split("## 95% intervals")[1].split("\n## ")[0]
        rows = [line.strip("| ").split(" | ") for line in table.splitlines() if line.startswith(f"| {case} |")]
        return next(x for x in text.splitlines() if x.startswith(f"| {case} |")), {r[1]: r[2] for r in rows}

    def test_note_beside_every_zero_width_interval(self):
        main, table = self.lines(self.summary(20, 20))
        self.assertIn(f"(95% interval +100.0 points to +100.0 points{self.NOTE})", main)
        self.assertEqual(table, {
            "P1": f"0.0% to 0.0%{self.NOTE}", "P4": f"100.0% to 100.0%{self.NOTE}",
            "gain": f"100.0% to 100.0%{self.NOTE}", "inflation": f"0.0% to 0.0%{self.NOTE}"})

    def test_no_note_beside_other_intervals(self):
        main, table = self.lines(self.summary(20, 10))
        self.assertIn("(95% interval", main)
        self.assertNotIn("zero width", main)
        self.assertEqual({q for q, text in table.items() if self.NOTE in text}, {"P1", "inflation"})

    def test_no_interval_and_no_note_below_20_groups(self):
        text = self.summary(19, 19)
        self.assertNotIn("(95% interval", text)
        self.assertNotIn("zero width", text)


class SameResultsOnEveryPython(unittest.TestCase):
    """Fixed expected values, so each Python version must reproduce them exactly."""

    def test_interval_limits_to_the_last_digit(self):
        expected = {(119, 3): "(0.42857142857142855, 0.5630252100840336)", (119, 10): "(0.4369747899159664, 0.5478991596638656)", (41, 10): "(0.3780487804878049, 0.5682926829268293)", (23, 10): "(0.34782608695652173, 0.6086956521739131)"}
        for (groups, steps), limits in expected.items():
            values = {f"g{i:03}": F(i % (steps + 1), steps) for i in range(groups)}
            self.assertEqual(repr(exp1.intervals({"m": values})["m"]), limits)

    def test_all_output_files(self):
        generator = random.Random(5)
        repositories = {
            f"p{i if i < 40 else i % 9:02}/r{i:02}": {
                "training_args.bin": {f"lib.C{int(generator.random() ** 3 * 60)}" for _ in range(4)}}
            for i in range(60)
        }
        case = exp1.SETTINGS_CASE
        data = {
            "rows": [], "selected": {c: repositories if c == case else {} for c in exp1.CASES}, "links": [],
            "groups": {c: exp1.build_groups(repositories, []) if c == case else {} for c in exp1.CASES},
            "decisions": [],
        }
        files = exp1.result_files(data, {f"lib.C{i}" for i in range(12)}, CORE, {}, True)
        self.assertIn("(95% interval", files["results/exp1/summary.md"].decode())
        scenarios = files.pop("results/exp1/link_scenarios.csv")  # only for Ultralytics, tested below
        self.assertEqual(len(scenarios.decode().splitlines()), 1)
        digest = hashlib.sha256(b"".join(files[name] for name in sorted(files))).hexdigest()
        self.assertEqual(digest, "160fbb3436f4e2aa2cf7bedb4361ad2a3ffa90eae45fdabf6109f1d87c53f3ff")


class MissingTraces(unittest.TestCase):
    def test_counts(self):
        rows = [
            (1, "a/1", {U}, {"best.pt": {"i"}}), (2, "a/2", {U}, {"best.pt": {"i"}}),
            (3, "a/3", {U}, {}), (4, "a/4", {U}, {"best.pt": {"i"}}),
        ]
        selected = {case: {} for case in exp1.CASES}
        selected[U] = {"a/1": {}, "a/2": {}, "a/4": {}}
        snapshot = {
            "a/1": record("a/1", [("best.pt", "h"), ("last.pt", "h"), ("optimizer.pt", "h")]),
            "a/2": record("a/2", [("best.pt", "h"), ("sub/best.pt", "h"), ("optimizer.pt", "h")]),
            "a/4": record("a/4", status="unavailable: HTTP 404"),
        }
        table = {row[0]: row[1:] for row in exp1.possible_missing_traces(rows, selected, snapshot)}
        self.assertEqual(table[U], (1, 1, 1, 1, 1))


HERE = Path(__file__).resolve().parent
DRAFTS = [HERE / "preregistration.md",
          HERE / "proposals" / "Final preregistration approval candidate - round 8.md",
          HERE.parent / "Preregistration value of static analysis for pickle loading policies.md"]


class SameRulesAsPreregistration(unittest.TestCase):
    """Fixed values and file layouts must appear in the preregistration text."""

    @classmethod
    def setUpClass(cls):
        found = [p for p in DRAFTS if p.exists()]
        if not found:
            raise unittest.SkipTest("the preregistration is not beside the scripts")
        cls.text = found[0].read_text(encoding="utf-8").replace("\u2019", "'")

    def has(self, *phrases):
        for phrase in phrases:
            self.assertIn(phrase, self.text)

    def test_dataset_rules(self):
        self.has(exp1.TRACE_SHA256, f"{exp1.TRACE_ROWS:,} rows", f"In {exp1.IDENTICAL_REPEATS} cases",
                 f"In {len(exp1.CONFLICTING_REPEATS)} cases",
                 "exact name is `optimizer` or `scheduler`, or starts with `rng_state` or `random_states`, "
                 "followed by the extension `.pt`, `.pth`, `.bin` or `.pkl`")
        for name in exp1.CONFLICTING_REPEATS:
            self.assertIn(f"`{name}`", self.text.lower())
        generic = self.text.split("Generic names do not count: ")[1].split(".\n")[0]
        self.assertEqual(set(generic.replace("`", "").split(", ")), exp1.GENERIC_FILE_NAMES)
        for name, excluded in {"optimizer.pt": 1, "scheduler.bin": 1, "rng_state_0.pth": 1, "random_states_1.pkl": 1,
                               "my_optimizer.pt": 0, "optimizer2.pt": 0, "Optimizer.pt": 0, "optimizer.txt": 0}.items():
            self.assertEqual(bool(exp1.TRAINING_STATE_FILE.fullmatch(name)), bool(excluded), name)

    def test_thresholds(self):
        self.has(f"at least {exp1.MIN_GROUPS} publisher groups and {exp1.MIN_REPOSITORIES} repositories",
                 f"Learned gain of at least {exp1.H1_MIN_GAIN * 100} points, and newly covered repositories "
                 f"in at least {exp1.H1_MIN_GROUPS} publisher groups",
                 f"A learned gain of {exp1.LITTLE_OR_NO_GAIN * 100} points or less",
                 f"at least {exp1.INTERVAL_MIN_GROUPS} publisher groups, add a 95% interval",
                 f"{exp1.RESAMPLES:,} resamples of publisher groups, seed {exp1.SEED}",
                 "the interval has zero width. This is not evidence of certainty, and the results state this beside the interval",
                 "the {}th and {:,}th of the 10,000 sorted values".format(*exp1.INTERVAL_RANKS),
                 f"expected to have {export_p1.EXPECTED_ENTRIES} entries", f"PyTorch {export_p1.TORCH_VERSION}")

    def test_expected_sample_and_p1(self):
        names = {"Flair": "flair", "PyAnnote": "pyannote", "YOLOv5": "yolov5", "Ultralytics": U,
                 "Transformers settings": exp1.SETTINGS_CASE}
        table = self.text.split("**Expected sample from metadata alone**")[1].split("The group counts")[0]
        found = {}
        for row in table.splitlines():
            cells = row.strip("| ").split(" | ")
            if cells[0] in names:
                found[names[cells[0]]] = tuple(int("".join(c for c in x.split(",")[0] if c.isdigit())) for x in cells[1:3])
        self.assertEqual(found, exp1.EXPECTED_SAMPLE)
        self.assertEqual((exp1.P1_TORCH, exp1.P1_ENTRIES), (export_p1.TORCH_VERSION, export_p1.EXPECTED_ENTRIES))
        self.has(f"has {exp1.CORE59_ENTRIES} entries, while PyTorch 2.6.0 allows {exp1.P1_ENTRIES}",
                 "The 10-point condition is then met automatically, so it never decides the verdict",
                 "It must not be presented as passing two separate hurdles", "always give a gain of at least 11.1 points")

    def test_causes_and_counting_unit(self):
        listed = self.text.split("Assign one: ")[1].split(".")[0].replace(" or ", " ")
        self.assertEqual(tuple(c.strip() for c in listed.split(",")), exp1.CAUSES)
        self.has("The counting unit is one repository\u2013permission pair within a test case")

    def test_reviewed_rules(self):
        self.has("Matching repository with no eligible file", "logged in `pilot/data/unreadable_rows.csv` and processing stops",
                 "at least two independent sources", "record it as `unresolved`",
                 "repeated with every unresolved pair treated as linked",
                 "This secondary analysis never replaces the primary result", "never links two repositories by itself",
                 "says that it mirrors, converts or fine-tunes the other", "A link needs the agreement of both",
                 "Windows (CRLF) or Unix (LF)")

    def test_optimistic_split_and_narrow_rule(self):
        self.has("Leave-one-model-out may keep linked copies in training and is labelled as deliberately optimistic",
                 "counted as unique repository\u2013permission pairs, not file occurrences")

    def test_record_files(self):
        for name, header in (("data/rule4_decisions.csv", exp1.DECISION_HEADER),
                             ("data/cause_labels.csv", exp1.LABEL_KEY + exp1.LABELS)):
            row = next(x for x in self.text.splitlines() if x.startswith(f"| `pilot/{name}`"))
            self.assertIn("Columns: " + ", ".join(f"`{c}`" for c in header), row)

    def test_every_output_is_listed(self):
        for name in ("exp1.py", "test_exp1.py", "export_p1.py", "data/traces.jsonl", "data/exclusions.csv", "data/unreadable_rows.csv",
                     "data/rule4_candidates.csv", "data/links.csv", "data/groups.csv", "policies/p1_core.json",
                     "policies/p1_core.provenance.json", "results/exp1/coverage_by_fold.csv",
                     "results/exp1/missing_permissions.csv", "results/exp1/possible_missing_traces.csv",
                     "results/exp1/link_scenarios.csv", "results/exp1/summary.md", "manifest.json"):
            self.has(f"| `pilot/{name}` |")


class MetadataReplies(unittest.TestCase):
    """The online part of the metadata script, with made-up replies instead of the network."""

    REVISION = "a" * 40

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "snapshot"
        self.trace = Path(folder.name) / "trace.csv"
        self.trace.write_bytes("".join(
            line(f"pub/{name}", ["flair"], {"pytorch_model.bin": ["from a import b"]}) + "\n" for name in "abc"
        ).encode())
        self.requests, self.waits, self.card_replies = [], [], {}
        for patch in (
            mock.patch.object(collect.OPENER, "open", self.open),
            mock.patch.object(collect.time, "sleep", self.waits.append),
            mock.patch.object(collect, "TRACE_SHA256", hashlib.sha256(self.trace.read_bytes()).hexdigest()),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def open(self, request, timeout):
        """Give the next reply listed for this address. The last one is repeated."""
        self.requests.append(request)
        listed = self.replies[request.full_url]
        reply = listed.pop(0) if len(listed) > 1 else listed[0]
        if isinstance(reply, urllib.error.URLError):  # HTTPError too: raised before any body is read
            raise reply
        response = mock.MagicMock()
        response.__enter__.return_value.read.side_effect = [reply]  # an exception here is raised by read()
        return response

    @staticmethod
    def api(name):
        return f"https://huggingface.co/api/models/pub/{name}?blobs=true"

    def card(self, name):
        return f"https://huggingface.co/pub/{name}/raw/{self.REVISION}/README.md"

    def model(self, name, files=("pytorch_model.bin",), **extra):
        siblings = [{"rfilename": f, "size": 7, "lfs": {"sha256": "0" * 64}} for f in files]
        return json.dumps({"id": f"pub/{name}", "sha": self.REVISION, "siblings": siblings, **extra}).encode()

    def http_error(self, code):
        error = urllib.error.HTTPError("https://huggingface.co", code, "made up", {}, io.BytesIO())
        self.addCleanup(error.close)
        return error

    def collect(self, **changed):
        """Run the whole script. Repositories a, b and c give good replies unless changed."""
        self.replies = {self.api(n): [self.model(n)] for n in "abc"}
        self.replies.update({self.api(n): replies for n, replies in changed.items()})
        self.replies.update(self.card_replies)
        with mock.patch("sys.argv", ["collect", str(self.trace), "--collect", "--out", str(self.out)]), \
                contextlib.redirect_stdout(io.StringIO()) as printed:
            collect.main()
        self.printed = printed.getvalue()
        records = json.loads((self.out / "hf_metadata.json").read_text(encoding="utf-8"))["repositories"]
        self.assertEqual([r["repository"] for r in records], ["pub/a", "pub/b", "pub/c"])
        return {r["repository"][-1]: r for r in records}

    def test_successful_reply_keeps_the_registered_fields(self):
        body = self.model("a", ("pytorch_model.bin", "README.md"), lastModified="2026-01-01",
                          cardData={"base_model": "x/y"}, unused="not kept")
        self.replies = {self.api("a"): [body], self.card("a"): [b"A card."]}
        self.out.mkdir()
        record = collect.collect_one("pub/a", {"flair": ["pytorch_model.bin"]}, self.out)
        self.assertTrue(record.pop("retrieved_at"))
        self.assertEqual(record, {
            "repository": "pub/a", "traced_eligible_files": {"flair": ["pytorch_model.bin"]}, "status": "ok",
            "current_name": "pub/a", "revision": self.REVISION, "last_modified": "2026-01-01", "base_model": "x/y",
            "files": [{"path": n, "size": 7, "sha256": "0" * 64} for n in ("README.md", "pytorch_model.bin")],
            "card": {"file": "pub__a.md", "sha256": hashlib.sha256(b"A card.").hexdigest()}, "card_status": "ok",
        })
        self.assertEqual((self.out / "pub__a.md").read_bytes(), b"A card.")
        self.assertEqual([r.header_items() for r in self.requests], [[("User-agent", collect.USER_AGENT)]] * 2)

    def test_interrupted_reply_is_retried(self):
        for cut in (http.client.IncompleteRead(b"{"), http.client.RemoteDisconnected("cut"), TimeoutError("slow")):
            with self.subTest(type(cut).__name__):
                self.waits.clear()
                self.replies = {self.api("a"): [cut, b"good"]}
                self.assertEqual(collect.fetch(self.api("a")), (b"good", None))
                self.assertEqual(self.waits, [10])

    def test_retries_end_with_a_reason(self):
        for failure, reason in (
            (http.client.IncompleteRead(b"{"), "network error: IncompleteRead"),
            (urllib.error.URLError("no route"), "network error: "),
            (self.http_error(429), "HTTP 429"), (self.http_error(503), "HTTP 503"),
        ):
            with self.subTest(reason):
                self.requests.clear()
                self.waits.clear()
                self.replies = {self.api("a"): [failure]}
                body, problem = collect.fetch(self.api("a"))
                self.assertIsNone(body)
                self.assertTrue(problem.startswith(reason), problem)
                self.assertEqual((len(self.requests), self.waits), (collect.ATTEMPTS, [10, 20, 40]))

    def test_refusals_are_not_retried(self):
        for code in (401, 403, 404):
            self.requests.clear()
            self.replies = {self.api("a"): [self.http_error(code)]}
            self.assertEqual(collect.fetch(self.api("a")), (None, f"HTTP {code}"))
            self.assertEqual(len(self.requests), 1)

    def test_only_permitted_addresses(self):
        for url in ("http://huggingface.co/api/models/a/b", "https://example.org/api/models/a/b",
                    "https://huggingface.co/a/b/resolve/main/pytorch_model.bin"):
            with self.assertRaises(collect.NotAllowed):
                collect.fetch(url)
            with self.assertRaises(collect.NotAllowed):
                collect.CheckedRedirects().redirect_request(None, None, 307, "", {}, url)
        self.assertEqual(self.requests, [])

    def test_one_bad_repository_does_not_end_the_collection(self):
        for replies, status in (
            ([http.client.IncompleteRead(b"{")], "unavailable: network error: IncompleteRead"),
            ([b"<html>busy</html>"], "unavailable: reply is not JSON"),
            ([b"\xff\xfe\xfa"], "unavailable: reply is not JSON"),
            ([self.http_error(404)], "unavailable: HTTP 404"),
        ):
            with self.subTest(status):
                self.out = self.out.with_name(f"snapshot-{len(self.requests)}")
                records = self.collect(b=replies)
                self.assertTrue(records["b"]["status"].startswith(status), records["b"]["status"])
                self.assertNotIn("files", records["b"])  # nothing is made up for it
                self.assertEqual([records[n]["status"] for n in "ac"], ["ok", "ok"])
                self.assertEqual(len(records["c"]["files"]), 1)
                self.assertIn("1 of 3 repositories were unavailable", self.printed)

    def changed_reply(self, drop=(), **changed):
        """The good reply for repository b with fields replaced or left out."""
        reply = json.loads(self.model("b", ("pytorch_model.bin", "README.md")))
        reply.update(changed)
        return json.dumps({k: v for k, v in reply.items() if k not in drop}).encode()

    def test_a_reply_with_an_unexpected_structure_is_unavailable(self):
        entry = {"rfilename": "pytorch_model.bin", "size": 7, "lfs": {"sha256": "0" * 64}}
        identity, revision, listing = (f"missing or invalid {x}" for x in ("repository ID", "revision", "file list"))
        for reply, reason in (
            (b"[]", "not a JSON object"), (b"null", "not a JSON object"), (b'"text"', "not a JSON object"),
            (self.changed_reply(drop=["id"]), identity), (self.changed_reply(id=5), identity),
            (self.changed_reply(id=""), identity), (self.changed_reply(id="a/b/c"), identity),
            (self.changed_reply(drop=["sha"]), revision), (self.changed_reply(sha=None), revision),
            (self.changed_reply(sha=["a" * 40]), revision), (self.changed_reply(sha="main"), revision),
            (self.changed_reply(drop=["siblings"]), listing), (self.changed_reply(siblings=None), listing),
            (self.changed_reply(siblings={"rfilename": "x"}), listing),
            (self.changed_reply(siblings=[entry, "x"]), "file entry 2 has no valid name"),
            (self.changed_reply(siblings=[{"size": 7}]), "file entry 1 has no valid name"),
            (self.changed_reply(siblings=[{**entry, "rfilename": 3}]), "file entry 1 has no valid name"),
            (self.changed_reply(siblings=[{**entry, "size": "7"}]), "file entry 1 has an invalid size"),
            (self.changed_reply(siblings=[{**entry, "size": True}]), "file entry 1 has an invalid size"),
            (self.changed_reply(siblings=[{**entry, "lfs": "x"}]), "file entry 1 has invalid hash data"),
            (self.changed_reply(siblings=[{**entry, "lfs": {"sha256": 1}}]), "file entry 1 has an invalid SHA-256"),
            (self.changed_reply(siblings=[{**entry, "lfs": {"sha256": "ab"}}]), "file entry 1 has an invalid SHA-256"),
            (self.changed_reply(lastModified=2026), "invalid modification date"),
            (self.changed_reply(cardData=["x"]), "invalid card data"),
        ):
            with self.subTest(reply[:60], reason=reason):
                self.out = self.out.with_name(f"snapshot-{len(self.requests)}")
                records = self.collect(b=[reply])
                self.assertEqual(records["b"]["status"], f"unavailable: unexpected reply, {reason}")
                self.assertEqual(set(records["b"]), {"repository", "traced_eligible_files", "retrieved_at", "status"})
                self.assertEqual([records[n]["status"] for n in "ac"], ["ok", "ok"])
                self.assertEqual(len(records["c"]["files"]), 1)

    def test_fields_that_may_be_absent_are_not_errors(self):
        """Small files have no hash data, and base_model is kept as the owner wrote it."""
        self.replies = {self.api("a"): [json.dumps({
            "id": "a", "sha": self.REVISION, "lastModified": None, "cardData": {"base_model": ["x/y", 5]},
            "siblings": [{"rfilename": "a.txt"}, {"rfilename": "b.txt", "size": 0, "lfs": None},
                         {"rfilename": "c.bin", "size": 1, "lfs": {}}],
        }).encode()]}
        record = collect.collect_one("pub/a", {}, self.out)
        self.assertEqual((record["status"], record["current_name"], record["base_model"], record["card_status"]),
                         ("ok", "a", ["x/y", 5], "no README.md"))
        self.assertEqual([(f["path"], f["size"], f["sha256"]) for f in record["files"]],
                         [("a.txt", None, None), ("b.txt", 0, None), ("c.bin", 1, None)])
        self.replies = {self.api("a"): [self.model("a", files=())]}
        self.assertEqual(collect.collect_one("pub/a", {}, self.out)["files"], [])

    def test_redirects_give_the_same_result_on_every_python_version(self):
        def reply(code, body=b"", **headers):
            message = http.client.HTTPMessage()
            for name, value in headers.items():
                message[name] = value
            response = urllib.response.addinfourl(io.BytesIO(body), message, "", code)
            response.msg = "made up"
            return response

        for code in (301, 302, 303, 307, 308):
            for target, expected in (
                ("/api/models/new/name?blobs=true", (b"found", None)),
                ("https://example.org/api/models/new/name",
                 (None, "redirect refused: https://example.org/api/models/new/name")),
            ):
                class MadeUpSite(urllib.request.HTTPSHandler):
                    def https_open(self, request):
                        if request.full_url.endswith("/new/name?blobs=true"):
                            return reply(200, b"found")
                        return reply(code, Location=target)

                with self.subTest(code=code, target=target), mock.patch.object(
                    collect, "OPENER", urllib.request.build_opener(collect.CheckedRedirects, MadeUpSite)
                ):
                    self.assertEqual(collect.fetch(self.api("a")), expected)

    def test_cut_reply_and_lost_query_are_noticed(self):
        """Both gave an answer that looked complete before."""
        asked = []

        class MadeUpSite(urllib.request.HTTPSHandler):
            def https_open(self, request):
                asked.append(request.full_url)
                message, code, body = http.client.HTTPMessage(), 200, b"0123456789"
                if "/new/" not in request.full_url:
                    code, message["Location"] = 307, "/api/models/new/name"
                elif len(asked) == 2:
                    body = b"0123"
                message["Content-Length"] = "10"
                response = urllib.response.addinfourl(io.BytesIO(body), message, "", code)
                response.msg = "made up"
                return response

        opener = urllib.request.build_opener(collect.CheckedRedirects, MadeUpSite)
        with mock.patch.object(collect, "OPENER", opener):
            self.assertEqual(collect.fetch(self.api("a")), (b"0123456789", None))
        self.assertEqual(asked, [self.api("a"), "https://huggingface.co/api/models/new/name?blobs=true"] * 2)
        self.assertEqual(self.waits, [10])

    def test_a_stopped_collection_leaves_only_cards_and_must_start_in_a_new_folder(self):
        self.card_replies = {self.card("a"): [b"A card."]}
        with self.assertRaises(KeyboardInterrupt):
            self.collect(a=[self.model("a", ("pytorch_model.bin", "README.md"))], b=[KeyboardInterrupt()])
        self.assertEqual([p.relative_to(self.out).as_posix() for p in self.out.rglob("*") if p.is_file()],
                         ["cards/pub__a.md"])
        self.requests.clear()
        with self.assertRaises(FileExistsError):
            self.collect()
        self.assertEqual(self.requests, [])

    def test_unavailable_card_keeps_the_file_hashes(self):
        for failure, status in ((self.http_error(401), "unavailable: HTTP 401"),
                                (http.client.IncompleteRead(b""), "unavailable: network error: IncompleteRead")):
            self.replies = {self.api("a"): [self.model("a", ("pytorch_model.bin", "README.md"))],
                            self.card("a"): [failure]}
            record = collect.collect_one("pub/a", {}, self.out)
            self.assertEqual((record["status"], record["card"], len(record["files"])), ("ok", None, 2))
            self.assertTrue(record["card_status"].startswith(status))

    def test_an_existing_snapshot_is_never_overwritten(self):
        self.collect()
        before = (self.out / "hf_metadata.json").read_bytes()
        with self.assertRaises(FileExistsError):
            self.collect()
        self.assertEqual((self.out / "hf_metadata.json").read_bytes(), before)


class P1Export(unittest.TestCase):
    def test_old_spellings(self):
        self.assertEqual(
            export_p1.add_old_builtin_spellings(["builtins.set", "torch.x"]),
            ["__builtin__.set", "builtins.set", "torch.x"],
        )
        self.assertEqual(exp1.merge_builtin_spellings({"__builtin__.set", "builtins.set"}), {"builtins.set"})

    def test_output_folder_is_created_and_files_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "pilot" / "policies" / "p1_core.json"
            export_p1.write_new(path, "first")
            export_p1.write_new(path.with_name("second.json"), "folder already exists")
            with self.assertRaises(FileExistsError):
                export_p1.write_new(path, "changed")
            self.assertEqual(path.read_text(encoding="utf-8"), "first")


class SummaryNotes(unittest.TestCase):
    """What section 8 says must stand beside a verdict, and the section 3 sample check."""

    def notes(self, repositories):
        links = []
        r = exp1.analyse(repositories, exp1.build_groups(repositories, links), links, CORE)
        return "\n".join(exp1.reading_notes([(U, r)]))

    def test_limit_of_the_10_point_condition_only_for_10_repositories(self):
        ten = toy_repositories()
        self.assertIn("with exactly 10 repositories", self.notes(ten))
        eleven = self.notes({**ten, "pubF/f1": {"best.pt": {"torch.A"}}})
        self.assertNotIn("with exactly", eleven)
        self.assertIn("not a significance test", eleven)
        self.assertEqual(self.notes({r: f for r, f in ten.items() if r != "pubE/e2"}), "")  # no verdict

    def test_sample_compared_with_the_preregistration(self):
        def sample(**changes):
            sizes = {case: size for case, (size, _) in exp1.EXPECTED_SAMPLE.items()}
            return {case: {f"p{i}/r": {} for i in range(n)} for case, n in {**sizes, **changes}.items()}

        def groups(selected, most):
            return {c: {r: min(i, most[c][1] - 1) for i, r in enumerate(rs)} for c, rs in selected.items()}
        same = sample()
        fits = groups(same, exp1.EXPECTED_SAMPLE)
        self.assertEqual(exp1.sample_differences(same, fits), [])
        self.assertEqual(exp1.sample_differences(sample(transformers_settings=150), None), [])
        self.assertEqual(exp1.sample_differences(sample(flair=15, transformers_settings=156), None),
                         ["flair has 15 repositories, expected 16",
                          "transformers_settings has 156 repositories, expected up to 155"])
        fits[U] = {r: r for r in same[U]}
        self.assertEqual(exp1.sample_differences(same, fits), ["ultralytics has 10 publisher groups, expected at most 7"])


class FullRun(unittest.TestCase):
    """The command line, from trace file to manifest, in a temporary folder."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.pilot = Path(temporary.name)
        self.trace = self.pilot / "trace.csv"
        self.trace.write_bytes(toy_trace())
        self.digest = hashlib.sha256(toy_trace()).hexdigest()
        cards = self.pilot / "data/hf_snapshot/cards"
        cards.mkdir(parents=True)
        body = b"A copy of c2 for testing."
        (cards / "e2.md").write_bytes(body)
        records = [record(r) for r in TOY]
        records[-1]["card"] = {"file": "e2.md", "sha256": hashlib.sha256(body).hexdigest()}
        snapshot = {"trace_sha256": self.digest, "repositories": records}
        (cards.parent / "hf_metadata.json").write_text(json.dumps(snapshot))
        self.p1 = self.pilot / "policies/p1_core.json"
        self.p1.parent.mkdir()
        self.p1.write_text(json.dumps({"k": {"globals": sorted(CORE), "reduces": []}}))
        self.core59 = self.pilot / "core59.json"
        self.core59.write_text(json.dumps({"k": {"globals": [], "reduces": []}}))
        (self.pilot / "preregistration.md").write_text("made up")

    def main(self, command, mode="--test-data"):
        with contextlib.redirect_stdout(io.StringIO()):
            exp1.main([command, mode, "--trace", str(self.trace), "--pilot", str(self.pilot),
                       "--core59", str(self.core59)])

    def decide(self, decision):
        with open(self.pilot / "data/rule4_candidates.csv", newline="") as handle:
            rows = [
                dict(r, decision_labeller_1="yes", decision_labeller_2=decision, final_decision=decision,
                     resolution="settled together" if decision == "no" else "")
                for r in csv.DictReader(handle)
            ]
        self.assertEqual(len(rows), 1)
        with open(self.pilot / "data/rule4_decisions.csv", "w", newline="") as handle:
            writer = csv.DictWriter(handle, list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def results(self):
        return {p.name: p.read_bytes() for p in (self.pilot / "results/exp1").iterdir()}

    def test_known_answer_and_repeatability(self):
        self.main("prepare")
        with self.assertRaisesRegex(exp1.Stop, "Rule 4"):
            self.main("run")
        self.decide("no")
        self.main("prepare")
        self.main("run")
        first, manifest = self.results(), (self.pilot / "manifest.json").read_bytes()
        summary = first["summary.md"].decode()
        self.assertIn("TEST OUTPUT", summary)
        self.assertIn("1 statements judged by two labellers, who first disagreed on 1.", summary)
        self.assertIn(
            "| ultralytics | 10 | 5 | 10.0% (1 of 10) | 70.0% (7 of 10) | 30.0% (3 of 10) | +60.0 points | 6 in 4 groups | Supported |", summary)
        self.main("run")
        self.assertEqual((first, manifest), (self.results(), (self.pilot / "manifest.json").read_bytes()))
        missing = list(csv.DictReader(io.StringIO(first["missing_permissions.csv"].decode())))
        self.assertEqual(
            {(m["repository"], m["permission"]) for m in missing if m["policy"] == "P4"},
            {("pubB/b2", "lib.y"), ("pubD/d1", "lib.w"), ("pubD/d2", "lib.w")})

    def test_manifest_and_comparison_of_two_runs(self):
        for script in (exp1, repro):
            shutil.copy(script.__file__, self.pilot)
        self.main("prepare")
        self.decide("no")
        self.main("prepare")
        with mock.patch.object(exp1, "__file__", str(self.pilot / "exp1.py")):
            self.main("run")
        entry = json.loads((self.pilot / "manifest.json").read_text())["experiments"]["exp1"]
        self.assertEqual(set(entry["policies"]), {"policies/p1_core.json", "core59.json"})
        self.assertEqual(set(entry["outputs"]), {f"results/exp1/{name}" for name in self.results()})
        prepared = {"traces.jsonl", "exclusions.csv", "rule4_candidates.csv", "rule4_decisions.csv", "links.csv", "groups.csv"}
        self.assertLessEqual({"trace.csv", *(f"data/{name}" for name in prepared)}, set(entry["inputs"]))
        self.assertLessEqual({"exp1.py", "repro.py"}, set(entry["inputs"]))
        self.assertEqual(repro.verify(self.pilot), ([], []))
        with tempfile.TemporaryDirectory() as folder:
            second = Path(folder, "pilot")
            shutil.copytree(self.pilot, second)
            shutil.rmtree(second / "results")
            (second / "manifest.json").unlink()
            with contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(exp1, "__file__", str(second / "exp1.py")):
                exp1.main(["run", "--test-data", "--trace", str(second / "trace.csv"), "--pilot", str(second),
                           "--core59", str(second / "core59.json")])
            self.assertEqual(repro.compare(self.pilot, second), ([], []))

    def test_exclusions_and_notes_in_the_summary(self):
        self.trace.write_bytes(self.trace.read_bytes() + (
            line("pubA/a1", ["Ultralytics"], {"best.pt": ["from torch import A", "from lib import x"]}) + "\n"
            + line("other/none", ["Ultralytics"], {"optimizer.pt": ["from q import Q"]}) + "\n").encode())
        self.main("prepare")
        self.decide("no")
        self.main("prepare")
        self.main("run")
        summary = self.results()["summary.md"].decode()
        for text in ("| repeats an earlier row with the same traces | 1 |", "| training-state or settings file | 1 |",
                     "| matching repository with no eligible file | 1 |", "ultralytics: with exactly 10 repositories",
                     "not checked for made-up data"):
            self.assertIn(text, summary)

    def label(self, rows, header=exp1.LABEL_KEY + exp1.LABELS):
        with open(self.pilot / "data/cause_labels.csv", "w", newline="") as handle:
            csv.writer(handle).writerows([header, *rows])

    def test_agreement_counts_pairs_and_reports_files_separately(self):
        # w is missing from two files of d1, so there are 4 file-level misses but 3 pairs.
        d1 = '|best.pt|from torch import A, from lib import w|[]|'
        text = self.trace.read_text()
        self.assertEqual(text.count("pubD/d1|['Ultralytics']" + d1), 1)
        self.trace.write_text(text.replace("pubD/d1|['Ultralytics']" + d1,
                                           "pubD/d1|['Ultralytics']" + d1 + "last.pt|from lib import w|[]|"))
        self.main("prepare")
        self.decide("no")
        self.main("prepare")
        self.main("run")
        first = self.results()
        self.assertIn(b"| ultralytics | 3 | 4 | not labelled yet |", first["summary.md"])
        rows = [r for r in csv.DictReader(io.StringIO(first["missing_permissions.csv"].decode())) if r["policy"] == "P4"]
        self.assertEqual({r["repository"]: (r["files_missing_it"], r["file_names"]) for r in rows},
                         {"pubB/b2": ("1", "best.pt"), "pubD/d1": ("2", "best.pt; last.pt"), "pubD/d2": ("1", "best.pt")})
        lib, name = "library class", "name mismatch"
        keys = [(U, "pubB/b2", "lib.y"), (U, "pubD/d1", "lib.w"), (U, "pubD/d2", "lib.w")]
        labels = [(*keys[0], lib, lib, lib), (*keys[1], name, lib, name), (*keys[2], name, name, name)]
        self.label(labels)
        self.main("run")
        second = self.results()
        # Pairs: 2 of 3 agree, chance 4/9, kappa 0.4. Counting files would give 2 of 4.
        self.assertIn(b"| ultralytics | 3 | 4 | 66.7% (2 of 3) | 0.40 | library class 1, name mismatch 2"
                      b" | library class 1, name mismatch 3 |", second["summary.md"])
        self.assertEqual(first["coverage_by_fold.csv"], second["coverage_by_fold.csv"])
        for bad in (labels[:2], labels + labels[:1], [*labels[:2], (*keys[2], name, "", name)]):
            self.label(bad)
            with self.assertRaises(exp1.Stop):
                self.main("run")
        self.label(labels, header=("case", *exp1.LABEL_KEY[1:], *exp1.LABELS))
        with self.assertRaisesRegex(exp1.Stop, "columns"):
            self.main("run")

    def test_gaps_are_logged(self):
        path = self.pilot / "data/hf_snapshot/hf_metadata.json"
        snapshot = json.loads(path.read_text())
        for r in snapshot["repositories"]:
            r["card_status"] = "ok" if r["card"] else "no README.md"
        snapshot["repositories"][0]["card_status"] = "unavailable: HTTP 500"
        snapshot["repositories"][1]["files"] = [{"path": "best.pt", "size": 1, "sha256": None}]
        snapshot["repositories"][2]["status"] = "unavailable: HTTP 404"
        path.write_text(json.dumps(snapshot))
        self.main("prepare")
        self.decide("no")
        self.main("prepare")
        self.main("run")
        summary = self.results()["summary.md"].decode()
        self.assertIn("record unavailable for 1 of 10 repositories: pubB/b1.", summary)
        self.assertIn("card could not be read for 1 repositories: pubA/a1.", summary)
        self.assertIn("eligible file in 1 repositories: pubA/a2.", summary)

    def test_a_yes_decision_merges_groups(self):
        self.main("prepare")
        self.decide("yes")
        self.main("prepare")
        self.assertIn("pubc+pube", (self.pilot / "data/groups.csv").read_text())

    def test_unresolved_pair_in_the_results(self):
        self.main("prepare")
        self.decide("no")
        self.main("prepare")
        self.main("run")
        self.assertIn(b"could not agree on (link rule 4)\n\nNone.", self.results()["summary.md"])
        self.assertNotIn(b"unresolved pairs linked", self.results()["summary.md"])
        self.assertIn(b"There are no unresolved pairs", self.results()["summary.md"])
        path = self.pilot / "data/rule4_decisions.csv"
        path.write_text(path.read_text().replace(",no,no,", ",no,unresolved,"))
        self.main("prepare")
        self.main("run")
        self.assertIn(b"| ultralytics | pubC/c2 | pubE/e2 | no |", self.results()["summary.md"])
        # The main analysis still has 5 groups. The check links c2 and e2, which leaves 4:
        # C+E 1/2, A 1, B 1/2, D 0. Hand-worked in test_links_move_groups_out_of_training.
        summary = self.results()["summary.md"].decode()
        self.assertIn("| ultralytics | 10 | 5 | 10.0% (1 of 10) | 70.0% (7 of 10) | 30.0% (3 of 10) | +60.0 points"
                      " | 6 in 4 groups | Supported; differs under: unresolved pairs linked |", summary)
        self.assertIn("| ultralytics | unresolved pairs linked | 4 | 6.2% (1 of 10) | 50.0% (5 of 10) | +43.8 points"
                      " | No verdict (below minimum size) | **YES** |", summary)

    def test_ai_ratings_are_never_reported_as_labellers(self):
        """Amendment 2: other column names and wording, the same figures."""
        def summary():
            self.main("prepare")
            self.main("run")
            return self.results()
        self.main("prepare")
        self.decide("no")
        people = summary()
        path = self.pilot / "data/rule4_decisions.csv"
        path.write_text(path.read_text().replace("decision_labeller_", "rating_ai_"))
        machine = summary()
        text = machine.pop("summary.md").decode()
        self.assertNotIn("abeller", text)
        self.assertIn("1 statements rated by two AI passes, not by people. They differed on 1.", text)
        self.assertIn("Supported; exploratory, see below |", text)
        self.assertNotIn("AI", people.pop("summary.md").decode())
        self.assertEqual(people, machine)

    def test_ai_ratings_may_stay_unresolved_although_equal(self):
        self.main("prepare")
        self.decide("yes")
        path = self.pilot / "data/rule4_decisions.csv"
        text = path.read_text().replace("yes,yes,yes,", "yes,yes,unresolved,wording unclear")
        path.write_text(text)
        with self.assertRaisesRegex(exp1.Stop, "contradicts both"):
            self.main("prepare")
        path.write_text(text.replace("decision_labeller_", "rating_ai_"))
        self.main("prepare")
        self.main("run")
        summary = self.results()["summary.md"].decode()
        self.assertIn("## Repository pairs left unresolved by the AI ratings", summary)
        self.assertIn(exp1.PAIRS_LINKED, summary)
        path.write_text(text.replace("decision_labeller_", "rating_ai_").replace("wording unclear", ""))
        with self.assertRaisesRegex(exp1.Stop, "contradicts both"):
            self.main("prepare")

    def test_changed_group_table_stops(self):
        self.main("prepare")
        self.decide("no")
        self.main("prepare")
        path = self.pilot / "data/groups.csv"
        path.write_text(path.read_text().replace("puba", "pubb"))
        with self.assertRaisesRegex(exp1.Stop, "groups.csv"):
            self.main("run")
        self.assertFalse((self.pilot / "results").exists())

    def test_approved_run_guards(self):
        with self.assertRaisesRegex(exp1.Stop, "frozen trace"):
            self.main("prepare", "--approved-run")
        frozen = dict(TRACE_SHA256=self.digest, TRACE_ROWS=11, IDENTICAL_REPEATS=0, CONFLICTING_REPEATS=set())
        with mock.patch.multiple(exp1, **frozen), mock.patch.object(exp1, "__file__", str(self.pilot / "exp1.py")):
            with self.assertRaisesRegex(exp1.Stop, "not test data"):
                self.main("prepare")
            (self.pilot / "exp1.py").write_text("stand-in for the script")
            self.main("prepare", "--approved-run")
            self.decide("no")
            self.main("prepare", "--approved-run")
            side = self.p1.with_suffix(".provenance.json")
            digest = hashlib.sha256(self.p1.read_bytes()).hexdigest()
            total = len(exp1.load_policy(self.p1))
            final = {"status": "final", "policy_sha256": digest, "torch_version": "2.6.0+cu124",
                     "entries_from_pytorch": 128, "entries_total": total}
            side.write_text(json.dumps({"status": "TEST export", "policy_sha256": digest}))
            with self.assertRaisesRegex(exp1.Stop, "test export"):
                self.main("run", "--approved-run")
            for wrong in ({"torch_version": "2.5.0"}, {"entries_from_pytorch": 122}, {"entries_total": total + 1}):
                side.write_text(json.dumps({**final, **wrong}))
                with self.assertRaisesRegex(exp1.Stop, "P1 "):
                    self.main("run", "--approved-run")
            side.write_text(json.dumps(final))
            with self.assertRaisesRegex(exp1.Stop, "should hold 59 entries"):
                self.main("run", "--approved-run")
            core59 = json.dumps({"k": {"globals": [f"torch.x{i}" for i in range(58)] + ["torch.A"]}})
            (self.pilot / "core59.json").write_text(core59)
            (self.pilot / "repro.py").write_text("stand-in for the shared module")

            def git(*arguments):
                subprocess.run(["git", "-C", str(self.pilot), "-c", "user.name=t", "-c", "user.email=t@t",
                                "-c", "commit.gpgsign=false", *arguments], check=True, capture_output=True)
            git("init")
            with self.assertRaisesRegex(exp1.Stop, "ls-files"):
                self.main("run", "--approved-run")
            git("add", ".")
            with self.assertRaisesRegex(exp1.Stop, "Commit all"):
                self.main("run", "--approved-run")
            self.assertFalse((self.pilot / "results").exists())
            git("commit", "-m", "made up")
            self.main("run", "--approved-run")
            self.assertNotIn(b"TEST OUTPUT", self.results()["summary.md"])
            self.assertEqual(repro.verify(self.pilot), ([], []))
            for name in ("preregistration.md", "repro.py", "policies/p1_core.provenance.json", "core59.json"):
                path = self.pilot / name
                original = path.read_bytes()
                path.write_bytes(original + b"\n")  # an edit that was not committed
                with self.assertRaisesRegex(exp1.Stop, "Commit all"):
                    self.main("run", "--approved-run")
                path.write_bytes(original)

    def test_unreadable_row_is_logged_and_stops(self):
        good = self.trace.read_bytes()
        self.trace.write_bytes(good + b"bad/row|['t']|f.pt\n")
        for command in ("prepare", "run"):
            with self.assertRaisesRegex(exp1.Stop, "Line 12 .bad/row. cannot be read"):
                self.main(command)
        log = self.pilot / "data/unreadable_rows.csv"
        self.assertTrue(log.read_text().startswith("line,repository,reason\n12,bad/row,"))
        self.assertFalse((self.pilot / "data/traces.jsonl").exists())
        self.trace.write_bytes(good)
        self.main("prepare")
        self.assertFalse(log.exists())

    def test_wrong_row_count_stops(self):
        with mock.patch.multiple(exp1, TRACE_SHA256=self.digest, TRACE_ROWS=12):
            with self.assertRaisesRegex(exp1.Stop, "counts"):
                self.main("prepare", "--approved-run")


if __name__ == "__main__":
    unittest.main()
