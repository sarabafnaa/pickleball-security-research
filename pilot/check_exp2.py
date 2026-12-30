#!/usr/bin/env python3
"""Experiment 2: calculate the main results a second time, without exp1.py or exp2.py.

Written from sections 6 to 8 of the preregistration, with plain sets and fractions. It reads the
prepared data, the publisher groups and the policy files, and compares its own numbers with
results/exp2/library_results.csv and decision.json. It changes nothing.

  python3 check_exp2.py --pilot pilot --core59 evaluation/weights-only/weightsonly.json

It checks: coverage of P1 to P6 and C1, rescue, rescued groups, their upper 95% limit, learned-only
gain, the 59-entry and two-source checks, the intervals written in summary.md, and the decision.
It does not check link rules, "too narrow", the other sensitivity checks or the counts of permissions.
It shares the AI model and the reading of the rules with exp2.py, so it finds slips, not misreadings.
"""

import argparse
import csv
import json
import math
import random
import re
import sys
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path

LIBRARY_FILE = {"ultralytics": "yolov11"}
SETTINGS = "transformers_settings"
MODEL_CASES = ("flair", "pyannote", "yolov5", "ultralytics", "fastai", "setfit", "xtts")


def names(path):
    (lists,) = json.loads(path.read_text(encoding="utf-8")).values()
    return {"G " + n for n in lists["globals"]} | {"I " + n for n in lists["reduces"]}


def rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def coverage(files, group, policy_without):
    """Mean over groups of the share of covered repositories, and the covered repositories."""
    shares, covered = {}, set()
    for g in sorted(set(group.values())):
        own, policy = [r for r in files if group[r] == g], policy_without(g)
        good = {r for r in own if all(wanted <= policy for wanted in files[r])}
        covered |= good
        shares[g] = F(len(good), len(own))
    return shares, covered


def upper(k, n):
    """One-sided 95% Clopper-Pearson limit, by bisection on the exact binomial sum."""
    if k == n:
        return 1.0
    low, high = 0.0, 1.0
    for _ in range(80):
        p = (low + high) / 2
        tail = sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))
        low, high = (p, high) if tail > 0.05 else (low, p)
    return high


def calculate(pilot, case, files, group, core, folder, minimum):
    library = LIBRARY_FILE.get(case, case)

    def static(policy, where=None):
        path = pilot / "policies" / (where or policy) / f"{library}.json"
        return names(path) if path.exists() else None

    def learned(without):
        seen = defaultdict(set)
        for r, wanted in files.items():
            if group[r] != without:
                for name in set().union(*wanted):
                    seen[name].add(group[r])
        return core | {n for n, sources in seen.items() if len(sources) >= minimum}

    p2, p3, p5, c1 = static("p2"), static("p3"), static("p5", folder), pilot / f"policies/c1/{library}.json"
    policies = {"p1": lambda g: core, "p4": learned}
    if p2 is not None:
        policies["p2"] = lambda g: p2
    if p3 is not None:
        policies["p3"] = lambda g: p3
    if p5 is not None:
        policies["p5"] = lambda g: core | p5
        policies["p6"] = lambda g: learned(g) | core | p5
    if c1.exists():
        own = json.loads(c1.read_text(encoding="utf-8"))["classes"]
        policies["c1"] = lambda g: learned(g) | {"G " + n for n in own} | {"I " + n for n in own}
    found = {p: coverage(files, group, rule) for p, rule in policies.items()}
    count = len(set(group.values()))
    mean = {p: sum(shares.values()) / count for p, (shares, _) in found.items()}
    result = {"repositories": len(files), "publisher_groups": count, **{f"coverage_{p}": v for p, v in mean.items()}}
    if "p6" in mean:
        won = found["p6"][1] - found["p4"][1]
        won_groups = {group[r] for r in won}
        result.update(rescue=mean["p6"] - mean["p4"], rescued_repositories=len(won), rescued_groups=len(won_groups),
                      rescued_groups_upper_95=upper(len(won_groups), count), learned_only_gain=mean["p6"] - mean["p5"])
    if "c1" in mean:
        result["c1_rescue"] = mean["c1"] - mean["p4"]
    intervals = {}
    if count >= 20:  # section 7: 10,000 resamples of the groups, seed 20261227, nearest rank
        columns = {p.upper(): [float(shares[g]) for g in sorted(shares)] for p, (shares, _) in found.items()}
        if "p6" in found:
            columns["rescue"] = [float(found["p6"][0][g] - found["p4"][0][g]) for g in sorted(found["p4"][0])]
        draw, means = random.Random(20261227), {c: [] for c in columns}
        for _ in range(10000):
            picked = [int(draw.random() * count) for _ in range(count)]
            for c, values in columns.items():
                means[c].append(math.fsum(values[i] for i in picked) / count)
        intervals = {c: (sorted(v)[249], sorted(v)[9749]) for c, v in means.items()}
    return result, intervals


def decision(results, missing_rule):
    """Section 8 in its order. None if a missing static policy leaves the outcome to exp2.py's own rule."""
    fit = [r for c, r in results.items() if c != SETTINGS and r["publisher_groups"] >= 5 and r["repositories"] >= 10]
    if len(fit) < 3:
        return "no experiment 2 decision"
    if any("rescue" not in r for r in fit) and missing_rule != "rule-out-little":
        return None
    if sum(r.get("rescue", 0) >= F(1, 10) and r.get("rescued_groups", 0) >= 2 for r in fit) >= 2:
        return "static analysis helps"
    if all("rescue" in r and r["rescue"] <= F(2, 100) and r["coverage_p4"] >= F(95, 100) for r in fit):
        return "static analysis adds little" if all(r["publisher_groups"] >= 60 for r in fit) else "no benefit observed"
    return "inconclusive"


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--core59", type=Path, required=True)
    args = parser.parse_args(arguments)
    pilot, data, out = args.pilot, args.pilot / "data/exp2", args.pilot / "results/exp2"
    aside = {r["repository"] for r in rows(data / "suspicious.csv")} if (data / "suspicious.csv").exists() else set()
    files, group = defaultdict(lambda: defaultdict(list)), defaultdict(dict)
    for line in (data / "clean_traces.jsonl").read_text(encoding="utf-8").splitlines():
        t = json.loads(line)
        if t["repository"] not in aside:
            files[t["test_case"]][t["repository"]].append(
                {"G " + n for n in t["globals"]} | {"I " + n for n in t["invocations"]})
    for row in rows(data / "groups.csv"):
        if row["repository"] not in aside:
            group[row["test_case"]][row["repository"]] = row["group"]

    p1, p59 = names(pilot / "policies/p1_core.json"), names(args.core59)
    reported = {(r["test_case"], r["analysis"]): r for r in rows(out / "library_results.csv")}
    summary = (out / "summary.md").read_text(encoding="utf-8")
    problems, compared, results = [], 0, {}
    analyses = {a for _, a in reported}
    main_name = next(a for a in analyses if a == "main")
    kinds = {main_name: (p1, "p5", 1)}
    for a in analyses:
        if "59" in a:
            kinds[a] = (p59, "p5_59", 1)
        elif re.search(r"\b(two|2)\b.*source", a):
            kinds[a] = (p1, "p5", 2)
    for analysis, (core, folder, minimum) in kinds.items():
        for case in files:
            if len(set(group[case].values())) < 2:
                continue
            found, intervals = calculate(pilot, case, files[case], group[case], core, folder, minimum)
            if analysis == main_name:
                results[case] = found
            row = reported.get((case, analysis))
            if row is None:
                problems.append(f"{case}, {analysis}: no row in library_results.csv")
                continue
            for column in (c for c in row if c not in ("test_case", "analysis")):
                mine = f"{float(found[column]):.6f}" if column in found else ""
                theirs = f"{float(row[column]):.6f}" if row[column] else ""
                compared += 1
                if mine != theirs:
                    problems.append(f"{case}, {analysis}, {column}: {theirs or 'empty'} reported, {mine or 'empty'} here")
            for name, (low, high) in intervals.items() if analysis == main_name else ():
                compared += 1
                if f"| {case} | {name} | {low * 100:.1f}% to {high * 100:.1f}%" not in summary:
                    problems.append(f"{case}, interval of {name}: {low:.4f} to {high:.4f} is not in summary.md")
    record = json.loads((out / "decision.json").read_text(encoding="utf-8"))
    mine = decision(results, record["settings"]["missing_policy"])
    if mine is None or not record["complete_traces"]:
        print("The decision was not checked: a trace or a static policy is missing.")
    else:
        compared += 1
        if not record["label"].lower().startswith(mine):
            problems.append(f"decision: “{record['label']}” reported, “{mine}” here")
    print(f"{'TEST DATA. ' if record['test_data'] else ''}{compared} values compared, {len(problems)} differences.")
    print("\n".join(problems))
    return problems


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
