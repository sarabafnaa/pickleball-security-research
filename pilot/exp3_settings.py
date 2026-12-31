#!/usr/bin/env python3
"""Experiment 3: the points that Round 8 left open, each as a setting.

A real run reads data/exp3/settings.json and stops until every point has a value, because
point 22 and the other rules must be settled before Experiment 3 begins. A value that Round 8
does not already contain also names an amendment in pilot/amendments.md that has a date and
an approval. No value below is in force because it is listed here.

  python3 exp3_settings.py              List the points, the values the scripts know, and their basis.
  python3 exp3_settings.py --template   Print a settings file in which nothing is decided.

With --test-data an open point stays open, except where the scripts could not run at all.
"""

import argparse
import json
import re
from pathlib import Path

from exp2_settings import FIRST_MATCH, ROUND_8, check_amendment
from repro import Stop

FILE = "data/exp3/settings.json"
BY_5 = "not in Round 8; Amendment 5"
BY_6 = "not in Round 8; Amendment 6"
BY_8 = "not in Round 8; Amendment 8, part E"
BY_9 = "not in Round 8; Amendment 9, part F"
SEPARATE = "changes how a verdict is given; needs a separate amendment of its own"
LIBRARY_ORDER = tuple(n for n in FIRST_MATCH if n in ("ultralytics", "yolov5", "flair", "pyannote"))

# name: (question, {value: (meaning, basis)}, value for test data)
SETTINGS = {
    "point_22": (
        "Which operations on a stand-in count as an invocation?",
        {"entered-only": ("Only those that enter the stand-in's own code. An operation that fails in Python before that is "
                          "another reason", BY_5)}, None),
    "time_limit_rule": (
        "What does a load count as that our own time limit stopped?",
        {"infrastructure": ("An infrastructure failure, like lack of memory. Retried after the limit was raised for that "
                            "model. H3 is shown a second time with such loads as failed",
                            BY_6)}, None),
    "limits": (
        "Who sets memory, processor, process, disk and time limits, and when?",
        {"before-first-load": ("One set in exp3_config.json, the same for every policy, fixed before the first real file is "
                               "loaded. Later only raised, for one model, in raised_limits", BY_6)},
        "before-first-load"),
    "inference_check": (
        "What is \"the same inference check\"?",
        {"pickleball-calls": ("The calls and inputs of PickleBall's loading scripts. It passes if no error is raised", BY_6)},
        "pickleball-calls"),
    "two_libraries": (
        "Which library tests a repository that belongs to two?",
        {"first-match": ("The first of " + ", ".join(LIBRARY_ORDER) + " with an eligible file", BY_6)}, None),
    "readings": (
        "Are readings 10 to 19 of exp3-notes.md confirmed?",
        {"as-listed": ("Yes, as listed", BY_6)}, "as-listed"),
    "security_policies": (
        "Which P4 and P6 is a malicious file tested against?",
        {"own-group-out": ("Built without the file's own publisher group. A publisher outside the dataset has none, so all groups are used",
                           BY_6)}, "own-group-out"),
    "fixed_refusals": (
        "Which category has a stop that the enforcer makes under every policy, such as INST or OBJ?",
        {"inconclusive": ("Inconclusive, with its own count, because the policy did not refuse anything", BY_6)}, None),
    "attack_effect": (
        "How is an attack effect recognised?",
        {"written-first": ("The expected effect is written down for each file before it is loaded", BY_6)}, "written-first"),
    "small_sample": (
        "May H3 be \"not supported\" with fewer than 29 groups?",
        {"registered-rule": ("Yes. The registered rule applies to every sample size", ROUND_8),
         "inconclusive-below-29": ("No. H3 is then inconclusive, and the registered verdict is shown beside it", SEPARATE)},
        "registered-rule"),
    "open_pairs": (
        "Which publisher groups are used if nobody decided a pair of repositories?",
        {"none": ("There is no such pair. The scripts stop if Experiment 2 reports one", ROUND_8),
         "all-linked": ("Those with every open pair linked", BY_8),
         "most-links": ("Link rule 4 was not carried out. Those with every pair on its full list linked", BY_9)}, "none"),
    "h3_status": (
        "Is H3 tested as registered?",
        {"registered": ("Yes", ROUND_8),
         "exploratory": ("No. It is reported as exploratory, without a verdict", BY_9)}, "registered"),
}


def test_values(**changes):
    return {**{name: entry[2] for name, entry in SETTINGS.items()}, **changes}


def load(pilot, approved):
    path = Path(pilot) / FILE
    if not path.exists():
        if approved:
            raise Stop(f"{FILE} does not exist. These points must be decided first:\n" + "\n".join(
                f"  {name}: {entry[0]}" for name, entry in SETTINGS.items()))
        return test_values()
    stored = json.loads(path.read_text(encoding="utf-8"))
    if (stored["status"] == "final") != approved:
        raise Stop(f"{FILE} is " + ("not final" if approved else "for a real run, not for test data"))
    unknown = sorted(set(stored["settings"]) - set(SETTINGS))
    if unknown:
        raise Stop(f"Unknown setting: {unknown[0]}")
    values, open_points = test_values(), []
    for name, (question, options, _) in SETTINGS.items():
        entry = stored["settings"].get(name) or {}
        value = entry.get("value")
        if value is None:
            if approved:
                open_points.append(f"  {name}: {question}")
            continue
        if value not in options:
            raise Stop(f"{name} cannot be {value!r}. Known values: {', '.join(options)}")
        if approved and options[value][1] != ROUND_8:
            number = entry.get("amendment")
            if not isinstance(number, int):
                raise Stop(f"{name} = {value} is not in Round 8 and names no amendment")
            amendments = Path(pilot) / "amendments.md"
            text = amendments.read_text(encoding="utf-8") if amendments.exists() else ""
            check_amendment(text, number)
            if name == "point_22" and not re.search(rf"^## Amendment {number}\b.*point 22", text, re.I | re.M):
                raise Stop(f"Amendment {number} does not name point 22 in its title")
        values[name] = value
    if (values["open_pairs"] == "most-links") != (values["h3_status"] == "exploratory"):
        raise Stop("open_pairs = most-links and h3_status = exploratory belong together (Amendment 9, F)")
    if open_points:
        raise Stop("These points must be decided first. Nothing was read or loaded.\n" + "\n".join(open_points))
    return values


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--template", action="store_true")
    if parser.parse_args(arguments).template:
        print(json.dumps({"status": "final", "settings": {n: {"value": None, "amendment": None} for n in SETTINGS}}, indent=2))
        return
    for name, (question, options, _) in SETTINGS.items():
        print(f"{name}: {question}")
        for value, (meaning, basis) in options.items():
            print(f"  - {value}: {meaning} [{'in Round 8' if basis == ROUND_8 else basis}]")


if __name__ == "__main__":
    main()
