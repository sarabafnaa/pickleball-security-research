#!/usr/bin/env python3
"""Calculate the results of exp2_first.py (Amendment 9) a second time, without exp1.py, exp2.py or exp2_first.py.

  python3 check_first.py --pilot pilot --core59 evaluation/weights-only/weightsonly.json

It reads the cleaned traces, the rule 4 list, the "fewest links" and the policy files. It builds "most links" and
both sets of groups by itself, and compares groups.csv, links.csv, limits.csv, means.csv, added_permissions.csv and
repositories.csv. It changes nothing. It does not check link rules 1 to 3, the search that makes the rule 4 list or
the exclusions. It was written by the same AI model as exp2_first.py, so it finds slips, not misreadings.
"""

import argparse
import csv
import json
import sys
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path

LIBRARY = {"ultralytics": "yolov11"}
WAYS = ("fewest links", "most links")


def rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def components(repositories, links):
    """Groups as sets of publishers, by repeated merging."""
    groups = [{r.split("/")[0].lower()} for r in repositories]
    for a, b in links:
        groups.append({a.split("/")[0].lower(), b.split("/")[0].lower()})
    while True:
        merged = []
        for g in groups:
            touching = [m for m in merged if m & g]
            merged = [m for m in merged if not m & g] + [set().union(g, *touching)]
        if len(merged) == len(groups):
            break
        groups = merged
    return {r: "+".join(sorted(next(g for g in groups if r.split("/")[0].lower() in g))) for r in repositories}


def short(name):
    kind, rest = name[:2], name[2:]
    return kind + rest[7:] if rest.startswith(("yolov5.models.", "yolov5.utils.")) else name


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--core59", type=Path, required=True)
    args = parser.parse_args(arguments)
    first, results = args.pilot / "data/exp2/first", args.pilot / "results/exp2-first"
    differences, compared = [], 0

    def compare(what, mine, theirs):
        nonlocal compared
        compared += 1
        if mine != theirs:
            differences.append(f"{what}: {mine!r} here, {theirs!r} in the file")

    def policy(path):
        (lists,) = json.loads(path.read_text(encoding="utf-8")).values()
        return {"G " + n for n in lists["globals"]} | {"I " + n for n in lists["reduces"]}

    def static(case, name):
        path = args.pilot / "policies" / name / f"{LIBRARY.get(case, case)}.json"
        return policy(path) if path.exists() else None

    files = defaultdict(lambda: defaultdict(list))
    for line in (first / "clean_traces.jsonl").read_text(encoding="utf-8").splitlines():
        t = json.loads(line)
        files[t["test_case"]][t["repository"]].append({"G " + n for n in t["globals"]} | {"I " + n for n in t["invocations"]})
    links = defaultdict(set)
    for r in rows(first / "links.csv"):
        links[r["calculation"], r["test_case"]].add(tuple(sorted((r["repository_a"], r["repository_b"]))))
    listed = defaultdict(set)
    for r in rows(first / "rule4_candidates.csv"):
        listed[r["test_case"]].add(tuple(sorted((r["repository_a"], r["repository_b"]))))
    written = {(r["calculation"], r["test_case"], r["repository"]): r["group"] for r in rows(first / "groups.csv")}
    limits = {tuple(r[c] for c in ("analysis", "test_case", "part", "row")): r for r in rows(results / "limits.csv")}
    means = {tuple(r[c] for c in ("analysis", "test_case", "calculation", "row")): r for r in rows(results / "means.csv")}
    extra = {tuple(r[c] for c in ("analysis", "test_case", "calculation", "kind")): r for r in rows(results / "added_permissions.csv")}
    single = {(r["analysis"], r["test_case"], r["repository"]): r for r in rows(results / "repositories.csv")}
    seen = {json.loads(line)["repository"].lower() for line in (args.pilot / "data/traces.jsonl").read_text(encoding="utf-8").splitlines()}
    done = {name: set() for name in ("limits", "means", "extra", "single", "groups")}

    for case, own in files.items():
        pairs = {WAYS[0]: links[WAYS[0], case], WAYS[1]: links[WAYS[0], case] | listed[case]}
        compare(f"{case}, pairs with most links", pairs[WAYS[1]], links[WAYS[1], case])
        group = {way: components(own, pairs[way]) for way in WAYS}
        for way in WAYS:
            for r in own:
                compare(f"{case}, {way}, group of {r}", group[way][r], written.get((way, case, r)))
                done["groups"].add((way, case, r))
        for analysis, core, folder in (("main", policy(args.pilot / "policies/p1_core.json"), "p5"),
                                       ("59-entry core", policy(args.core59), "p5_59"),
                                       ("without the yolov5 prefix", policy(args.pilot / "policies/p1_core.json"), "p5")):
            change = short if analysis.startswith("without") else str
            if change is short and case == "transformers_settings":
                continue
            wanted = {r: [{change(n) for n in f} for f in fs] for r, fs in own.items()}
            core = {change(n) for n in core}
            p2, p3, p5 = ({change(n) for n in p} if p is not None else None for p in (static(case, "p2"), static(case, "p3"), static(case, folder)))
            path = args.pilot / "policies/c1" / f"{LIBRARY.get(case, case)}.json"
            own_classes = {change(k + n) for n in json.loads(path.read_text(encoding="utf-8"))["classes"] for k in ("G ", "I ")} if path.exists() else None
            covered = {}
            for way in WAYS:
                adds = []
                for r, fs in wanted.items():
                    learned = core.union(*(f for other, gs in wanted.items() if group[way][other] != group[way][r] for f in gs))
                    rules = {"P1": core, "P2": p2, "P3": p3, "P4": learned, "P5": None if p5 is None else core | p5,
                             "P6": None if p5 is None else learned | p5, "C1": None if own_classes is None else learned | own_classes}
                    for p, names in rules.items():
                        covered[way, p, r] = None if names is None else all(f <= names for f in fs)
                    if p5 is not None:
                        adds.append(p5 - learned)
                for kind, letter in (("global", "G"), ("invocation", "I")):
                    sizes = [sum(n[0] == letter for n in a) for a in adds]
                    line = extra.get((analysis, case, way, kind), {})
                    compare(f"{analysis}, {case}, {way}, added {kind}", (str(min(sizes)), str(max(sizes))) if sizes else ("", ""),
                            (line.get("fewest_in_a_fold"), line.get("most_in_a_fold")))
                    done["extra"].add((analysis, case, way, kind))
            few, many = WAYS
            for row in ("P1", "P2", "P3", "P4", "P5", "P6", "C1", "rescue by P6", "rescue by C1"):
                better = row[-2:]
                gone = covered[few, better, next(iter(wanted))] is None

                def holds(way, r):
                    return covered[way, better, r] and not (row.startswith("rescue") and covered[way, "P4", r])

                for way in WAYS:
                    parts = defaultdict(list)
                    for r in wanted:
                        parts[group[way][r]].append(0 if gone else int(holds(way, r)))
                    value = "" if gone else f"{float(sum(F(sum(v), len(v)) for v in parts.values()) / len(parts)):.6f}"
                    line = means.get((analysis, case, way, row), {})
                    compare(f"{analysis}, {case}, {way}, mean {row}", (str(len(parts)), value), (line.get("publisher_groups"), line.get("mean_over_groups")))
                    done["means"].add((analysis, case, way, row))
                if row.startswith("rescue"):
                    sure = {r for r in wanted if covered[many, better, r] and not covered[few, "P4", r]}
                    most = {r for r in wanted if covered[few, better, r] and not covered[many, "P4", r]}
                else:
                    sure = {r for r in wanted if covered[few, better, r] and covered[many, better, r]}
                    most = {r for r in wanted if covered[few, better, r] or covered[many, better, r]}
                for part, members in (("all", set(wanted)), ("in Experiment 1", {r for r in wanted if r.lower() in seen}),
                                      ("not in Experiment 1", {r for r in wanted if r.lower() not in seen})):
                    line = limits.get((analysis, case, part, row), {})
                    publishers = [len({r.split("/")[0].lower() for r in s & members}) for s in (sure, most)]
                    mine = ["", "", "", ""] if gone else [str(len(sure & members)), str(len(most & members)), *map(str, publishers)]
                    compare(f"{analysis}, {case}, {part}, {row}", [str(len(members)), *mine], [line.get(c) for c in (
                        "repositories", "in_every_case", "at_most", "publishers_in_every_case", "publishers_at_most")])
                    done["limits"].add((analysis, case, part, row))
            for r in wanted:
                line = single.get((analysis, case, r), {})
                for p in ("P1", "P2", "P3", "P4", "P5", "P6", "C1"):
                    for way in WAYS:
                        answer = covered[way, p, r]
                        compare(f"{analysis}, {case}, {r}, {p}, {way}", "" if answer is None else "yes" if answer else "no", line.get(f"{p}, {way}"))
                done["single"].add((analysis, case, r))
    for name, table in (("limits", limits), ("means", means), ("extra", extra), ("single", single), ("groups", written)):
        compare(f"{name}: rows that were not expected", set(), set(table) - done[name])
    print(f"{compared} values compared, {len(differences)} differences")
    for line in differences[:20]:
        print("  " + line)
    return len(differences)


if __name__ == "__main__":
    sys.exit(bool(main()))
