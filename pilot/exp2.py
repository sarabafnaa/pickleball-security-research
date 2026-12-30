#!/usr/bin/env python3
"""Experiment 2: what static analysis adds to the core plus learned permissions.

Section numbers refer to the preregistration (Round 8). Needs Python 3.9 or
later and the scripts beside this file, nothing else. It never loads a model and never uses the network.

  prepare   Check the new traces, apply exclusions, write links, groups and the data
            gate. Computes no coverage.
  run       Rebuild the prepared files, stop if any differs, then compute coverage of
            P1 to P6 and C1, the rescue rate and the Experiment 2 decision.

Every command needs --test-data (made-up data, marked as a test) or --approved-run.

Where Round 8 has no rule, this script does not add one. Each open point is a setting in
exp2_settings.py, and a real run stops until all of them are decided.
"""

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import product
from pathlib import Path
from statistics import median

import exp1
import exp2_settings as rules
import exp2_trace
from exp1 import (
    CAUSES, INTERVAL_MIN_GROUPS, MIN_GROUPS, MIN_REPOSITORIES, PRIMARY, SECONDARY, SETTINGS_CASE, UNRESOLVED,
    mean, percent, points,
)
from exp2_policies import read_policy
from repro import (
    Stop, check_committed, csv_bytes, data_files, environment, json_bytes, sha256, update_manifest, write_outputs,
)

# ---- Fixed by the preregistration, section 8 --------------------------------------

GATE_LIBRARIES = 3  # T4
HELPS_RESCUE, HELPS_LIBRARIES, HELPS_GROUPS = Fraction(10, 100), 2, 2  # T5
LITTLE_RESCUE, LITTLE_P4_COVERAGE = Fraction(2, 100), Fraction(95, 100)  # T6
LITTLE_GROUPS = 60  # T7
NARROW_SHARE = Fraction(80, 100)
CONFIDENCE = 0.95

HELPS = "static analysis helps"
LITTLE = "static analysis adds little"
NO_BENEFIT = "no benefit observed"
INCONCLUSIVE = "inconclusive"
NO_DECISION = "no Experiment 2 decision"

# Test case -> name in PickleBall's manifest. None: no entry exists, and section 6
# requires an amendment before one is added (setting settings_policy). The last three
# libraries can hold data only if the setting libraries is not original-four.
STATIC_NAME = {
    "flair": "flair", "pyannote": "pyannote", "yolov5": "yolov5", "ultralytics": "yolov11", SETTINGS_CASE: None,
    "fastai": "fastai", "setfit": "setfit", "xtts": "xtts",
}
CASES = tuple(STATIC_NAME)
POLICIES = ("P1", "P2", "P3", "P4", "P5", "P6", "C1")
MAIN, CORE59, TWO_SOURCES, PAIRS_LINKED = exp1.MAIN, exp1.CORE59, exp1.TWO_SOURCES, exp1.PAIRS_LINKED
# Used only with the settings of the same purpose.
SUSPICIOUS_IN = "suspected malicious repositories included (exploratory)"
SEEN_OUT = "without repositories of Experiment 1 (exploratory)"
NO_SETFIT = "without SetFit"
KINDS = ("global", "invocation")


def static_names(settings):
    if settings["settings_policy"] == "none":
        return STATIC_NAME
    return {**STATIC_NAME, SETTINGS_CASE: SETTINGS_CASE}


# ---- Permissions: pairs of (kind, name), because a policy has two lists ------------


def pairs(global_names, invocation_names):
    return frozenset({("global", n) for n in global_names} | {("invocation", n) for n in invocation_names})


def load_policy(path):
    lists = read_policy(path.read_bytes())
    return pairs(lists["globals"], lists["reduces"])


def merged(policy):
    """Section 7: permission count with builtin spellings merged."""
    return {(kind, name) for kind in KINDS for name in exp1.merge_builtin_spellings({n for k, n in policy if k == kind})}


def builds_code(name):
    """Not adopted, for test data only: names that can build functions from code stored in a file."""
    return name.startswith("cloudpickle.") or name == "types.CodeType"


def kind_count(policy, kind):
    return sum(k == kind for k, _ in policy)


def check_same_files(traces, snapshot):
    """A traced file and the snapshot must agree on SHA-256 if both are of the same revision."""
    for t in traces:
        record = snapshot.get(t["repository"], {})
        if record.get("revision") != t["revision"]:
            continue
        for file in record["files"]:
            if file["path"] == t["file"] and None not in (file["sha256"], t["sha256"]) and file["sha256"] != t["sha256"]:
                raise Stop(f"{t['repository']}/{t['file']}: the traced file is not the one in the Hugging Face snapshot")


# ---- Section 3 and 4: the dataset --------------------------------------------------

UNTRACEABLE = "a file of this repository cannot be fully traced"
UNREACHABLE = "not available at the revision recorded in Experiment 1"
GONE = "not available at the revision recorded with the listing"


def bare(files):
    """File names without folders, as the link rules and eligibility rules use them."""
    return {exp1.bare_name(f): p for f, p in files.items()}


def select(listing, traces, settings=None, collected=()):
    """Return ({case: {repository: {file: permissions}}}, exclusions, incomplete files).

    A file that is listed but has no complete trace makes the data incomplete. It is
    reported, and section 8 then allows no decision. It is never dropped silently."""
    settings, by_file = settings or rules.test_values(), {}
    for t in traces:
        key = (t["repository"], t["file"])
        if key in by_file:
            raise Stop(f"Traced twice: {key}")
        by_file[key] = t
    names = Counter((r["repository"].lower(), bool(r.get("settings_case"))) for r in listing)
    twice = sorted(n for (n, _), count in names.items() if count > 1)
    if twice:
        raise Stop(f"Listed twice: {twice[0]}")
    selected, exclusions, incomplete = {case: {} for case in CASES}, [], []
    used, gone = set(), set()
    for r in sorted(listing, key=lambda r: r["repository"].lower()):
        repository, files = r["repository"], r["files"]
        cases = rules.cases_of(r, settings, collected)
        if not cases:
            exclusions.append((repository, "", "", "matches no test case"))
        for case in cases:
            kept = {}
            for file in sorted(files):
                name = exp1.bare_name(file)
                if case != SETTINGS_CASE and (
                    name == "training_args.bin" or exp1.TRAINING_STATE_FILE.fullmatch(name)
                ):
                    exclusions.append((repository, case, file, "training-state or settings file"))
                    continue
                if not rules.is_eligible(case, name):
                    continue
                trace = by_file.get((repository, file))
                if trace is None:
                    trace = {"globals": [], "invocations": [], "complete": False, "problems": ["never traced"]}
                elif trace["revision"] != r["revision"]:
                    raise Stop(f"{repository}: {file} was traced at another revision than the one listed")
                used.add((repository, file))
                if r.get("settings_case") and trace["problems"][:1] == ["file not available"]:
                    exclusions.append((repository, case, file, UNREACHABLE))
                    continue
                if trace["problems"][:1] == ["file not available"] and settings["incomplete_traces"] == "exclude-repository":
                    gone.add(repository)
                    continue
                if not trace["complete"]:
                    incomplete.append((repository, case, file, "; ".join(trace["problems"])))
                if trace["globals"]:
                    kept[file] = pairs(trace["globals"], trace["invocations"])
                else:
                    exclusions.append((repository, case, file, "empty import list"))
            if kept:
                selected[case][repository] = kept
            else:
                exclusions.append((repository, case, "", "matching repository with no eligible file"))
    unlisted = set(by_file) - used - {(r["repository"], f) for r in listing for f in r["files"]}
    if unlisted:
        raise Stop(f"Traces of files that are not in the listing, such as {min(unlisted)}")
    if settings["incomplete_traces"] == "exclude-repository":
        for repository in gone:
            for case in CASES:
                if case != SETTINGS_CASE:
                    selected[case].pop(repository, None)
            exclusions = [e for e in exclusions if e[0] != repository or e[1] == SETTINGS_CASE] + [(repository, "", "", GONE)]
            incomplete = [i for i in incomplete if i[0] != repository]
        for repository in {i[0] for i in incomplete}:
            for case in CASES:
                if selected[case].pop(repository, None) or any(i[:2] == (repository, case) for i in incomplete):
                    exclusions.append((repository, case, "", UNTRACEABLE))
    return selected, sorted(set(exclusions)), sorted(set(incomplete))


def gate(selected, groups):
    """Section 8, T4, from sizes only: {library: (repositories, groups, qualifies)}."""
    sizes = {}
    for case in CASES:
        if case != SETTINGS_CASE and selected[case]:
            count, own = len(selected[case]), len({groups[case][r] for r in selected[case]})
            sizes[case] = (count, own, qualifies(count, own))
    return sizes


def next_reserve(data, settings, collected):
    """Not adopted, for test data only: the next library to collect, or None."""
    if settings["libraries"] == "original-four" or sum(fits for *_, fits in data["sizes"].values()) >= GATE_LIBRARIES:
        return None
    return next((r for r in rules.RESERVES if r not in collected), None)


def qualifies(repositories, groups):
    return groups >= MIN_GROUPS and repositories >= MIN_REPOSITORIES


def set_aside(selected):
    """Repositories in which a trace shows a suspicious call: {repository: calls}."""
    found = defaultdict(set)
    for repositories in selected.values():
        for repository, files in repositories.items():
            calls = rules.suspicious_calls({n for k, n in exp1.requested(files) if k == "invocation"})
            if calls:
                found[repository].update(calls)
    return {r: sorted(calls) for r, calls in found.items()}


def reused_decisions(stored, selected, snapshot):
    """Statements of Experiment 1 about the same two repositories with the same wording."""
    result = []
    for row in stored:
        a, b, record = row["repository_a"], row["repository_b"], snapshot.get(row["repository_a"], {})
        evidence = " ".join(row["evidence"].split())
        present = {"card": evidence in record.get("card_text", ""), "name": evidence in a,
                   "base_model": evidence in exp1.base_models(record)}
        if {a, b} <= set(selected.get(row["test_case"], {})) and present.get(row["source"]):
            result.append(row)
    return result


def statement(row):
    return tuple(row[c] for c in exp1.CANDIDATE_HEADER)


def check_raters(decisions, raters):
    """AI ratings never take the place of the two people. There is no setting that allows it."""
    if decisions and (raters != "two-people" or exp1.rated_by_ai(decisions)):
        raise Stop("data/exp2/rule4_decisions.csv holds AI ratings. New statements are decided by two people")


def with_traced_hashes(snapshot, traces):
    """Link rule 1 compares file hashes. A traced file has one even if Hugging Face listed none, if the
    repository changed between listing and snapshot, or if its record could not be read."""
    result = {name: dict(record) for name, record in snapshot.items()}
    for t in traces:
        if t["sha256"]:
            record = result.setdefault(t["repository"], {})
            record["files"] = [*record.get("files", ()), {"path": t["file"], "size": None, "sha256": t["sha256"]}]
    return result


def prepared_files(listing, traces, snapshot, decisions, settings=None, collected=(), stored=(), rated_before=()):
    """Everything fixed before coverage. Reuses the link and group rules of Experiment 1.

    stored: the decisions of Experiment 1, used only with rule4_reuse = reuse-stored.
    Links and groups are built before suspicious repositories are set aside, so a link
    through such a repository still holds the others together."""
    settings = settings or rules.test_values()
    everything, exclusions, incomplete = select(listing, traces, settings, collected)
    check_raters(decisions, settings["rule4_raters"])
    suspicious = set_aside(everything) if settings["suspicious_files"] == "set-aside" else {}
    selected = {case: {r: f for r, f in own.items() if r not in suspicious} for case, own in everything.items()}
    untraceable = []
    if settings["incomplete_traces"] == "exclude-repository":
        untraceable, incomplete = incomplete, []
    candidates, links, hashed = [], [], with_traced_hashes(snapshot, traces)
    for case in CASES:
        names = {r: bare(f) for r, f in everything[case].items()}
        candidates += exp1.rule4_candidates(case, names, snapshot)
        links += [link for link in exp1.automatic_links(case, names, hashed)
                  if not (link[3] == "2" and link[4] in rules.EXTRA_GENERIC.get(case, ()))]
    reused = reused_decisions(stored, everything, snapshot) if settings["rule4_reuse"] == "reuse-stored" else []
    known = {statement(row) for row in reused}
    if any(statement(row) in known for row in decisions or []):
        raise Stop("rule4_decisions.csv decides a statement again that Experiment 1 already decided")
    open_candidates = [c for c in candidates if tuple(c) not in known]
    details = {(t["repository"], t["file"]): t for t in traces}
    lines = []
    for case in CASES:
        for repository, files in everything[case].items():
            for file, wanted in sorted(files.items()):
                t = details[repository, file]
                lines.append(json.dumps({
                    "test_case": case, "repository": repository, "revision": t["revision"], "file": file,
                    "sha256": t["sha256"], "complete": t["complete"],
                    "globals": sorted(n for k, n in wanted if k == "global"),
                    "invocations": sorted(n for k, n in wanted if k == "invocation"),
                    "opcodes_enforcer_refuses": t.get("opcodes_enforcer_refuses", []),
                }) + "\n")
    files = {
        "data/exp2/clean_traces.jsonl": "".join(lines).encode("utf-8"),
        "data/exp2/exclusions.csv": csv_bytes(("repository", "test_case", "file", "reason"), exclusions),
        "data/exp2/incomplete_traces.csv": csv_bytes(("repository", "test_case", "file", "problem"), incomplete),
        "data/exp2/rule4_candidates.csv": csv_bytes(exp1.CANDIDATE_HEADER, open_candidates),
        # For the labelling packages: the repositories whose names and cards are read.
        "data/exp2/rule4_repositories.json": json_bytes(
            [[case, r] for case in sorted(everything) if case != exp1.SETTINGS_CASE for r in sorted(everything[case])]),
        # Pairs that AI rated in Experiment 1. Names only, never a rating. The author does not decide them.
        "data/exp2/rule4_rated_before.json": json_bytes(sorted(
            {tuple(sorted(pair)) for pair in rated_before if all(any(r in own for own in everything.values()) for r in pair)})),
    }
    if settings["incomplete_traces"] == "exclude-repository":
        files["data/exp2/untraceable.csv"] = csv_bytes(("repository", "test_case", "file", "problem"), untraceable)
    if settings["suspicious_files"] == "set-aside":
        files["data/exp2/suspicious.csv"] = csv_bytes(
            ("repository", "calls_found"), [(r, "; ".join(calls)) for r, calls in sorted(suspicious.items())])
    decided = [*(decisions or []), *reused]
    data = {"selected": selected, "everything": everything, "candidates": open_candidates, "decisions": decided,
            "incomplete": incomplete, "untraceable": untraceable, "suspicious": suspicious,
            "reused": sorted({(row["test_case"], *sorted((row["repository_a"], row["repository_b"]))) for row in reused}),
            "cards_unread": sorted({r for own in everything.values() for r in own if snapshot.get(r, {}).get("status") == "ok"
                                    and str(snapshot[r].get("card_status") or "").startswith("unavailable")}),
            "gone": sorted({e[0] for e in exclusions if e[3] == GONE}),
            "unreachable": sorted({e[0] for e in exclusions if e[3] == UNREACHABLE})}
    if decisions is None and open_candidates:
        return files, data
    links = sorted(set(links + exp1.rule4_links(decided, candidates, everything, snapshot)))
    groups, table = {}, []
    for case in CASES:
        own = [link for link in links if link[0] == case]
        groups[case] = exp1.build_groups(everything[case], own)
        for r, group in sorted(groups[case].items(), key=lambda item: item[0].lower()):
            reasons = sorted({
                f"rule {rule}: {a} = {b}" for _, a, b, rule, _ in own
                if groups[case][a] == group and exp1.publisher(a) != exp1.publisher(b)
            })
            table.append((case, r, exp1.publisher(r), group, "; ".join(reasons)))
    sizes = gate(selected, groups)
    files["data/exp2/links.csv"] = csv_bytes(
        ("test_case", "repository_a", "repository_b", "rule", "evidence"), links)
    files["data/exp2/groups.csv"] = csv_bytes(
        ("test_case", "repository", "publisher", "group", "merge_reason"), table)
    files["data/exp2/data_gate.csv"] = csv_bytes(
        ("library", "repositories", "publisher_groups", "qualifies", "groups_short_of_5", "repositories_short_of_10",
         "groups_short_of_60"),
        [(c, r, g, "yes" if q else "no", max(0, MIN_GROUPS - g), max(0, MIN_REPOSITORIES - r),
          max(0, LITTLE_GROUPS - g)) for c, (r, g, q) in sizes.items()])
    data.update(links=links, groups=groups, sizes=sizes)
    return files, data


# ---- Section 6: policies for one fold -----------------------------------------------


def fold_policies(core, static, training, groups, minimum=1):
    """P1 to P6 and C1 for one fold. `static` holds the analyzer output as generated:
    {"P2", "P3", "P5": pairs or None if missing, "C1": class names or None}."""
    p4 = frozenset(exp1.learn(core, training, minimum, groups))
    p5 = None if static.get("P5") is None else core | static["P5"]
    classes = static.get("C1")
    return {
        "P1": core, "P2": static.get("P2"), "P3": static.get("P3"), "P4": p4, "P5": p5,
        "P6": None if p5 is None else p4 | p5,
        "C1": None if classes is None else p4 | pairs(classes, classes),
    }


def score_split(repositories, groups, links, core, static, split, minimum=1):
    """{fold: {policy: {"scores": {repository: ...}, sizes} or None if missing}}."""
    key = groups.get if split == PRIMARY else (lambda r: r)
    folds = defaultdict(list)
    for repository in sorted(repositories, key=str.lower):
        folds[key(repository)].append(repository)
    if split == PRIMARY and len(folds) < 2:
        return {}
    results = {}
    for fold, held_out in folds.items():
        training = {r: f for r, f in repositories.items() if r not in held_out}
        exp1.check_no_leak(held_out, training, links, split)
        policies = fold_policies(core, static, training, groups, minimum)
        results[fold] = {}
        for name, policy in policies.items():
            if policy is None:
                results[fold][name] = None
                continue
            scores = {}
            for r in held_out:
                wanted = exp1.requested(repositories[r])
                scores[r] = {
                    "covered": all(f <= policy for f in repositories[r].values()),
                    "recall": Fraction(len(wanted & policy), len(wanted)),
                    "found": len(wanted & policy), "wanted": len(wanted), "missing": sorted(wanted - policy),
                    "files": {p: [n for n, f in repositories[r].items() if p in f] for p in wanted - policy},
                }
            size = merged(policy)
            results[fold][name] = {
                "scores": scores,
                "globals": kind_count(policy, "global"), "invocations": kind_count(policy, "invocation"),
                "builds_code": {kind: kind_count({p for p in policy if builds_code(p[1])}, kind) for kind in KINDS},
                "globals_merged": kind_count(size, "global"), "invocations_merged": kind_count(size, "invocation"),
            }
        if policies["P6"] is not None:
            cost = policies["P6"] - policies["P4"]
            results[fold]["P6"]["cost"] = {kind: kind_count(cost, kind) for kind in KINDS}
    return results


# ---- Section 7: metrics ---------------------------------------------------------------


def upper_limit(events, total):
    """One-sided 95% exact binomial (Clopper-Pearson) upper limit."""
    if events >= total:
        return 1.0

    def at_most(p):
        return math.fsum(math.comb(total, i) * p**i * (1 - p) ** (total - i) for i in range(events + 1))

    low, high = events / total, 1.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if at_most(middle) > 1 - CONFIDENCE else (low, middle)
    return high


def newly(split_result, better, base):
    """Repositories covered by one policy and not by the other, under one split."""
    return [
        r for fold in split_result.values() for r, s in fold[better]["scores"].items()
        if s["covered"] and not fold[base]["scores"][r]["covered"]
    ]


def analyse(repositories, groups, links, core, static, minimum=1):
    splits = {s: score_split(repositories, groups, links, core, static, s, minimum) for s in (PRIMARY, SECONDARY)}
    result = {"splits": splits, "repositories": len(repositories), "groups": len(set(groups.values())),
              "available": [], "coverage": {}, "recall": {}, "optimistic": {}, "intervals": {}, "metrics": {}}
    first = next(iter(splits[SECONDARY].values()))
    result["available"] = [p for p in POLICIES if first[p] is not None]
    for p in result["available"]:
        result["optimistic"][p] = mean(exp1.group_means(splits[SECONDARY], groups, p, "covered").values())
    if not splits[PRIMARY]:
        return result
    per_group = {p: exp1.group_means(splits[PRIMARY], groups, p, "covered") for p in result["available"]}
    result["per_group"] = per_group
    result["coverage"] = {p: mean(v.values()) for p, v in per_group.items()}
    result["recall"] = {
        p: mean(exp1.group_means(splits[PRIMARY], groups, p, "recall").values()) for p in result["available"]}
    p4 = per_group["P4"]
    result["metrics"]["headroom"] = 1 - result["coverage"]["P4"]
    uncovered = [r for fold in splits[PRIMARY].values()
                 for r, s in fold["P4"]["scores"].items() if not s["covered"]]
    result["uncovered_groups"] = len({groups[r] for r in uncovered})
    result["uncovered"] = len(uncovered)
    curves = {p: per_group[p] for p in result["available"]}
    for name, better, base in (("rescue", "P6", "P4"), ("learned_only", "P6", "P5"), ("c1_rescue", "C1", "P4")):
        if better in per_group and base in per_group:
            gain = {g: per_group[better][g] - per_group[base][g] for g in p4}
            result["metrics"][name] = mean(gain.values())
            curves[name] = gain
            won = newly(splits[PRIMARY], better, base)
            result[name] = {"repositories": sorted(won), "groups": sorted({groups[r] for r in won})}
    if result["groups"] >= INTERVAL_MIN_GROUPS:
        result["intervals"] = exp1.intervals(curves)
    return result


# ---- Section 8: the decision ------------------------------------------------------------


EXPLORATORY = " (exploratory, because AI ratings from Experiment 1 were used again)"


def library_facts(result):
    """What the decision needs from one library. rescue is None if P5 is missing."""
    return {
        "repositories": result["repositories"], "groups": result["groups"],
        "p4": result["coverage"].get("P4"), "rescue": result["metrics"].get("rescue"),
        "rescued_groups": len(result["rescue"]["groups"]) if "rescue" in result else None,
        "uncovered_groups": result.get("uncovered_groups"),
    }


def helps_rule(rescue, rescued_groups):
    return rescue >= HELPS_RESCUE and rescued_groups >= HELPS_GROUPS


def label(outcomes, enough_groups):
    """T5, then T6 and T7. outcomes: (meets T5, meets T6) for each qualifying library."""
    if sum(helps for helps, _ in outcomes) >= HELPS_LIBRARIES:
        return HELPS
    if all(little for _, little in outcomes):
        return LITTLE if enough_groups else NO_BENEFIT
    return INCONCLUSIVE


def possible_outcomes(facts, missing_rule="withhold-decision"):
    """(meets T5, meets T6) for one library. Without P5 the rescue rate is unknown, so
    every outcome that P4 coverage leaves open is returned. Rescue cannot be below 0 or
    above the headroom, and only groups with an uncovered repository can be rescued."""
    high_p4 = facts["p4"] >= LITTLE_P4_COVERAGE
    if facts["rescue"] is None and missing_rule == "rule-out-little":
        return {(False, False)}
    if facts["rescue"] is not None:
        return {(helps_rule(facts["rescue"], facts["rescued_groups"]), facts["rescue"] <= LITTLE_RESCUE and high_p4)}
    headroom = 1 - facts["p4"]
    outcomes = {(False, high_p4)}
    if headroom > LITTLE_RESCUE:
        outcomes.add((False, False))
    if helps_rule(headroom, facts["uncovered_groups"]):
        outcomes.add((True, False))
    return outcomes


def decide(libraries, complete=True, missing_rule="withhold-decision"):
    """The Experiment 2 decision for {model library: facts}, in the order of section 8.

    Returns the label, the reason and the qualifying libraries. If a static policy is
    missing, a label is given only when it is the same for every rescue rate the missing
    policy could have had. Round 8 has no other rule for that case.
    With missing_rule = rule-out-little, such a library meets neither T5 nor T6."""
    if SETTINGS_CASE in libraries:
        raise Stop("The Transformers settings case never counts towards a decision")
    qualifying = {n: f for n, f in libraries.items() if qualifies(f["repositories"], f["groups"])}
    base = {"qualifying": sorted(qualifying), "possible": []}
    if len(qualifying) < GATE_LIBRARIES:
        return {**base, "gate": False, "label": NO_DECISION,
                "reason": f"The data gate is not passed: {len(qualifying)} qualifying model libraries,"
                          f" {GATE_LIBRARIES} needed. Results are descriptive."}
    if not complete:
        return {**base, "gate": True, "label": NO_DECISION,
                "reason": "Some eligible files have no complete trace. Section 8 applies the thresholds only to"
                          " complete traces, so these results are preliminary."}
    enough = all(f["groups"] >= LITTLE_GROUPS for f in qualifying.values())
    labels = sorted({label(c, enough) for c in product(*(possible_outcomes(f, missing_rule) for f in qualifying.values()))})
    unknown = sorted(n for n, f in qualifying.items() if f["rescue"] is None)
    if len(labels) > 1:
        return {**base, "gate": True, "label": NO_DECISION, "possible": labels,
                "reason": f"The static policy is missing for {', '.join(unknown)}. The outcome depends on it, and"
                          " Round 8 does not say how a missing policy enters the decision."}
    reason = "All rules of section 8 were applied in order."
    if unknown and missing_rule == "rule-out-little":
        reason += (f" The static policy is missing for {', '.join(unknown)}, which prevented rule T6"
                   " (“adds little”) from being assessed.")
    elif unknown:
        reason = f"The static policy is missing for {', '.join(unknown)}, but no possible rescue rate changes the outcome."
    return {**base, "gate": True, "label": labels[0], "reason": reason}


# ---- "Too narrow" and the cause labels ----------------------------------------------------

LABEL_KEY = ("test_case", "repository", "list", "permission")


def missing_pairs(result, policy):
    """{(repository, kind, name): files} for one policy under publisher hold-out."""
    return {
        (r, *p): s["files"][p] for fold in result["splits"][PRIMARY].values() if fold[policy]
        for r, s in fold[policy]["scores"].items() for p in s["missing"]
    }


def match_labels(rows, wanted):
    labels = {}
    for row in rows:
        key, causes = tuple(row[k] for k in LABEL_KEY), tuple(row[k] for k in exp1.LABELS)
        if key in labels:
            raise Stop(f"Labelled twice: {key}")
        if not set(causes) <= set(CAUSES):
            raise Stop(f"Unknown or empty cause for {key}: {causes}")
        if causes[0] == causes[1] != causes[2]:
            raise Stop(f"The agreed cause for {key} contradicts both labellers")
        labels[key] = causes
    if set(labels) != set(wanted):
        raise Stop("cause_labels.csv does not match the permissions that P4 misses")
    return labels


def too_narrow(missing, labels, qualifying):
    """The 80% rule under each reading that Round 8 leaves open: whose missing
    permissions (P4 or P6), pooled or per library, and whether a name missing from both
    lists is one pair or two. Returns (verdict, table)."""
    table = []
    for policy, by_case in missing.items():
        scopes = [("all qualifying libraries", qualifying)] + [(c, [c]) for c in qualifying]
        for scope, cases in scopes:
            for unit in ("name and list", "name"):
                causes = defaultdict(set)
                for case in cases:
                    for repository, kind, name in by_case.get(case, {}):
                        key = (case, repository, name) + ((kind,) if unit != "name" else ())
                        causes[key].add(labels[case, repository, kind, name][2])
                if not causes:
                    continue
                count = Counter(next(iter(c)) if len(c) == 1 else "different causes" for c in causes.values())
                top, number = max(((c, count[c]) for c in CAUSES), key=lambda item: item[1])
                table.append((policy, scope, unit, len(causes), top, number,
                              Fraction(number, len(causes)) >= NARROW_SHARE))
    if not table:
        return "not applicable: no permission is missing", table
    met = {row[-1] for row in table}
    if met == {True}:
        return "met under every reading", table
    return ("not met under any reading" if met == {False} else
            "depends on a reading that Round 8 leaves open"), table


# ---- Output ----------------------------------------------------------------------------------


def number(value):
    return "" if value is None else f"{float(value):.6f}"


def interval_text(result, name, show):
    if name not in result["intervals"]:
        return ""
    low, high = result["intervals"][name]
    return f" (95% interval {show(low)} to {show(high)}{exp1.zero_width_note(low, high)})"


def subset_coverage(result, groups, members):
    """Coverage of some repositories only, with the policies of the main analysis.
    P6 is None if its static policy is missing."""
    values, count = {"P6": None}, None
    for p in [p for p in ("P4", "P6") if p in result["available"]]:
        by_group = defaultdict(list)
        for fold in result["splits"][PRIMARY].values():
            for r, s in fold[p]["scores"].items():
                if r.lower() in members:
                    by_group[groups[r]].append(Fraction(s["covered"]))
        if not by_group:
            return None
        values[p] = mean(mean(v) for v in by_group.values())
        count = (len(by_group), sum(map(len, by_group.values())))
    return {**values, "groups": count[0], "repositories": count[1]}


def result_files(data, policies, generation, seen_in_exp1, test_data, label_rows=None, settings=None):
    """policies: {"core", "core59", "static": {case: {...}}, "static59": {case: {...}}}."""
    settings = settings or rules.test_values()
    analyses, folds, counts, library_rows = {}, [], [], []
    for case in CASES:
        repositories, groups, wide = data["selected"][case], data["groups"][case], data["everything"][case]
        if not wide:
            continue
        links = [link for link in data["links"] if link[0] == case]
        static = policies["static"].get(case, {})
        runs = [
            (MAIN, policies["core"], static, 1, links, groups),
            (CORE59, policies["core59"], policies["static59"].get(case, {}), 1, links, groups),
            (TWO_SOURCES, policies["core"], static, 2, links, groups),
        ]
        doubtful = [(c, a, b, "4", UNRESOLVED)
                    for c, a, b, _ in exp1.unresolved_pairs(data["decisions"], links, data["groups"]) if c == case]
        if doubtful:
            wider = links + doubtful
            runs.append((PAIRS_LINKED, policies["core"], static, 1, wider, exp1.build_groups(wide, wider)))
        runs = [(*run, repositories) for run in runs]
        if len(wide) > len(repositories):
            runs.append((SUSPICIOUS_IN, policies["core"], static, 1, links, groups, wide))
        if settings["seen_before"] == "decide-twice":
            runs.append((SEEN_OUT, policies["core"], static, 1, links, groups,
                         {r: f for r, f in repositories.items() if r.lower() not in seen_in_exp1}))
        for analysis, core, own_static, minimum, own_links, own_groups, members in runs:
            if not members:
                continue
            result = analyse(members, {r: own_groups[r] for r in members}, own_links, core, own_static, minimum)
            analyses[case, analysis] = result
            for split, by_fold in result["splits"].items():
                for fold, entries in by_fold.items():
                    for policy, entry in entries.items():
                        if entry is None:
                            folds.append((case, split, fold, policy, analysis, "", "", "", "policy missing"))
                            continue
                        scores = entry["scores"].values()
                        folds.append((case, split, fold, policy, analysis, len(scores),
                                      sum(s["covered"] for s in scores), number(mean(s["recall"] for s in scores)), ""))
                        if split == PRIMARY:
                            cost = entry.get("cost", {})
                            counts.append((
                                case, fold, policy, analysis, entry["globals"], entry["invocations"],
                                entry["globals_merged"], entry["invocations_merged"],
                                cost.get("global", ""), cost.get("invocation", ""),
                                entry["builds_code"]["global"], entry["builds_code"]["invocation"]))
            if result["splits"][PRIMARY]:
                rescue = result.get("rescue")
                library_rows.append((
                    case, analysis, result["repositories"], result["groups"],
                    *(number(result["coverage"].get(p)) for p in POLICIES),
                    number(result["metrics"].get("rescue")),
                    len(rescue["repositories"]) if rescue else "", len(rescue["groups"]) if rescue else "",
                    number(upper_limit(len(rescue["groups"]), result["groups"])) if rescue else "",
                    number(result["metrics"].get("learned_only")), number(result["metrics"].get("c1_rescue"))))

    main = {case: r for (case, analysis), r in analyses.items() if analysis == MAIN}
    complete = not data["incomplete"]

    def decision_for(analysis, without=(SETTINGS_CASE,)):
        """Sensitivity checks replace the libraries they apply to; the rule is the same."""
        chosen = {c: analyses.get((c, analysis), None if analysis == SEEN_OUT else main.get(c)) for c in CASES}
        return decide({c: library_facts(r) for c, r in chosen.items() if r and c not in without}, complete,
                      settings["missing_policy"])

    decision = decision_for(MAIN)
    others = {a: decision_for(a) for a in (CORE59, TWO_SOURCES, PAIRS_LINKED, SUSPICIOUS_IN)
              if any(k[1] == a for k in analyses)}
    if settings["seen_before"] == "decide-twice":
        others[SEEN_OUT] = decision_for(SEEN_OUT)
    if settings["libraries"] == "expanded-with-setfit":
        others[NO_SETFIT] = decision_for(MAIN, (SETTINGS_CASE, "setfit"))
    exploratory = bool(data["reused"])
    if exploratory:
        for d in (decision, *others.values()):
            d["label"] += EXPLORATORY
            d["possible"] = [p + EXPLORATORY for p in d["possible"]]
    together = [f"{a}: {others[a]['label']}" for a in (SEEN_OUT, NO_SETFIT)
                if a in others and others[a]["label"] != decision["label"]]

    missing = {p: {c: missing_pairs(r, p) for c, r in main.items() if r["splits"][PRIMARY]} for p in POLICIES}
    labels = None
    if label_rows is not None:
        labels = match_labels(label_rows, {(c, *k) for c, found in missing["P4"].items() for k in found})
    narrow = None
    if labels is not None and decision["gate"]:
        # P6's misses are unknown if a qualifying library has no static policy
        known = ["P4"] + ["P6"] * all("P6" in main[c]["available"] for c in decision["qualifying"])
        narrow = too_narrow({p: missing[p] for p in known}, labels, decision["qualifying"])
    missing_rows = [
        (case, policy, repository, kind, name, len(files), "; ".join(files),
         *(labels[case, repository, kind, name] if labels is not None and policy == "P4" else ("", "", "")))
        for policy in POLICIES for case, found in missing[policy].items()
        for (repository, kind, name), files in sorted(found.items())
    ]
    decision_record = {
        "test_data": test_data, **decision, "complete_traces": complete,
        "too_narrow": narrow[0] if narrow else ("not reported: the data gate is not passed" if not decision["gate"]
                                               else "not labelled yet"),
        "sensitivity_checks": {a: d["label"] for a, d in others.items()},
        "exploratory": exploratory, "state_together_with_the_decision": together, "settings": settings,
    }
    return {
        "results/exp2/coverage_by_fold.csv": csv_bytes(
            ("test_case", "split", "fold", "policy", "analysis", "repositories_tested", "repositories_covered",
             "mean_permission_recall", "note"), folds),
        "results/exp2/permission_counts.csv": csv_bytes(
            ("test_case", "fold", "policy", "analysis", "globals", "invocations", "globals_builtins_merged",
             "invocations_builtins_merged", "globals_added_to_p4", "invocations_added_to_p4",
             "globals_cloudpickle_or_codetype", "invocations_cloudpickle_or_codetype"), counts),
        "results/exp2/library_results.csv": csv_bytes(
            ("test_case", "analysis", "repositories", "publisher_groups", *(f"coverage_{p.lower()}" for p in POLICIES),
             "rescue", "rescued_repositories", "rescued_groups", "rescued_groups_upper_95", "learned_only_gain",
             "c1_rescue"), library_rows),
        "results/exp2/missing_permissions.csv": csv_bytes(
            ("test_case", "policy", "repository", "list", "permission", "files_missing_it", "file_names",
             *exp1.LABELS), missing_rows),
        "results/exp2/analysis_cost.csv": csv_bytes(
            ("policy", "library", "status", "attempts", "retries", "minutes_all_attempts", "minutes_last_run"),
            [(p, n, r["status"], r["attempts"], r["retries"], r["minutes_all_attempts"],
              "" if r["minutes_last_run"] is None else r["minutes_last_run"])
             for p, record in generation.items() for n, r in sorted(record["libraries"].items())]),
        "results/exp2/decision.json": json_bytes(decision_record),
        "results/exp2/summary.md": summary(
            main, analyses, data, decision, others, narrow, labels, generation, seen_in_exp1, test_data,
            missing, settings, together).encode("utf-8"),
    }


def summary(main, analyses, data, decision, others, narrow, labels, generation, seen_in_exp1, test_data, missing,
            settings, together):
    out = ["# Experiment 2: what static analysis adds", ""]
    if test_data:
        out += ["**TEST OUTPUT from made-up data. These numbers are not results.**", ""]
    out += [
        "Permission coverage only. This is not evidence that a model loads, or of security. It may be read as models"
        " that would load only if H3 is supported for both P4 and P6 (section 8).", "",
        *(["The model libraries and sample rules were fixed after the Experiment 1 results were known and before any"
           " Experiment 2 data were collected. They are not preregistered, so the decision is not a fully preregistered"
           " test.", ""] if settings["libraries"] != "original-four" else
          ["The four model libraries are preregistered. The rules that chose and limited their repositories are not. They were"
           " fixed after the Experiment 1 results were known and before any Experiment 2 data were collected.", ""]),
        "## Decision", "", f"**{decision['label'][0].upper() + decision['label'][1:]}.** {decision['reason']}"
        + "".join(f" **But {t}.**" for t in together), "",
        f"- Qualifying model libraries: {', '.join(decision['qualifying']) or 'none'}.",
    ]
    if decision["possible"]:
        out.append(f"- Labels still possible: {'; '.join(decision['possible'])}.")
    if decision["gate"]:
        if narrow is None:
            out.append("- “Too narrow” (a separate finding): missing permissions are not labelled yet.")
        else:
            out.append(f"- “Too narrow” (a separate finding, not a decision): {narrow[0]}.")
    for analysis, other in others.items():
        changed = "**differs**" if other["label"] != decision["label"] else "the same"
        out.append(f"- Sensitivity check, {analysis}: {other['label']} ({changed}). It never replaces the decision.")
    plain = decision["label"].replace(EXPLORATORY, "")
    if plain == HELPS:
        out.append("- This is a practical effect-size rule, not a significance test. All tested libraries are below.")
    if plain in (LITTLE, NO_BENEFIT):
        out.append("- This is not proof that the true rescue rate is at most 2% or below 5%. See the upper limits below.")

    out += ["", "## Main results (publisher hold-out)", "",
            "Percentages give every publisher group equal weight. The counts in brackets are unweighted.", "",
            "| Test case | Repositories | Groups | Qualifies | " + " | ".join(f"Cov({p})" for p in POLICIES) + " |",
            "| --- | --- | --- | --- |" + " --- |" * len(POLICIES)]
    for case, r in main.items():
        fits = "supporting only" if case == SETTINGS_CASE else (
            "yes" if qualifies(r["repositories"], r["groups"]) else "no")
        cells = []
        for p in POLICIES:
            if not r["splits"][PRIMARY]:
                cells.append("n/a")
            elif p not in r["available"]:
                cells.append("policy missing")
            else:
                scores = [s for fold in r["splits"][PRIMARY].values() for s in fold[p]["scores"].values()]
                cells.append(f"{percent(r['coverage'][p])} ({sum(s['covered'] for s in scores)} of {len(scores)})")
        out.append(f"| {case} | {r['repositories']} | {r['groups']} | {fits} | " + " | ".join(cells) + " |")
    new = [c for c in main if c not in rules.ORIGINAL and c != SETTINGS_CASE]
    if new:
        out += ["", f"New libraries, to be read apart from the original four: {', '.join(new)}. No source patch was made"
                " for them."]
    if settings["settings_data"] == "experiment-1-revisions":
        out += ["", "All repositories of the Transformers settings case were seen in Experiment 1, with P4 coverage of"
                " 90.5% there. Left out: " + (", ".join(data["settings_left_out"]) or "none") + "."]
    out += ["", ("The original model libraries belong" if new else "All four model libraries belong")
            + " to PickleBall's own benchmark, on which its patches and name mappings"
            " were developed. This may favour P2, P3 and P5.", "",
            "## Rescue by static analysis", "",
            "The rescue rate is Cov(P6) − Cov(P4). It cannot be negative, so it is shown with its cost.", "",
            "| Test case | Rescue | Rescued repositories | Rescued groups | Upper 95% limit for rescued groups"
            " | Permissions added, globals (min, median, max) | Permissions added, invocations (min, median, max) |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    for case, r in main.items():
        if "rescue" not in r:
            out.append(f"| {case} | not computed | | | | | |")
            continue
        costs = [fold["P6"]["cost"] for fold in r["splits"][PRIMARY].values()]
        spread = [f"{min(v)}, {median(v):g}, {max(v)}" for v in ([c[k] for c in costs] for k in KINDS)]
        won = r["rescue"]
        out.append(
            f"| {case} | {points(r['metrics']['rescue'])}{interval_text(r, 'rescue', points)}"
            f" | {len(won['repositories'])} of {r['repositories']} | {len(won['groups'])} of {r['groups']}"
            f" | {upper_limit(len(won['groups']), r['groups']) * 100:.1f}% | {spread[0]} | {spread[1]} |")
    out += ["", "The upper limit is one-sided and exact. It treats groups as independent and each as rescued or not.", "",
            "## Other metrics", "",
            "| Test case | Headroom | Learned-only gain, Cov(P6) − Cov(P5) | Recall P4 | Recall P6"
            " | Cov(P4), leave-one-model-out (deliberately optimistic) | Cov(P6), leave-one-model-out"
            " (deliberately optimistic) |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for case, r in main.items():
        out.append(f"| {case} | {percent(r['metrics'].get('headroom'))} | {points(r['metrics'].get('learned_only'))}"
                   f" | {percent(r['recall'].get('P4'))} | {percent(r['recall'].get('P6'))}"
                   f" | {percent(r['optimistic'].get('P4'))} | {percent(r['optimistic'].get('P6'))} |")
    rows = [f"| {case} | {name} | {percent(low)} to {percent(high)}{exp1.zero_width_note(low, high)} |"
            for case, r in main.items() for name, (low, high) in r["intervals"].items()]
    out += ["", "## 95% intervals (test cases with at least 20 publisher groups)", ""]
    out += (["| Test case | Quantity | Interval |", "| --- | --- | --- |"] + rows) if rows else ["None."]

    out += ["", "## Exploratory control C1 (affects no decision)", ""]
    for case, r in main.items():
        if "rescue" in r and "c1_rescue" in r:
            ours, control = len(r["rescue"]["repositories"]), len(r["c1_rescue"]["repositories"])
            reading = ("static analysis offers no advantage here over trusting the library's own classes"
                       if control >= ours else "static analysis rescues more than trusting the library's own classes")
            out.append(f"- {case}: C1 rescues {control} repositories and P6 rescues {ours}: {reading}.")
        else:
            out.append(f"- {case}: not computed.")

    out += ["", "## Sensitivity checks", "",
            "| Test case | Analysis | Groups | Cov(P4) | Cov(P6) | Rescue |", "| --- | --- | --- | --- | --- | --- |"]
    for (case, analysis), r in analyses.items():
        if analysis != MAIN and r["splits"][PRIMARY]:
            out.append(f"| {case} | {analysis} | {r['groups']} | {percent(r['coverage']['P4'])}"
                       f" | {percent(r['coverage'].get('P6'))} | {points(r['metrics'].get('rescue'))} |")
    out += ["", "The 59-entry check needs its own analyzer run, whose cache holds that list. Without it, P5 and P6 are"
            " not computed there.", "",
            "## Repositories also used in Experiment 1, and newly collected ones", "",
            "Reported separately because Experiment 1 revealed P1 and P4 import coverage on the first kind (section 1)."
            " The policies are those of the main analysis.", "",
            "| Test case | Repositories | Number | Groups | Cov(P4) | Cov(P6) | Rescue |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    for case, r in main.items():
        everything = {x.lower() for x in data["selected"][case]}
        for name, members in (("in Experiment 1", everything & seen_in_exp1), ("new", everything - seen_in_exp1)):
            part = subset_coverage(r, data["groups"][case], members) if members else None
            if part:
                out.append(f"| {case} | {name} | {part['repositories']} | {part['groups']} | {percent(part['P4'])}"
                           f" | {percent(part['P6'])}"
                           f" | {points(None if part['P6'] is None else part['P6'] - part['P4'])} |")
            else:
                out.append(f"| {case} | {name} | {len(members)} | not computed | | | |")

    out += ["", "## Permissions that P4 misses (publisher hold-out)", ""]
    if labels is None:
        out.append(f"{sum(map(len, missing['P4'].values()))} pairs of repository and permission. Not labelled yet.")
    elif not labels:
        out.append("None.")
    else:
        out += ["| Test case | Pairs | Agreement | Cohen's kappa | Agreed causes |", "| --- | --- | --- | --- | --- |"]
        for case in main:
            own = [v for k, v in labels.items() if k[0] == case]
            if own:
                observed, kappa = exp1.agreement([v[:2] for v in own])
                causes = Counter(v[2] for v in own)
                out.append(f"| {case} | {len(own)} | {percent(observed)}"
                           f" | {'undefined' if kappa is None else f'{float(kappa):.2f}'}"
                           f" | {', '.join(f'{c} {causes[c]}' for c in CAUSES if causes[c])} |")
    if narrow and narrow[1]:
        out += ["", "“Too narrow” under each reading that Round 8 leaves open:", "",
                "| Policy | Libraries | One pair is | Pairs | Largest cause | Share | 80% reached |",
                "| --- | --- | --- | --- | --- | --- | --- |"]
        out += [f"| {p} | {s} | {u} | {n} | {c} | {k} of {n} ({k / n * 100:.0f}%) | {'yes' if met else 'no'} |"
                for p, s, u, n, c, k, met in narrow[1]]

    out += ["", "## Analysis cost", ""]
    if generation:
        out += ["| Policy | Policies generated | Missing after 5 attempts | Median minutes per policy, last run"
                " | Median minutes, all attempts | Retries |", "| --- | --- | --- | --- | --- | --- |"]
        for p, record in generation.items():
            rows = record["libraries"]
            done = [x for x in rows.values() if x["status"] == "generated"]
            gone = sorted(n for n, x in rows.items() if x["status"] == "missing")
            show = [f"{median([x[k] for x in done]):.2f}" if done else "n/a"
                    for k in ("minutes_last_run", "minutes_all_attempts")]
            out.append(f"| {p} | {len(done)} | {', '.join(gone) or 'none'} | {show[0]} | {show[1]}"
                       f" | {sum(x['retries'] for x in rows.values())} |")
    else:
        out.append("No generation records.")
    code = {}
    for case, r in main.items():
        for p in ("P4", "P6"):
            sizes = [sum(fold[p]["builds_code"].values()) for fold in r["splits"][PRIMARY].values() if fold[p]]
            if any(sizes):
                code[f"{case} {p}"] = f"{min(sizes)} to {max(sizes)}"
    refused = [json.loads(line) for line in data["clean_traces"].splitlines()]
    refused = [t for t in refused if t["opcodes_enforcer_refuses"]]
    out += [
        "", "## Gaps and limitations", "",
        f"- Eligible files without a complete trace: {len(data['incomplete'])}."
        + ("" if not data["incomplete"] else " No decision can be given. See `incomplete_traces.csv`."),
        "- Permissions of cloudpickle and `types.CodeType`, which can build functions from code in a file, per fold: "
        + ("; ".join(f"{k} {v}" for k, v in code.items()) or "none") + ".",
        *(["- Repositories left out because a file could not be fully traced: "
           + (", ".join(f"{c} {n}" for c, n in sorted(Counter(c for c, _ in {(i[1], i[0]) for i in data["untraceable"]}).items()))
              or "none") + "."] if settings["incomplete_traces"] == "exclude-repository" else []),
        *(["- Repositories left out because they could no longer be reached at the recorded revision: "
           + (", ".join(data["gone"]) or "none") + ".",
           "- Files over a size limit, not traced: " + ("; ".join(sorted(
               f"{i[0]}/{i[2]} ({i[3]})" for i in data["untraceable"] if any(
                   words in i[3] for words in ("larger than", "unpacks to more than", "tracing needs more than")))) or "none") + ".",
           "- Official repositories left out because they need an account or cannot be traced: "
           + (", ".join(data["official_left_out"]) or "none")
           + ". Fine-tunes of a missing official repository cannot be linked through it, so the number of publisher groups"
             " and P4 coverage can be too high."] if settings["incomplete_traces"] == "exclude-repository" else []),
        *(["- Repositories set aside as suspected malicious, a precaution and not a finding: "
           + ("; ".join(f"{r} ({', '.join(calls)})" for r, calls in sorted(data["suspicious"].items())) or "none") + "."]
          if settings["suspicious_files"] == "set-aside" else []),
        *([f"- Repository pairs whose link decision was taken over from Experiment 1, where AI rated them: {len(data['reused'])}."]
          if settings["rule4_reuse"] == "reuse-stored" else []),
        *(["- PickleBall's benchmark favoured popular models and this sample does not, so the two populations differ.",
           "- One library release is analyzed, while the models were saved with many versions.",
           "- “Static analysis helps” needs two libraries and “adds little” needs every qualifying library, so the two are"
           " not equally easy to reach."] if settings["libraries"] != "original-four" else []),
        f"- Repositories whose model card could not be read: {', '.join(data['cards_unread']) or 'none'}. They stay in, and"
        " the other link rules were applied to them.",
        f"- Files with pickle instructions that PickleBall's enforcer always refuses: {len(refused)}. Their coverage is"
        " computed as usual, although they cannot load under any policy.",
        "- An invocation is recorded under the name written in the pickle. The enforcer compares the name Python gives"
        " at run time, which can differ. Coverage cannot show this.",
        "- Learned policies assume benign training models.",
        "- How points that Round 8 leaves open were handled: `settings` in `decision.json`.",
        "- Deviations: record them in `pilot/amendments.md`.", "",
    ]
    return "\n".join(out)


# ---- Command line ------------------------------------------------------------------------------


def load_generated(folder, approved):
    """({library: pairs or None}, record) for one generated policy, checked by hash."""
    record = json.loads((folder / "generation.json").read_text(encoding="utf-8"))
    if approved and record["status"] != "final":
        raise Stop(f"{folder.name} was generated from test data")
    if not record["nothing_else_changed"]:
        raise Stop(f"{folder.name}: the overwrite check did not pass")
    result = {}
    for name, entry in record["libraries"].items():
        path = folder / f"{name}.json"
        if entry["status"] == "missing":
            if path.exists():
                raise Stop(f"{path} exists, but its generation failed")
            result[name] = None
        elif sha256(path.read_bytes()) != entry["policy_sha256"]:
            raise Stop(f"{path} changed after generation")
        else:
            result[name] = load_policy(path)
    return result, record


def load_static(pilot, core_file, core59_file, approved, settings=None):
    """All static policies as {case: {"P2", "P3", "P5", "C1"}}, and the 59-entry variant."""
    names, commit = static_names(settings or rules.test_values()), (settings or {}).get("pickleball_commit")
    static, static59, generation = defaultdict(dict), defaultdict(dict), {}
    for name, target, core in (("p2", static, None), ("p3", static, None), ("p5", static, core_file),
                               ("p5_59", static59, core59_file)):
        folder = pilot / "policies" / name
        if not folder.exists():
            if name != "p5_59":
                raise Stop(f"{folder} does not exist; generate {name.upper()} before computing coverage")
            continue
        policies, record = load_generated(folder, approved)
        if core and record["core_sha256"] != sha256(core.read_bytes()):
            raise Stop(f"{name} was generated with another core list")
        if approved and commit and record["repository_commit"] != commit:
            raise Stop(f"{name} was generated at another PickleBall commit than the one decided")
        generation[name] = record
        for case, library in names.items():
            if library in policies:
                target[case]["P5" if name == "p5_59" else name.upper()] = policies[library]
    for case, library in names.items():
        path = pilot / f"policies/c1/{library}.json"
        if library and path.exists():
            listed = json.loads(path.read_text(encoding="utf-8"))
            if approved and listed["status"] != "final":
                raise Stop(f"{path} was made from test data")
            static[case]["C1"] = static59[case]["C1"] = listed["classes"]
        if case in static:  # P2 and P3 do not depend on the core
            static59[case].update({p: static[case].get(p) for p in ("P2", "P3")})
    return dict(static), dict(static59), generation


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("prepare", "run"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test-data", action="store_true")
    mode.add_argument("--approved-run", action="store_true")
    parser.add_argument("--core59", type=Path, help="evaluation/weights-only/weightsonly.json (run only)")
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args(arguments)
    if args.command == "run" and not args.core59:
        parser.error("run needs --core59")
    pilot = args.pilot.resolve()
    folder = pilot / "data/exp2"

    listing_bytes, trace_bytes = (folder / "repositories.json").read_bytes(), (folder / "traces.jsonl").read_bytes()
    listing = json.loads(listing_bytes)
    provenance = json.loads((folder / "traces.provenance.json").read_text(encoding="utf-8"))
    if provenance["traces_sha256"] != sha256(trace_bytes):
        raise Stop("traces.jsonl changed after tracing")
    if args.approved_run:
        if listing["status"] != "final" or provenance["status"] != "final":
            raise Stop("The listing or the traces are test data")
        if provenance["tracer_sha256"] != sha256(Path(exp2_trace.__file__).read_bytes()):
            raise Stop("The traces were made with another version of exp2_trace.py")
    elif "final" in (listing["status"], provenance["status"]):
        raise Stop("This is real data, not test data")
    snapshot_hash, snapshot = exp1.load_snapshot(folder / "hf_snapshot")
    if snapshot_hash != sha256(listing_bytes):
        raise Stop("The Hugging Face snapshot was made from another listing")
    settings, collected = rules.load(pilot, args.approved_run, args.command), listing.get("libraries", ())
    if collected or settings["libraries"] != "original-four":
        rules.check_collected(collected, settings)
    earlier = exp1.read_decisions(pilot / "data/rule4_decisions.csv")
    if earlier is None and (args.approved_run or settings["rule4_reuse"] == "reuse-stored"):
        raise Stop("data/rule4_decisions.csv of Experiment 1 is needed, to know which pairs AI has rated")
    stored = earlier if settings["rule4_reuse"] == "reuse-stored" else ()
    traces = [json.loads(line) for line in trace_bytes.decode("utf-8").splitlines()]
    check_same_files(traces, snapshot)
    decisions = exp1.read_decisions(folder / "rule4_decisions.csv")
    prepared, data = prepared_files(listing["repositories"], traces, snapshot, decisions, settings, collected, stored,
                                    {(r["repository_a"], r["repository_b"]) for r in earlier or ()})
    left_out = {*data["gone"], *(i[0] for i in data["untraceable"])}
    data["official_left_out"] = sorted({*listing.get("official_left_out", ()), *(
        r for r in left_out if exp1.publisher(r) in {p for names in rules.OFFICIAL.values() for p in names})})
    data["settings_left_out"] = sorted({*listing.get("settings_left_out", ()), *data["unreachable"]})
    data["clean_traces"] = prepared["data/exp2/clean_traces.jsonl"].decode("utf-8")
    unvisited = {r for s in data["everything"].values() for r in s} - set(snapshot)
    if unvisited:
        raise Stop(f"The snapshot never visited {len(unvisited)} repositories, such as {min(unvisited)}")

    if args.command == "prepare":
        write_outputs(pilot, prepared)
        print(f"Eligible files without a complete trace: {len(data['incomplete'])}")
        if "groups" not in data:
            print(f"Decide the {len(data['candidates'])} statements in data/exp2/rule4_candidates.csv, save them as "
                  "rule4_decisions.csv with these columns added, then run prepare again: "
                  + ", ".join(exp1.DECISION_HEADER[5:]))
            return
        for case, (repositories, groups, fits) in data["sizes"].items():
            print(f"{case}: {repositories} repositories, {groups} publisher groups, "
                  + ("qualifies" if fits else "does not qualify"))
        number_fit = sum(fits for *_, fits in data["sizes"].values())
        print(f"Data gate: {number_fit} of {GATE_LIBRARIES} qualifying model libraries, "
              + ("passed" if number_fit >= GATE_LIBRARIES else "NOT passed"))
        if next_reserve(data, settings, collected):
            print(f"Add the next reserve before computing coverage: {next_reserve(data, settings, collected)}")
        return

    if "groups" not in data:
        raise Stop("Rule 4 has not been decided")
    if next_reserve(data, settings, collected):
        raise Stop(f"Fewer than {GATE_LIBRARIES} libraries qualify; add the reserve {next_reserve(data, settings, collected)}")
    for name, content in prepared.items():
        if not (pilot / name).exists() or (pilot / name).read_bytes() != content:
            raise Stop(f"{name} is missing or differs from what the inputs give; run prepare again")
    p1_path = pilot / "policies/p1_core.json"
    here = Path(__file__).resolve().parent
    inputs = [here / n for n in ("exp1.py", "exp2.py", "exp2_policies.py", "exp2_settings.py", "exp2_trace.py", "repro.py")]
    inputs += data_files(pilot, "exp2")
    policy_files = [p1_path, args.core59.resolve()]
    policy_files += [p for n in ("p2", "p3", "p5", "p5_59", "c1") for p in sorted((pilot / "policies" / n).rglob("*"))
                     if p.is_file()]
    commit, exp1_traces = None, pilot / "data/traces.jsonl"
    if exp1_traces.exists():
        inputs.append(exp1_traces)
    if earlier is not None:
        inputs.append(pilot / "data/rule4_decisions.csv")
    if args.approved_run:
        exp1.check_final_p1(p1_path)
        if not exp1_traces.exists():
            raise Stop("data/traces.jsonl of Experiment 1 is needed to report its repositories separately")
        inputs += [p1_path.with_suffix(".provenance.json"), pilot / "preregistration.md", pilot / "amendments.md"]
        if len(read_policy(args.core59.read_bytes())["globals"]) != exp1.CORE59_ENTRIES:
            raise Stop(f"The sensitivity file should hold {exp1.CORE59_ENTRIES} entries")
        commit = check_committed(pilot, inputs + policy_files)
    seen = set()
    if exp1_traces.exists():
        seen = {json.loads(line)["repository"].lower() for line in exp1_traces.read_text(encoding="utf-8").splitlines()}

    static, static59, generation = load_static(pilot, p1_path, args.core59, args.approved_run, settings)
    for case, library in static_names(settings).items():
        absent = [p for p in ("P2", "P3", "P5") if p not in static.get(case, {})]
        if library and data["everything"][case] and absent:  # not the same as missing after 5 attempts
            raise Stop(f"{', '.join(absent)} was never generated for {library}")
    policies = {"core": load_policy(p1_path), "core59": load_policy(args.core59), "static": static, "static59": static59}
    results = result_files(data, policies, generation, seen, args.test_data,
                           exp1.read_csv(folder / "cause_labels.csv", LABEL_KEY + exp1.LABELS), settings)
    write_outputs(pilot, results)
    update_manifest(pilot, "exp2", test_data=args.test_data, commit=commit, inputs=inputs, policies=policy_files,
                    outputs=[pilot / name for name in results], environment=environment())
    record = json.loads(results["results/exp2/decision.json"])
    print("\n".join([record["label"], *record["state_together_with_the_decision"]]))


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
