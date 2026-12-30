#!/usr/bin/env python3
"""Can Experiment 2 reach a decision? A planning calculation, not a result.

Needs Python 3.9 or later and the scripts beside this file. It reads no trace, model or
metadata and uses no network. It uses only the counts written in Round 8 (section 3)
and made-up rates, and applies the real decision rules of exp2.py to them.

    python3 exp2_feasibility.py --out folder
"""

import argparse
import math
from itertools import product
from pathlib import Path

import exp2
from exp1 import EXPECTED_SAMPLE, MIN_GROUPS, MIN_REPOSITORIES, SETTINGS_CASE
from repro import csv_bytes

# Section 3, "Expected sample from metadata alone": (repositories, publisher groups).
# 7 Ultralytics groups may fall to 3 if all four "yolov8" publishers are linked (S15).
EXPECTED = {case: size for case, size in EXPECTED_SAMPLE.items() if case != SETTINGS_CASE}
LOWEST_ULTRALYTICS = 3

# Made-up shares of publisher groups: (rescued by static analysis, missed by P4 and not rescued).
RATES = (
    ("P4 covers everything", 0.0, 0.0),
    ("P4 misses 2%, none rescued", 0.0, 0.02),
    ("P4 misses 5%, none rescued", 0.0, 0.05),
    ("Rescue 1%, P4 misses 2% in all", 0.01, 0.01),
    ("Rescue 2%, P4 misses 4% in all", 0.02, 0.02),
    ("Rescue 5%, P4 misses 10% in all", 0.05, 0.05),
    ("Rescue 10%, P4 misses 15% in all", 0.10, 0.05),
    ("Rescue 20%, P4 misses 25% in all", 0.20, 0.05),
    ("Rescue 30%, P4 misses 35% in all", 0.30, 0.05),
)
GROUPS = (10, 20, 40, 60, 100)


def shortfall(repositories, groups):
    return max(0, MIN_GROUPS - groups), max(0, MIN_REPOSITORIES - repositories), max(0, exp2.LITTLE_GROUPS - groups)


def library_chances(groups, rescue, other):
    """(chance of meeting T5, chance of meeting T6) for one library with one repository
    per group. Groups are independent: rescued, missed but not rescued, or covered by P4."""
    helps = little = 0.0
    for rescued in range(groups + 1):
        for missed in range(groups - rescued + 1):
            covered = groups - rescued - missed
            chance = (math.comb(groups, rescued) * math.comb(groups - rescued, missed)
                      * rescue**rescued * other**missed * (1 - rescue - other) ** covered)
            if not chance:
                continue
            (outcome,) = exp2.possible_outcomes({
                "p4": exp2.Fraction(covered, groups), "rescue": exp2.Fraction(rescued, groups), "rescued_groups": rescued})
            helps += chance * outcome[0]
            little += chance * outcome[1]
    return helps, little


def decision_chances(sizes, rescue, other):
    """Chance of each decision for independent libraries of the given group counts."""
    chances = dict.fromkeys((exp2.HELPS, exp2.LITTLE, exp2.NO_BENEFIT, exp2.INCONCLUSIVE), 0.0)
    single = {g: library_chances(g, rescue, other) for g in set(sizes)}
    enough = min(sizes) >= exp2.LITTLE_GROUPS
    for outcomes in product(((True, False), (False, True), (False, False)), repeat=len(sizes)):
        chance = 1.0
        for size, (helps, little) in zip(sizes, outcomes):
            h, l = single[size]
            chance *= h if helps else l if little else 1 - h - l
        chances[exp2.label(outcomes, enough)] += chance
    return chances


def tables():
    supply = []
    for name, (repositories, groups) in EXPECTED.items():
        supply.append((name, repositories, groups, "yes" if exp2.qualifies(repositories, groups) else "no",
                       *shortfall(repositories, groups)))
    low = EXPECTED["ultralytics"][0]
    supply.append(("ultralytics, if all four yolov8 publishers are linked", low, LOWEST_ULTRALYTICS,
                   "no", *shortfall(low, LOWEST_ULTRALYTICS)))
    chances = []
    mixes = [(str(g) + " in each of 3", (g,) * 3) for g in GROUPS]
    mixes += [("60, 60, 60 and 60", (60,) * 4), ("60, 60, 60 and 5", (60, 60, 60, 5))]
    for (text, rescue, other), (name, sizes) in product(RATES, mixes):
        chances.append((text, name, *decision_chances(sizes, rescue, other).values()))
    return supply, chances


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(arguments)
    supply, chances = tables()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "exp2-supply.csv").write_bytes(csv_bytes(
        ("library", "repositories", "publisher_groups", "qualifies", "groups_short_of_5", "repositories_short_of_10",
         "groups_short_of_60"), supply))
    (args.out / "exp2-decision-chances.csv").write_bytes(csv_bytes(
        ("made_up_rates", "publisher_groups", "helps", "adds_little", "no_benefit_observed", "inconclusive"),
        [(*row[:2], *(f"{value:.4f}" for value in row[2:])) for row in chances]))
    print(f"{sum(row[3] == 'yes' for row in supply[:4])} of {exp2.GATE_LIBRARIES} qualifying libraries expected")


if __name__ == "__main__":
    main()
