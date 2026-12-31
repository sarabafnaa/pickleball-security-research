#!/usr/bin/env python3
"""A second calculation of the H3 result.

Written from section 8 of the preregistration and Amendment 1. It shares no code with
exp3_rules.py and uses other formulas:

  limits   whole-number arithmetic. D is compared with 10% through binomial tails counted in
           units of 10^-n, and the shown limits are found on a grid of billionths
  Fisher   the chance of each table from the one before it, from the most extreme table down
  verdict  from the counts of agreeing and disagreeing groups, not from the 2 x 2 table alone

    python3 check_exp3.py [--pilot FOLDER]   Compare with results/exp3/h3.json. Exit code 1 if
                                             anything differs.
"""

import argparse
import csv
import json
import sys
from fractions import Fraction
from pathlib import Path

GRID = 10**9
LOADS = {"clean load": True, "load with stand-ins": True, "failed load": False}
UNPROCESSED = "not tested: not processed by the enforcer"
LEFT_OUT = {"infrastructure failure", "unresolved, cause not identified"}


def tail_at_least(k, n, part, whole):
    """whole^n times the chance of k or more events in n, each with chance part / whole."""
    row = [1]  # row[i]: weight of i events so far
    for _ in range(n):
        row = [(row[i] * (whole - part) if i < len(row) else 0) + (row[i - 1] * part if i else 0) for i in range(len(row) + 1)]
    return sum(row[k:])


def below_ten_percent(k, n):
    """The upper one-sided 95% limit is below 10%: k or fewer events have a chance under 5% at 10%."""
    return n > 0 and 20 * (10**n - tail_at_least(k + 1, n, 1, 10)) < 10**n


def above_ten_percent(k, n):
    """The lower one-sided 95% limit is above 10%: k or more events have a chance under 5% at 10%."""
    return n > 0 and 20 * tail_at_least(k, n, 1, 10) < 10**n


def limits(k, n):
    """Both one-sided 95% limits, to a millionth, by a search over the true rate."""
    if n == 0:
        return None, None

    def search(true_at):
        low, high = 0, GRID
        while high - low > 1:
            middle = (low + high) // 2
            low, high = (middle, high) if true_at(middle / GRID) else (low, middle)
        return low / GRID

    def at_least(j, p):
        chances = [1.0] + [0.0] * n
        for _ in range(n):
            for i in range(n, 0, -1):
                chances[i] = chances[i] * (1 - p) + chances[i - 1] * p
            chances[0] *= 1 - p
        return sum(chances[j:])

    lower = 0.0 if k == 0 else search(lambda p: at_least(k, p) < 0.05)
    upper = 1.0 if k == n else search(lambda p: 1 - at_least(k + 1, p) > 0.05)
    return lower, upper


def fisher(covered_loads, covered, loads, total):
    """One-sided p: this many or more of the covered models load, given the totals."""
    most, least = min(covered, loads), max(0, covered + loads - total)
    weight, weights = Fraction(1), {}
    for x in range(most, least - 1, -1):
        weights[x] = weight
        if x > least:  # chance of x - 1 divided by the chance of x
            weight *= Fraction(x * (total - covered - loads + x), (covered - x + 1) * (loads - x + 1))
    return sum(w for x, w in weights.items() if x >= covered_loads) / sum(weights.values())


def calculate(rows, explained=()):
    """The registered result, and the one with loads stopped by our own limits as failed loads."""
    answer = one_result(rows, explained)
    again = []
    for row in rows:
        out = [p for p in ("p4", "p6") if row["status_" + p] in LEFT_OUT]
        only_limits = out and all(row["status_" + p] == "infrastructure failure" and row.get("own_limit_" + p) == "yes" for p in out)
        again.append({**row, **{"status_" + p: "failed load" for p in out}} if only_limits else row)
    second = one_result(again, explained)
    answer["second"] = {"put_back": sum(a is not b for a, b in zip(again, rows)), "primary": second["primary"],
                        "unprocessed": second["unprocessed"], "policies": second["policies"]}
    return answer


def one_result(rows, explained):
    """rows: {"group", "status_p4", "covered_p4", "status_p6", "covered_p6"}, covered as "yes" or "no"."""
    kept, unprocessed, left_out = [], [], []
    for row in rows:
        both = {row["status_p4"], row["status_p6"]}
        if both & LEFT_OUT:
            left_out.append(row)
        elif UNPROCESSED in both:
            unprocessed.append(row)
        elif both <= set(LOADS):
            kept.append(row)
        else:
            raise ValueError(f"{row['group']} has a status without a rule: {both}")
    answer = {}
    for policy in ("p4", "p6"):
        pairs = [(row["covered_" + policy] == "yes", LOADS[row["status_" + policy]]) for row in kept]
        wrong, n = sum(c != w for c, w in pairs), len(pairs)
        careful_wrong, careful_n = wrong + len(unprocessed), n + len(unprocessed)
        p = fisher(sum(c and w for c, w in pairs), sum(c for c, _ in pairs), sum(w for _, w in pairs), n) if n else None
        puzzling = policy == "p6" and any(
            LOADS[r["status_p4"]] and not LOADS[r["status_p6"]] and r["group"] not in explained for r in kept)
        if puzzling:
            verdict = "Inconclusive"
        elif above_ten_percent(wrong, n):
            verdict = "Not supported"
        elif below_ten_percent(wrong, n) and 20 * p < 1 and below_ten_percent(careful_wrong, careful_n):
            verdict = "Supported"
        else:
            verdict = "Inconclusive"
        lower, upper = limits(wrong, n)
        answer[policy.upper()] = {
            "table": {"covered_loads": pairs.count((True, True)), "covered_fails": pairs.count((True, False)),
                      "uncovered_loads": pairs.count((False, True)), "uncovered_fails": pairs.count((False, False))},
            "disagree": wrong, "n": n, "lower": lower, "upper": upper,
            "conservative_disagree": careful_wrong, "conservative_n": careful_n, "conservative_upper": limits(careful_wrong, careful_n)[1],
            "fisher_p": None if p is None else float(p), "registered_verdict": verdict,
        }
    return {"fixed": len(rows), "primary": len(kept), "unprocessed": len(unprocessed), "left_out": len(left_out), "policies": answer}


HIDDEN = ("fisher_p", "registered_verdict", "lower", "upper", "conservative_upper")
ALLOWED_NOTES = ("loads under P4 but not under P6", "no uncovered model")


def judgements(value, place="h3.json"):
    """Everything in an exploratory result that judges H3: a verdict, test, limit, share or note about
    one (Amendment 9, F). Counts, names and yes or no are fine."""
    if isinstance(value, dict):
        return [line for key, inner in value.items() for line in (
            [f"{place}, {key}: {inner!r}, although the result is exploratory"] if inner is not None and key in HIDDEN
            or key == "verdict" and inner != "Exploratory, no verdict" or key == "verdicts_differ" and inner
            or key == "notes" and any(not note.startswith(ALLOWED_NOTES) for note in inner)
            else judgements(inner, f"{place}, {key}"))]
    if isinstance(value, list):
        return [line for inner in value for line in judgements(inner, place)]
    return [f"{place}: the number {value} is not a count"] if isinstance(value, float) else []


def differences(mine, theirs, exploratory=False):
    """Every value that is not the same in h3.json. exploratory: as the settings say, not as h3.json says."""
    found = judgements(theirs) if exploratory else []
    if bool(theirs.get("exploratory")) != exploratory:
        found.append(f"h3.json says exploratory = {bool(theirs.get('exploratory'))}, the settings say {exploratory}")
    for name, value in (("fixed", theirs["fixed"]), ("primary", len(theirs["primary"])), ("unprocessed", len(theirs["unprocessed"])),
                        ("left_out", len(theirs["infrastructure"]) + len(theirs["unidentified"]))):
        if mine[name] != value:
            found.append(f"{name}: {mine[name]} here, {value} in h3.json")
    second = theirs["limits_as_failed"]
    for name in ("put_back", "primary", "unprocessed"):
        if mine["second"][name] != len(second[name]):
            found.append(f"second result, {name}: {mine['second'][name]} here, {len(second[name])} in h3.json")
    for title, ours, others in (("", mine, theirs), ("second result, ", mine["second"], second)):
        for policy, values in ours["policies"].items():
            for name, value in values.items():
                if exploratory and name in HIDDEN:
                    continue  # judgements() looks at them
                other = others["policies"][policy][name]
                same = abs(value - other) < 1e-6 if isinstance(value, float) and isinstance(other, (int, float)) else value == other
                if not same:
                    found.append(f"{title}{policy} {name}: {value} here, {other} in h3.json")
    return found


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    pilot = parser.parse_args(arguments).pilot
    with open(pilot / "results/exp3/h3_groups.csv", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    explained = set()
    if (pilot / "data/exp3_reviews.csv").exists():
        with open(pilot / "data/exp3_reviews.csv", newline="", encoding="utf-8") as handle:
            explained = {r["record"][3:] for r in csv.DictReader(handle) if r["question"] == "p6_failure_cause"}
    mine = calculate(rows, explained)
    theirs = json.loads((pilot / "results/exp3/h3.json").read_text(encoding="utf-8"))
    settings = pilot / "data/exp3/settings.json"
    status = json.loads(settings.read_text(encoding="utf-8"))["settings"].get("h3_status") if settings.exists() else None
    exploratory = (status or {}).get("value") == "exploratory"
    found = differences(mine, theirs, exploratory)
    for policy, values in mine["policies"].items():
        print(f"{policy}: {values['disagree']} of {values['n']} groups disagree, "
              + ("exploratory, no verdict" if exploratory else f"registered verdict: {values['registered_verdict']}"))
    print("\n".join(found) if found else "Both calculations agree.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
