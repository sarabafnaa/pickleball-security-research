#!/usr/bin/env python3
"""Experiment 1: import coverage of P1 (core) and P4 (core + learned).

DRAFT for review. Section numbers refer to the preregistration. Needs Python 3.9
or later, repro.py beside this file, and nothing else. It never loads a model and never uses the network.

  prepare   Clean the trace file, apply exclusions, list the statements to review
            for link rule 4 and, once they are decided, write links and groups.
            Computes no coverage.
  run       Rebuild the prepared files, stop if any differs, then compute coverage.

Every command needs one of these:
  --test-data      made-up data; every output is marked as a test
  --approved-run   the frozen trace file, after approval. All frozen counts are
                   checked and every input must already be committed.
"""

import argparse
import ast
import csv
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from statistics import median

from repro import (
    Stop, check_committed, csv_bytes, data_files, environment, sha256, update_manifest, write_file, write_outputs,
)

# ---- Fixed by the preregistration -------------------------------------------

TRACE_SHA256 = "d8cc95e9d94054f52d8b4c3a68d2e34a264d867a469b927c535a69b73143237e"
TRACE_ROWS = 1703
IDENTICAL_REPEATS = 34
CONFLICTING_REPEATS = {
    "helsinki-nlp/opus-mt-de-es",
    "wizardlmteam/wizardlm-70b-v1.0",
    "julien-c/dummy-diff-tokenizer",
    "pierreguillou/gpt2-small-portuguese",
}
CASES = ("flair", "pyannote", "yolov5", "ultralytics", "transformers_settings")
SETTINGS_CASE = "transformers_settings"
GENERIC_FILE_NAMES = {"pytorch_model.bin", "best.pt", "last.pt", "training_args.bin"}
MIN_GROUPS, MIN_REPOSITORIES = 5, 10
H1_MIN_GAIN, H1_MIN_GROUPS = Fraction(10, 100), 2
LITTLE_OR_NO_GAIN = Fraction(2, 100)
INTERVAL_MIN_GROUPS, RESAMPLES, SEED = 20, 10_000, 20261227
CAUSES = (
    "library class", "PyTorch class", "third-party class", "name mismatch", "version change",
    "metadata added after creation",
)
# Section 3, exclusion 3.
TRAINING_STATE_FILE = re.compile(r"(optimizer|scheduler|rng_state.*|random_states.*)\.(pt|pth|bin|pkl)")
# Section 7: percentile interval by nearest rank, drawn with Python's random.Random.
INTERVAL_RANKS = (250, 9750)
# Section 3, expected sample: repositories and publisher groups. The last case is "up to".
EXPECTED_SAMPLE = {
    "flair": (16, 3), "pyannote": (6, 1), "yolov5": (2, 1), "ultralytics": (10, 7), "transformers_settings": (155, 119),
}
# Section 6: what a final P1 record and the sensitivity file must hold.
P1_TORCH, P1_ENTRIES, CORE59_ENTRIES = "2.6.0", 128, 59

# ------------------------------------------------------------------------------

PRIMARY, SECONDARY = "leave-one-publisher-group-out", "leave-one-model-out"
MAIN, CORE59, TWO_SOURCES = "main", "59-entry core", "2 independent sources"
PAIRS_LINKED = "unresolved pairs linked"
# Section 5, hypothetical-link scenarios. The order of the names fixes S1 to S15.
SCENARIO_CASE, OFFICIAL_REPOSITORY = "ultralytics", "ultralytics/yolov8"
HYPOTHETICAL_PUBLISHERS = ("bingsu", "lewiswatson", "keremberke", "foduucom")
NOT_ASSESSABLE = "Not assessable"
IMPORT_FORM = re.compile(r"from (\S+) import (\S+)")


class UnreadableRow(Stop):
    """A row that section 3 cannot read. It is logged, then processing stops."""

    def __init__(self, number, repository, reason):
        super().__init__(f"Line {number} ({repository}) cannot be read: {reason}")
        self.row = (number, repository, reason)


# ---- Section 3: reading and selecting ---------------------------------------


def parse_line(line):
    """Return (repository, tags, {file name: set of import statements})."""
    repository, tags, *fields = line.split("|")
    if len(fields) % 3 == 1 and fields[-1] == "":
        fields.pop()
    if len(fields) % 3:
        raise ValueError("fields are not file, imports, extensions")
    files = {}
    for i in range(0, len(fields), 3):
        if fields[i] in files:
            raise Stop(f"{repository} lists {fields[i]} twice; section 3 has no rule for this")
        files[fields[i]] = {s.strip() for s in fields[i + 1].split(",") if s.strip()}
    return repository, {t.lower() for t in ast.literal_eval(tags)}, files


def permission(statement):
    match = IMPORT_FORM.fullmatch(statement)
    if not match:
        raise Stop(f"Import in an unexpected form: {statement!r}")
    return ".".join(match.groups())


def cases_by_tag_or_name(repository, tags):
    cases = []
    if "flair" in tags:
        cases.append("flair")
    if tags & {"pyannote", "pyannote-audio"} or "pyannote" in repository.lower():
        cases.append("pyannote")
    if tags & {"ultralytics", "ultralyticsplus"}:
        cases.append("ultralytics")
    elif "yolov5" in tags:
        cases.append("yolov5")
    return cases


def matches_case_file(case, name):
    if case in ("flair", "pyannote"):
        return name == "pytorch_model.bin"
    if case == SETTINGS_CASE:
        return name == "training_args.bin"
    return name.endswith(".pt")


def is_eligible(case, name):
    return matches_case_file(case, name) and (
        case == SETTINGS_CASE or not TRAINING_STATE_FILE.fullmatch(name)
    )


def read_trace(data):
    """Parse, then remove repeated rows (section 4). Returns rows and exclusions."""
    lines = data.decode("utf-8").replace("\r\n", "\n").split("\n")
    if lines[-1] == "":
        lines.pop()
    exclusions, by_name = [], defaultdict(list)
    for number, line in enumerate(lines, 1):
        try:
            repository, tags, files = parse_line(line)
        except (ValueError, SyntaxError, TypeError, AttributeError) as error:
            raise UnreadableRow(number, line.split("|")[0], str(error)) from error
        for statements in files.values():
            for statement in statements:
                permission(statement)  # any other form stops the script
        by_name[repository.lower()].append((number, repository, tags, files))

    rows, identical, conflicting = [], 0, set()
    for name, same in by_name.items():
        if any(row[3] != same[0][3] for row in same):
            conflicting.add(name)
            exclusions += [(r[0], r[1], "", "", "repeated name with different traces") for r in same]
            continue
        identical += len(same) > 1
        exclusions += [
            (r[0], r[1], "", "", f"repeats line {same[0][0]} with the same traces") for r in same[1:]
        ]
        rows.append(same[0])
    return rows, exclusions, {"rows": len(lines), "identical": identical, "conflicting": conflicting}


def select(rows):
    """Return {case: {repository: {file: permissions}}} and logged exclusions."""
    selected, exclusions = {case: {} for case in CASES}, []
    for number, repository, tags, files in rows:
        if not files:
            exclusions.append((number, repository, "", "", "no traced files"))
            continue
        cases = cases_by_tag_or_name(repository, tags)
        if "training_args.bin" in files:
            cases.append(SETTINGS_CASE)
        for case in cases:
            kept = {}
            for name, statements in sorted(files.items()):
                if case != SETTINGS_CASE and (
                    name == "training_args.bin" or TRAINING_STATE_FILE.fullmatch(name)
                ):
                    exclusions.append((number, repository, case, name, "training-state or settings file"))
                elif not is_eligible(case, name):
                    continue
                elif not statements:
                    exclusions.append((number, repository, case, name, "empty import list"))
                else:
                    kept[name] = {permission(s) for s in statements}
            if kept:
                selected[case][repository] = kept
            else:
                exclusions.append((number, repository, case, "", "matching repository with no eligible file"))
    return selected, exclusions


# ---- Sections 4 and 5: links and publisher groups ---------------------------


def publisher(repository):
    owner, slash, _ = repository.partition("/")
    if not slash:
        raise Stop(f"{repository!r} has no publisher; section 5 has no rule for this")
    return owner.lower()


def bare_name(text):
    return text.rsplit("/", 1)[-1]


def load_snapshot(folder):
    """Return {repository: record}; each card is checked and added as card_text."""
    data = json.loads((folder / "hf_metadata.json").read_text(encoding="utf-8"))
    records = {}
    for record in data["repositories"]:
        record["card_text"] = ""
        if record.get("card"):
            body = (folder / "cards" / record["card"]["file"]).read_bytes()
            if sha256(body) != record["card"]["sha256"]:
                raise Stop(f"The model card of {record['repository']} changed after collection")
            record["card_text"] = " ".join(body.decode("utf-8", "replace").split())
        records[record["repository"]] = record
    return data["trace_sha256"], records


def base_models(record):
    value = record.get("base_model") or []
    return [str(v) for v in (value if isinstance(value, list) else [value])]


def automatic_links(case, repositories, snapshot):
    """Rules 1 to 3. Rule 4 always needs a decision by the labellers."""
    links = []
    for a, b in combinations(sorted(repositories, key=str.lower), 2):
        hashes = []
        for repository in (a, b):
            traced = set(repositories[repository])
            hashes.append({
                f["sha256"]
                for f in snapshot.get(repository, {}).get("files", [])
                if f["sha256"] and bare_name(f["path"]) in traced
            })
        links += [(case, a, b, "1", h) for h in sorted(hashes[0] & hashes[1])]
        names = [{n.lower() for n in repositories[r]} - GENERIC_FILE_NAMES for r in (a, b)]
        links += [(case, a, b, "2", n) for n in sorted(names[0] & names[1])]
        if bare_name(a).lower() == bare_name(b).lower() and publisher(a) != publisher(b):
            links.append((case, a, b, "3", bare_name(a).lower()))
    return links


CANDIDATE_HEADER = ("test_case", "repository_a", "repository_b", "source", "evidence")


def rule4_candidates(case, repositories, snapshot):
    """What the labellers must judge: a card, name or base_model that mentions another
    repository. A base_model match is a signal for review and never links by itself."""
    if case == SETTINGS_CASE:
        return []
    found = []
    for a in sorted(repositories, key=str.lower):
        sentences = re.split(r"(?<=[.!?])\s+", snapshot.get(a, {}).get("card_text", ""))
        for b in sorted(repositories, key=str.lower):
            if a == b:
                continue
            mention = re.compile(rf"(?<![\w-]){re.escape(bare_name(b))}(?![\w-])", re.I)
            found += [(case, a, b, "card", s) for s in sentences if mention.search(s)]
            if bare_name(b).lower() in bare_name(a).lower() and publisher(a) != publisher(b):
                found.append((case, a, b, "name", a))
            found += [
                (case, a, b, "base_model", v)
                for v in base_models(snapshot.get(a, {})) if v.lower() == b.lower()
            ]
    return sorted(set(found))


DECISION_HEADER = CANDIDATE_HEADER + (
    "decision_labeller_1", "decision_labeller_2", "final_decision", "resolution",
)


# Amendment 2: the same file when two AI passes, not two people, rated the statements.
AI_HEADER = CANDIDATE_HEADER + ("rating_ai_1", "rating_ai_2", "final_decision", "resolution")
UNRESOLVED = "unresolved"


def rated_by_ai(decisions):
    return any("rating_ai_1" in row for row in decisions)


def read_decisions(path):
    """rule4_decisions.csv with the columns for two labellers, or for two AI passes."""
    if path.exists():
        with open(path, newline="", encoding="utf-8") as handle:
            if tuple(next(csv.reader(handle), ())) == AI_HEADER:
                return [
                    {**row, "decision_labeller_1": row["rating_ai_1"], "decision_labeller_2": row["rating_ai_2"]}
                    for row in read_csv(path, AI_HEADER)
                ]
    return read_csv(path, DECISION_HEADER)


def rule4_links(decisions, candidates, selected, snapshot):
    """Turn final decisions into links. Extra rows found by reading are allowed.

    Both labellers decide separately, and a link needs both to agree. If they first
    differ, final is what both agree on after discussion, or unresolved if they
    cannot agree, which makes no link. resolution must then describe the outcome; the two original decisions stay in the file. A yes
    on a base_model row counts only with a yes on a card or name statement.
    """
    decided, links, signals = set(), [], set()
    for row in decisions:
        case, a, b = row["test_case"], row["repository_a"], row["repository_b"]
        key = tuple(row[column] for column in CANDIDATE_HEADER)
        if key in decided:
            raise Stop(f"Rule 4 statement decided twice: {a}, {b}")
        decided.add(key)
        first, second, final = (row[c] for c in DECISION_HEADER[5:8])
        if not {first, second} <= {"yes", "no"} or final not in ("yes", "no", UNRESOLVED):
            raise Stop(f"Rule 4 needs yes or no from both labellers and a final decision: {a}, {b}")
        by_rule = rated_by_ai([row]) and final == UNRESOLVED and row["resolution"].strip()
        if first == second != final and not by_rule:
            raise Stop(f"Rule 4 final decision for {a} and {b} contradicts both labellers")
        if first != second and not row["resolution"].strip():
            raise Stop(f"Rule 4 disagreement on {a} and {b} has no recorded resolution")
        if case == SETTINGS_CASE:
            raise Stop("Rule 4 does not apply to the Transformers settings case")
        if a == b or a not in selected.get(case, {}) or b not in selected[case]:
            raise Stop(f"Rule 4 row names a repository outside {case}: {a}, {b}")
        record = snapshot.get(a, {})
        evidence = " ".join(row["evidence"].split())
        found = {
            "card": evidence in record.get("card_text", ""),
            "name": evidence in a,
            "base_model": evidence in base_models(record),
        }
        if not evidence or not found.get(row["source"]):
            raise Stop(f"Rule 4 evidence is not in the {row['source']} of {a}")
        if final == "yes" and row["source"] == "base_model":
            signals.add((case, *sorted((a, b), key=str.lower)))
        elif final == "yes":
            links.append((case, *sorted((a, b), key=str.lower), "4", f"{row['source']} of {a}: {evidence}"))
    unsupported = signals - {link[:3] for link in links}
    if unsupported:
        raise Stop(f"base_model alone cannot link {min(unsupported)[1:]}; add the card or name statement")
    missing = set(candidates) - decided
    if missing:
        raise Stop(f"{len(missing)} rule 4 statements have no decision yet")
    return links


def unresolved_pairs(decisions, links, groups):
    """Pairs the labellers could not agree on, unless another statement settled them
    as a yes. Returns (case, a, b, whether they share a group for another reason)."""
    settled = {link[:3] for link in links if link[3] == "4"}
    pairs = {
        (d["test_case"], *sorted((d["repository_a"], d["repository_b"]), key=str.lower))
        for d in decisions if d["final_decision"] == UNRESOLVED
    }
    return [(c, a, b, groups[c][a] == groups[c][b]) for c, a, b in sorted(pairs - settled)]


def build_groups(repositories, links):
    """Connected components: publishers joined by any link, directly or through
    others, form one group. Returns {repository: group name}."""
    parent = {publisher(r): publisher(r) for r in repositories}

    def root(p):
        while parent[p] != p:
            p = parent[p]
        return p

    for _, a, b, *_ in links:
        parent[root(publisher(a))] = root(publisher(b))
    members = defaultdict(list)
    for p in sorted(parent):
        members[root(p)].append(p)
    return {r: "+".join(members[root(publisher(r))]) for r in repositories}


# ---- Sections 6, 7 and 9: policies and coverage -----------------------------


def merge_builtin_spellings(names):
    old = "__builtin__."
    return {"builtins." + n[len(old):] if n.startswith(old) else n for n in names}


def requested(files):
    return set().union(*files.values())


def learn(core, training, minimum, groups):
    """Add permissions requested by at least `minimum` independent sources. Linked
    copies, and repositories of one publisher, are one source: the publisher group."""
    support = defaultdict(set)
    for repository, files in training.items():
        for p in requested(files):
            support[p].add(groups[repository])
    return core | {p for p, sources in support.items() if len(sources) >= minimum}


def check_no_leak(held_out, training, links, split):
    """Section 9, item 7. Uses names and links directly, not the group table."""
    if {r.lower() for r in held_out} & {r.lower() for r in training}:
        raise Stop("Leakage: a held-out repository is in training")
    if split == SECONDARY:
        return  # section 5 keeps linked copies in training for this split
    if {publisher(r) for r in held_out} & {publisher(r) for r in training}:
        raise Stop("Leakage: a held-out publisher is in training")
    for _, a, b, *_ in links:
        if (a in held_out and b in training) or (b in held_out and a in training):
            raise Stop(f"Leakage: linked copies {a} and {b} are on both sides")


def score_split(repositories, groups, links, core, split, minimum=1):
    """Score each repository under P1 and P4. Returns {fold: {...}}."""
    key = groups.get if split == PRIMARY else (lambda r: r)
    folds = defaultdict(list)
    for repository in sorted(repositories, key=str.lower):
        folds[key(repository)].append(repository)
    if split == PRIMARY and len(folds) < 2:
        return {}
    results = {}
    for fold, held_out in folds.items():
        training = {r: f for r, f in repositories.items() if r not in held_out}
        check_no_leak(held_out, training, links, split)
        fold_result = {}
        for name, policy in (("P1", core), ("P4", learn(core, training, minimum, groups))):
            scores = {}
            for r in held_out:
                wanted = requested(repositories[r])
                scores[r] = {
                    "covered": all(f <= policy for f in repositories[r].values()),
                    "recall": Fraction(len(wanted & policy), len(wanted)),
                    "found": len(wanted & policy),
                    "wanted": len(wanted),
                    "missing": {n: sorted(f - policy) for n, f in repositories[r].items() if f - policy},
                }
            fold_result[name] = {
                "scores": scores,
                "permissions": len(policy),
                "permissions_merged": len(merge_builtin_spellings(policy)),
            }
        results[fold] = fold_result
    return results


def group_means(split_result, groups, policy, field):
    """Mean per publisher group. Averaging these gives Cov(P) or recall."""
    values = defaultdict(list)
    for fold in split_result.values():
        for repository, score in fold[policy]["scores"].items():
            values[groups[repository]].append(Fraction(score[field]))
    return {g: sum(v) / len(v) for g, v in sorted(values.items())}


def mean(values):
    values = list(values)
    return sum(values, Fraction(0)) / len(values)


def h1_rule(groups_total, repositories_total, gain, newly_covered_groups):
    if groups_total < MIN_GROUPS or repositories_total < MIN_REPOSITORIES:
        return "No verdict (below minimum size)"
    if gain >= H1_MIN_GAIN and newly_covered_groups >= H1_MIN_GROUPS:
        return "Supported"
    return "Not supported" + (" (little or no gain)" if gain <= LITTLE_OR_NO_GAIN else "")


def intervals(per_group):
    """95% intervals from resampling groups; the same draws serve every metric."""
    names = sorted(next(iter(per_group.values())))
    generator = random.Random(SEED)  # fsum below: plain sum differs between Python versions
    values = {m: [float(v[g]) for g in names] for m, v in per_group.items()}
    draws = {m: [] for m in per_group}
    for _ in range(RESAMPLES):
        picks = [int(generator.random() * len(names)) for _ in names]
        for metric, column in values.items():
            draws[metric].append(math.fsum(column[i] for i in picks) / len(names))
    result = {}
    for metric, column in draws.items():
        column.sort()
        result[metric] = tuple(column[rank - 1] for rank in INTERVAL_RANKS)
    return result


def analyse(repositories, groups, links, core, minimum=1):
    """All section 7 metrics for one test case under one analysis."""
    splits = {s: score_split(repositories, groups, links, core, s, minimum) for s in (PRIMARY, SECONDARY)}
    result = {
        "splits": splits,
        "repositories": len(repositories),
        "groups": len(set(groups.values())),
        "metrics": {},
        "intervals": {},
    }
    per_group = {
        (split, policy, field): group_means(splits[split], groups, policy, field)
        for split in splits if splits[split]
        for policy in ("P1", "P4")
        for field in ("covered", "recall")
    }
    result["metrics"] = {k: mean(v.values()) for k, v in per_group.items()}
    if not splits[PRIMARY]:
        result["verdict"] = "No verdict (no primary split)"
        return result

    p1, p4 = (per_group[PRIMARY, p, "covered"] for p in ("P1", "P4"))
    optimistic = per_group[SECONDARY, "P4", "covered"]
    gain = {g: p4[g] - p1[g] for g in p4}
    inflation = {g: optimistic[g] - p4[g] for g in p4}
    sizes = Counter(groups.values())
    larger = [inflation[g] for g in inflation if sizes[g] >= 2]
    newly = [
        r for fold in splits[PRIMARY].values() for r, s in fold["P4"]["scores"].items()
        if s["covered"] and not fold["P1"]["scores"][r]["covered"]
    ]
    result.update(
        gain=mean(gain.values()),
        headroom=1 - mean(p4.values()),
        inflation=mean(inflation.values()),
        inflation_larger=mean(larger) if larger else None,
        larger_groups=len(larger),
        newly_covered=len(newly),
        newly_covered_groups=len({groups[r] for r in newly}),
    )
    result["verdict"] = h1_rule(
        result["groups"], result["repositories"], result["gain"], result["newly_covered_groups"]
    )
    if result["groups"] >= INTERVAL_MIN_GROUPS:
        result["intervals"] = intervals({"P1": p1, "P4": p4, "gain": gain, "inflation": inflation})
    return result


# ---- Section 5: hypothetical-link scenarios, kept apart from the primary result ----


def scenario_list():
    """All 15 combinations, single publishers first, in the fixed order."""
    combined = [
        names for size in range(1, len(HYPOTHETICAL_PUBLISHERS) + 1)
        for names in combinations(HYPOTHETICAL_PUBLISHERS, size)
    ]
    return [(f"S{number}", names) for number, names in enumerate(combined, 1)]


def link_scenarios(repositories, links, core):
    """What the H1 rule would give if the named publishers were linked to the official
    group. S0 is the primary grouping, for reference. Every scenario is computed and
    returned, whatever its result. The links made here exist only inside this function."""
    official = next((r for r in repositories if r.lower() == OFFICIAL_REPOSITORY), None)
    if official is None:
        return []
    rows, seen = [], {}
    for name, publishers in [("S0", ()), *scenario_list()]:
        assumed = [
            (SCENARIO_CASE, r, official, "hypothetical", name)
            for r in sorted(repositories, key=str.lower) if publisher(r) in publishers
        ]
        own_links = list(links) + assumed
        groups = build_groups(repositories, own_links)
        result = analyse(repositories, groups, own_links, core)
        verdict = result["verdict"]
        rows.append({
            "scenario": name,
            "publishers": publishers,
            "groups": result["groups"],
            "p1": result["metrics"].get((PRIMARY, "P1", "covered")),
            "p4": result["metrics"].get((PRIMARY, "P4", "covered")),
            "gain": result.get("gain"),
            "newly_covered_groups": result.get("newly_covered_groups"),
            "verdict": NOT_ASSESSABLE if verdict.startswith("No verdict") else verdict,
            "same_as": seen.setdefault(tuple(sorted(groups.items())), name),
        })
    return rows


def scenario_conclusion(rows):
    """Counts each different grouping once. Says nothing if the primary has no verdict."""
    primary = rows[0]["verdict"].split(" (")[0]
    different = [r for r in rows[1:] if r["same_as"] == r["scenario"]]
    assessable = [r for r in different if r["verdict"] != NOT_ASSESSABLE]
    if primary == NOT_ASSESSABLE:
        return "The primary analysis has no H1 verdict, and no scenario supplies one."
    changed = [r["scenario"] for r in assessable if r["verdict"].split(" (")[0] != primary]
    return (
        f"Of {len(assessable)} different assessable scenarios, {len(assessable) - len(changed)} give the primary"
        f" verdict. Scenarios with another verdict: {', '.join(changed) or 'none'}."
        f" Not assessable: {len(different) - len(assessable)}. These neither support nor contradict it."
    )


def scenario_file(rows):
    def number(value):
        return "" if value is None else f"{float(value):.6f}"

    base = rows[0]["gain"] if rows else None
    return csv_bytes(
        ("scenario", "status", "linked_publishers", "groups", "coverage_p1", "coverage_p4", "coverage_difference",
         "change_from_primary", "newly_covered_groups", "h1_verdict", "same_groups_as"),
        [(
            r["scenario"], "hypothetical" if r["publishers"] else "primary, for reference", "; ".join(r["publishers"]),
            r["groups"], number(r["p1"]), number(r["p4"]), number(r["gain"]),
            "" if None in (r["gain"], base) else number(r["gain"] - base),
            "" if r["newly_covered_groups"] is None else r["newly_covered_groups"], r["verdict"],
            "" if r["same_as"] == r["scenario"] else r["same_as"],
        ) for r in rows],
    )


def scenario_section(rows):
    out = [
        "", "## Hypothetical links (Ultralytics, secondary analysis)", "",
        "**Hypothetical. These scenarios are not the H1 result and do not show that any link exists.**"
        " The primary grouping comes only from the preregistered linking rules and the recorded evidence.", "",
    ]
    if not rows:
        return out + ["Not possible: `Ultralytics/YOLOv8` is not in the sample."]
    base = rows[0]["gain"]
    out += [
        "| Scenario | Linked to the official group | Groups | Coverage difference | Change from primary"
        " | Newly covered groups | H1 rule outcome | Same groups as |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        change = None if None in (r["gain"], base) else r["gain"] - base
        out.append(
            f"| {r['scenario']} | {', '.join(r['publishers']) or 'none (primary, for reference)'} | {r['groups']}"
            f" | {points(r['gain'])} | {points(change) if r['publishers'] else 'reference'}"
            f" | {'n/a' if r['newly_covered_groups'] is None else r['newly_covered_groups']} | {r['verdict']}"
            f" | {'' if r['same_as'] == r['scenario'] else r['same_as']} |"
        )
    return out + ["", scenario_conclusion(rows)]


# ---- Section 7: causes of the permissions P4 misses, labelled by two people ----

LABEL_KEY = ("test_case", "repository", "permission")
LABELS = ("cause_labeller_1", "cause_labeller_2", "agreed_cause")


def match_labels(rows, missing_p4):
    """Return {key: three causes}. Every repository-permission pair that P4 misses
    under publisher hold-out needs exactly one complete row, however many files."""
    labels = {}
    for row in rows:
        key = tuple(row[k] for k in LABEL_KEY)
        causes = tuple(row[k] for k in LABELS)
        if key in labels:
            raise Stop(f"Labelled twice: {key}")
        if not set(causes) <= set(CAUSES):
            raise Stop(f"Unknown or empty cause for {key}: {causes}")
        labels[key] = causes
    if set(labels) != set(missing_p4):
        raise Stop("cause_labels.csv does not match the permissions that P4 misses")
    return labels


def agreement(pairs):
    """Percent agreement and Cohen's kappa (None when chance agreement is total)."""
    total = len(pairs)
    observed = Fraction(sum(a == b for a, b in pairs), total)
    first, second = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    chance = Fraction(sum(first[c] * second[c] for c in CAUSES), total * total)
    return observed, None if chance == 1 else (observed - chance) / (1 - chance)


# ---- Section 3: possible missing traces, never used in coverage -------------


def possible_missing_traces(rows, selected, snapshot):
    """Counts per case. Repositories without a snapshot are split by whether they
    are in the sample, because the metadata script only visits those in it."""
    table = []
    for case in CASES:
        members = [
            (r, files) for _, r, tags, files in rows
            if (case == SETTINGS_CASE and "training_args.bin" in files)
            or case in cases_by_tag_or_name(r, tags)
        ]
        absent = same_name = 0
        unseen = {True: 0, False: 0}
        for repository, files in members:
            record = snapshot.get(repository)
            if not record or record["status"] != "ok":
                unseen[repository in selected[case]] += 1
                continue
            current = Counter(
                bare_name(f["path"]) for f in record["files"] if is_eligible(case, bare_name(f["path"]))
            )
            absent += any(name not in files for name in current)
            same_name += any(count > 1 for count in current.values())
        # Settings membership needs a traced file, so the first count cannot exist.
        no_files = "not applicable" if case == SETTINGS_CASE else sum(not f for _, f in members)
        table.append((case, no_files, absent, same_name, unseen[True], unseen[False]))
    return table


# ---- Output -----------------------------------------------------------------


def percent(value):
    return "n/a" if value is None else f"{float(value) * 100:.1f}%"


def points(value):
    return "n/a" if value is None else f"{float(value) * 100:+.1f} points"


def prepared_files(trace, snapshot, decisions):
    """Everything that must be fixed before coverage. Returns files and data."""
    rows, exclusions, counts = read_trace(trace)
    selected, more = select(rows)
    candidates, links = [], []
    for case in CASES:
        candidates += rule4_candidates(case, selected[case], snapshot)
        links += automatic_links(case, selected[case], snapshot)
    traces = "".join(
        json.dumps({"test_case": c, "repository": r, "file": n, "permissions": sorted(p)}) + "\n"
        for c in CASES
        for r, files in sorted(selected[c].items(), key=lambda item: item[0].lower())
        for n, p in sorted(files.items())
    )
    data = {"rows": rows, "selected": selected, "counts": counts, "candidates": candidates,
            "exclusions": sorted(exclusions + more)}
    files = {
        "data/traces.jsonl": traces.encode("utf-8"),
        "data/exclusions.csv": csv_bytes(
            ("line", "repository", "test_case", "file", "reason"), data["exclusions"]
        ),
        "data/rule4_candidates.csv": csv_bytes(CANDIDATE_HEADER, candidates),
    }
    data["decisions"] = decisions or []
    if decisions is None and candidates:
        return files, data

    links = sorted(set(links + rule4_links(decisions or [], candidates, selected, snapshot)))
    groups, table = {}, []
    for case in CASES:
        own = [link for link in links if link[0] == case]
        groups[case] = build_groups(selected[case], own)
        for r, group in sorted(groups[case].items(), key=lambda item: item[0].lower()):
            reasons = sorted({
                f"rule {rule}: {a} = {b}" for _, a, b, rule, _ in own
                if groups[case][a] == group and publisher(a) != publisher(b)
            })
            table.append((case, r, publisher(r), group, "; ".join(reasons)))
    files["data/links.csv"] = csv_bytes(("test_case", "repository_a", "repository_b", "rule", "evidence"), links)
    files["data/groups.csv"] = csv_bytes(("test_case", "repository", "publisher", "group", "merge_reason"), table)
    data.update(links=links, groups=groups)
    return files, data


def result_files(data, core, core59, snapshot, test_data, label_rows=None):
    folds, files_missing, analyses = [], defaultdict(list), {}
    for case in CASES:
        repositories, groups = data["selected"][case], data["groups"][case]
        if not repositories:
            continue
        links = [link for link in data["links"] if link[0] == case]
        runs = [
            (MAIN, core, 1, links, groups), (CORE59, core59, 1, links, groups), (TWO_SOURCES, core, 2, links, groups),
        ]
        doubtful = [
            (c, a, b, "4", UNRESOLVED)
            for c, a, b, _ in unresolved_pairs(data["decisions"], links, data["groups"]) if c == case
        ]
        if doubtful:
            wider = links + doubtful
            runs.append((PAIRS_LINKED, core, 1, wider, build_groups(repositories, wider)))
        for analysis, base, minimum, own_links, own_groups in runs:
            result = analyse(repositories, own_groups, own_links, base, minimum)
            analyses[case, analysis] = result
            for split, by_fold in result["splits"].items():
                for fold, policies in by_fold.items():
                    for policy, entry in policies.items():
                        scores = entry["scores"].values()
                        folds.append((
                            case, split, fold, policy, analysis, len(scores),
                            sum(s["covered"] for s in scores),
                            f"{float(mean(s['recall'] for s in scores)):.6f}",
                            entry["permissions"], entry["permissions_merged"],
                        ))
        for fold, policies in analyses[case, MAIN]["splits"][PRIMARY].items():
            for policy, entry in policies.items():
                for repository, score in entry["scores"].items():
                    for file, names in score["missing"].items():
                        for name in names:
                            files_missing[case, fold, policy, repository, name].append(file)
    p4_files = {
        (case, repository, name): len(files)
        for (case, _, policy, repository, name), files in files_missing.items() if policy == "P4"
    }
    labels = {} if label_rows is None else match_labels(label_rows, p4_files)
    missing = [
        (case, fold, policy, repository, name, len(files), "; ".join(files),
         *(labels.get((case, repository, name), ("", "", "")) if policy == "P4" else ("", "", "")))
        for (case, fold, policy, repository, name), files in files_missing.items()
    ]
    gaps = possible_missing_traces(data["rows"], data["selected"], snapshot)
    scenarios = None  # not applicable without the Ultralytics test case
    if data["selected"][SCENARIO_CASE]:
        own_links = [link for link in data["links"] if link[0] == SCENARIO_CASE]
        scenarios = link_scenarios(data["selected"][SCENARIO_CASE], own_links, core)
    return {
        "results/exp1/coverage_by_fold.csv": csv_bytes(
            ("test_case", "split", "fold", "policy", "analysis", "repositories_tested",
             "repositories_covered", "mean_permission_recall", "globals", "globals_builtins_merged"), folds),
        "results/exp1/missing_permissions.csv": csv_bytes(
            ("test_case", "fold", "policy", "repository", "permission", "files_missing_it", "file_names",
             *LABELS), missing),
        "results/exp1/possible_missing_traces.csv": csv_bytes(
            ("test_case", "no_traced_files", "current_eligible_name_not_traced",
             "several_current_files_same_name", "no_snapshot_in_sample", "no_snapshot_outside_sample"), gaps),
        "results/exp1/link_scenarios.csv": scenario_file(scenarios or []),
        "results/exp1/summary.md": summary(
            analyses, snapshot, data, test_data, labels, p4_files, scenarios).encode("utf-8"),
    }


def with_count(result, split, policy, field):
    """A percentage (publisher-weighted) with its unweighted count beside it."""
    if not result["splits"][split]:
        return "n/a"
    scores = [s for fold in result["splits"][split].values() for s in fold[policy]["scores"].values()]
    if field == "covered":
        count = f"{sum(s['covered'] for s in scores)} of {len(scores)}"
    else:
        count = f"{sum(s['found'] for s in scores)} of {sum(s['wanted'] for s in scores)}"
    return f"{percent(result['metrics'][split, policy, field])} ({count})"


def headroom(result):
    """1 - Cov(P4), with the unweighted number of repositories P4 does not cover."""
    scores = [s for fold in result["splits"][PRIMARY].values() for s in fold["P4"]["scores"].values()]
    return f"{percent(result['headroom'])} ({sum(not s['covered'] for s in scores)} of {len(scores)})"


def sample_differences(selected, groups):
    """Where the sample is not what section 3 expects. Reported, never a reason to stop."""
    found = []
    for case, (repositories, most_groups) in EXPECTED_SAMPLE.items():
        size, own = len(selected[case]), len(set(groups[case].values())) if groups else None
        upper = case == SETTINGS_CASE
        if size > repositories if upper else size != repositories:
            found.append(f"{case} has {size} repositories, expected {'up to ' if upper else ''}{repositories}")
        if own is not None and own > most_groups:
            found.append(f"{case} has {own} publisher groups, expected at most {most_groups}")
    return found


def reading_notes(main):
    """Section 8: limits on what a verdict says, shown beside the verdicts."""
    verdicts = [(case, r) for case, r in main if not r["verdict"].startswith("No verdict")]
    if not verdicts:
        return []
    out = [
        "", "**How to read the verdicts**", "",
        "- A verdict describes the sampled publisher groups. It is not a significance test.",
        "- “Little or no gain” describes the observed sample. It is not proof of the effect in the wider population.",
        "- Verdicts are never pooled across test cases.",
    ]
    # The derivation in section 8 holds for exactly this number of repositories.
    small = [case for case, r in verdicts if r["repositories"] == MIN_REPOSITORIES]
    if small:
        out.append(
            f"- {', '.join(small)}: with exactly {MIN_REPOSITORIES} repositories, {H1_MIN_GROUPS} newly covered publisher"
            " groups always give a gain of at least 11.1 points. The 10-point condition therefore never decides this"
            " verdict. “Supported” means only that learned permissions newly covered repositories from at least"
            f" {H1_MIN_GROUPS} publisher groups, and must not be presented as passing two separate hurdles.")
    return out


def zero_width_note(low, high):
    """Section 7: a zero-width interval carries this note wherever it is printed."""
    return "; zero width, which is not evidence of certainty" if low == high else ""


def summary(analyses, snapshot, data, test_data, labels, p4_files, scenarios):
    out = ["# Experiment 1: import coverage", ""]
    if test_data:
        out += ["**TEST OUTPUT from made-up data. These numbers are not results.**", ""]
    out += [
        "Import coverage only. This is not evidence of compatibility or security.", "",
        "Percentages give every publisher group equal weight. The counts in brackets are unweighted.", "",
        "## Main results (publisher hold-out)", "",
        "| Test case | Repositories | Groups | Cov(P1) | Cov(P4) | Headroom | Learned gain | Newly covered | H1 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    ai = rated_by_ai(data["decisions"])

    def differs(case, analysis):
        """Whether the H1 rule gives another outcome here than in the main analysis."""
        outcomes = [analyses[case, name]["verdict"].split(" (")[0] for name in (MAIN, analysis)]
        return outcomes[0] != outcomes[1]

    main = [(case, r) for (case, analysis), r in analyses.items() if analysis == MAIN]
    for case, r in main:
        changed = [name for c, name in analyses if c == case and differs(case, name)]
        note = f"; differs under: {', '.join(changed)}" if changed else ""
        if ai and case != SETTINGS_CASE:
            note += "; exploratory, see below"
        size = f"| {case} | {r['repositories']} | {r['groups']} |"
        if not r["splits"][PRIMARY]:
            out.append(f"{size} n/a | n/a | n/a | n/a | n/a | {r['verdict']} |")
            continue
        interval = ""
        if "gain" in r["intervals"]:
            low, high = r["intervals"]["gain"]
            interval = f" (95% interval {points(low)} to {points(high)}{zero_width_note(low, high)})"
        out.append(
            f"{size} {with_count(r, PRIMARY, 'P1', 'covered')} | {with_count(r, PRIMARY, 'P4', 'covered')}"
            f" | {headroom(r)} | {points(r['gain'])}{interval}"
            f" | {r['newly_covered']} in {r['newly_covered_groups']} groups | {r['verdict']}{note} |"
        )
    out += [
        "", "The Transformers settings case holds settings files, not models. Its verdict applies to settings files only.",
    ]
    if ai:
        out += ["", "**Link rule 4 was rated by two AI passes, not by two people as registered (Amendment 2). H1 outcomes"
                " of the model cases are therefore exploratory. The Transformers settings case does not use rule 4.**"]
    out += reading_notes(main)
    if scenarios:
        out += ["", "Hypothetical links are a separate, secondary analysis (section below). "
                + scenario_conclusion(scenarios)]
    out += [
        "", "## Other metrics", "",
        "| Test case | Cov(P4), leave-one-model-out (deliberately optimistic) | Leakage inflation, all groups | Leakage inflation, groups with 2 or more"
        " | Recall P1 | Recall P4 | P1 globals | P4 globals (min, median, max) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case, r in main:
        split = PRIMARY if r["splits"][PRIMARY] else SECONDARY
        entries = list(r["splits"][split].values())
        sizes = [e["P4"]["permissions"] for e in entries]
        recalls = [with_count(r, PRIMARY, p, "recall") for p in ("P1", "P4")]
        out.append(
            f"| {case} | {with_count(r, SECONDARY, 'P4', 'covered')} | {points(r.get('inflation'))}"
            f" | {points(r.get('inflation_larger'))} ({r.get('larger_groups', 0)} groups) | {recalls[0]} | {recalls[1]}"
            f" | {entries[0]['P1']['permissions']} | {min(sizes)}, {median(sizes):g}, {max(sizes)} |"
        )
    out += ["", "## 95% intervals (test cases with at least 20 publisher groups)", ""]
    rows = [
        f"| {case} | {metric} | {percent(low)} to {percent(high)}{zero_width_note(low, high)} |"
        for case, r in main for metric, (low, high) in r["intervals"].items()
    ]
    out += (["| Test case | Quantity | Interval |", "| --- | --- | --- |"] + rows) if rows else ["None."]
    out += [
        "", "## Sensitivity checks", "",
        "The H1 verdict comes from the main analysis only. These secondary results never replace it.", "",
        "| Test case | Analysis | Groups | Cov(P1) | Cov(P4) | Learned gain | H1 rule outcome | Changes the H1 outcome |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for (case, analysis), r in analyses.items():
        if analysis != MAIN and analyses[case, MAIN]["splits"][PRIMARY]:
            out.append(
                f"| {case} | {analysis} | {r['groups']} | {with_count(r, PRIMARY, 'P1', 'covered')}"
                f" | {with_count(r, PRIMARY, 'P4', 'covered')} | {points(r.get('gain'))}"
                f" | {r['verdict']} | {'**YES**' if differs(case, analysis) else 'no'} |"
            )
    if not any(analysis == PAIRS_LINKED for _, analysis in analyses):
        out += ["", "There are no unresolved pairs, so the secondary analysis that links them was not needed."]
    if scenarios is not None:
        out += scenario_section(scenarios)
    out += [
        "", "## Permissions P4 misses (publisher hold-out)", "",
        "The counting unit is one repository-permission pair. Counts per file are descriptive only.", "",
        "| Test case | Pairs | Same misses counted per file | Agreement | Cohen's kappa | Agreed causes, pairs"
        " | Agreed causes, per file |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for case in CASES:
        own = [key for key in p4_files if key[0] == case]
        if not own:
            continue
        row = f"| {case} | {len(own)} | {sum(p4_files[key] for key in own)}"
        if not labels:
            out.append(row + " | not labelled yet | | | |")
            continue
        observed, kappa = agreement([labels[key][:2] for key in own])
        by_pair, by_file = Counter(), Counter()
        for key in own:
            by_pair[labels[key][2]] += 1
            by_file[labels[key][2]] += p4_files[key]
        shown = [", ".join(f"{c} {n[c]}" for c in CAUSES if n[c]) for n in (by_pair, by_file)]
        out.append(f"{row} | {percent(observed)} ({observed * len(own)} of {len(own)})"
                   f" | {'undefined' if kappa is None else f'{float(kappa):.2f}'} | {shown[0]} | {shown[1]} |")
    out += ["", "## Repository pairs left unresolved by the AI ratings (link rule 4)" if ai
            else "## Repository pairs the labellers could not agree on (link rule 4)", ""]
    pairs = unresolved_pairs(data["decisions"], data["links"], data["groups"])
    if pairs:
        out += [
            "These pairs are not linked by rule 4. If one is really a copy of the other and they are in different"
            " groups, publisher hold-out coverage may be too high.", "",
            "| Test case | Repository A | Repository B | Same group for another reason |", "| --- | --- | --- | --- |",
        ]
        out += [f"| {case} | {a} | {b} | {'yes' if together else 'no'} |" for case, a, b, together in pairs]
    else:
        out.append("None.")
    sample = {r for repositories in data["selected"].values() for r in repositories}
    failed = sorted(r for r in sample if snapshot.get(r, {}).get("status") != "ok")
    cards = sorted(
        r for r in sample - set(failed)
        if not snapshot[r].get("card") and snapshot[r].get("card_status") != "no README.md"
    )
    traced = defaultdict(set)
    for repositories in data["selected"].values():
        for r, files in repositories.items():
            traced[r] |= set(files)
    differed = sum(d["decision_labeller_1"] != d["decision_labeller_2"] for d in data["decisions"])
    unhashed = sorted(
        r for r in sample - set(failed)
        if any(not f["sha256"] and bare_name(f["path"]) in traced[r] for f in snapshot[r]["files"])
    )
    out += ["", "## Exclusions", "", "Every excluded row or file is listed in `data/exclusions.csv`.", ""]
    reasons = Counter(
        "repeats an earlier row with the same traces" if reason.startswith("repeats line") else reason
        for *_, reason in data.get("exclusions", []))
    if reasons:
        out += ["| Reason | Entries |", "| --- | --- |"]
        out += [f"| {reason} | {count} |" for reason, count in sorted(reasons.items())]
    else:
        out.append("None.")
    differences = [] if test_data else sample_differences(data["selected"], data["groups"])
    out += [
        "", "## Gaps and limitations", "",
        f"- Hugging Face record unavailable for {len(failed)} of {len(sample)} repositories"
        + (": " + ", ".join(failed) if failed else "") + ".",
        f"- Model card could not be read for {len(cards)} repositories" + (": " + ", ".join(cards) if cards else "") + ".",
        f"- No SHA-256 for an eligible file in {len(unhashed)} repositories"
        + (": " + ", ".join(unhashed) if unhashed else "") + ".",
        f"- Link rule 4: {len(data['decisions'])} statements "
        + (f"rated by two AI passes, not by people. They differed on {differed}." if ai
           else f"judged by two labellers, who first disagreed on {differed}."),
        "- Possible missing traces are in `possible_missing_traces.csv`. They do not change any figure above.",
        "- The trace file holds no builtins or invocations, so coverage may be overstated.",
        "- Sample compared with section 3 of the preregistration: "
        + ("not checked for made-up data" if test_data else "; ".join(differences) or "as expected") + ".",
        "- Changes after approval are listed with their dates in `pilot/amendments.md`.", "",
    ]
    return "\n".join(out)


# ---- Command line -----------------------------------------------------------


def load_policy(path):
    lists = list(json.loads(path.read_text(encoding="utf-8")).values())
    if len(lists) != 1:
        raise Stop(f"{path} should hold exactly one policy")
    return set(lists[0]["globals"])


def read_csv(path, header):
    """Rows as dictionaries, or None if the file does not exist yet."""
    if not path.exists():
        return None
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    if tuple(reader.fieldnames or ()) != header:
        raise Stop(f"{path.name} must have exactly these columns: {', '.join(header)}")
    if any(None in row or None in row.values() for row in rows):
        raise Stop(f"{path.name} has a row with too many or too few columns")
    return rows


def check_frozen_inputs(trace, snapshot_trace_hash):
    if sha256(trace) != TRACE_SHA256:
        raise Stop("This is not the frozen trace file")
    if snapshot_trace_hash != TRACE_SHA256:
        raise Stop("The Hugging Face snapshot was made from another trace file")


def check_frozen_counts(counts):
    if (counts["rows"], counts["identical"], counts["conflicting"]) != (
        TRACE_ROWS, IDENTICAL_REPEATS, CONFLICTING_REPEATS,
    ):
        raise Stop("Row or repeat counts differ from section 4; correct the reading first")


def check_final_p1(path):
    record = json.loads(path.with_suffix(".provenance.json").read_text(encoding="utf-8"))
    if record["status"] != "final" or record["policy_sha256"] != sha256(path.read_bytes()):
        raise Stop("P1 is a test export, or was changed after export")
    if record["torch_version"].split("+")[0] != P1_TORCH or record["entries_from_pytorch"] != P1_ENTRIES:
        raise Stop(f"P1 must hold the {P1_ENTRIES} entries of PyTorch {P1_TORCH}")
    if len(load_policy(path)) != record["entries_total"]:
        raise Stop("P1 does not hold the number of entries in its record")


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("prepare", "run"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test-data", action="store_true")
    mode.add_argument("--approved-run", action="store_true")
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--core59", type=Path, help="evaluation/weights-only/weightsonly.json (run only)")
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args(arguments)
    if args.command == "run" and not args.core59:
        parser.error("run needs --core59")

    pilot = args.pilot.resolve()
    trace = args.trace.read_bytes()
    if args.test_data and sha256(trace) == TRACE_SHA256:
        raise Stop("This is the real trace file, not test data")
    snapshot_hash, snapshot = load_snapshot(pilot / "data/hf_snapshot")
    if args.approved_run:
        check_frozen_inputs(trace, snapshot_hash)
    decisions = read_decisions(pilot / "data/rule4_decisions.csv")
    log = pilot / "data/unreadable_rows.csv"
    try:
        prepared, data = prepared_files(trace, snapshot, decisions)
    except UnreadableRow as error:
        write_file(log, csv_bytes(("line", "repository", "reason"), [error.row]))
        raise
    log.unlink(missing_ok=True)  # an entry left by an earlier, corrected attempt
    if args.approved_run:
        check_frozen_counts(data["counts"])
    unvisited = {r for s in data["selected"].values() for r in s} - set(snapshot)
    if unvisited:
        raise Stop(f"The snapshot never visited {len(unvisited)} repositories, such as {min(unvisited)}")

    if args.command == "prepare":
        write_outputs(pilot, prepared)
        for case in CASES:
            line = f"{case}: {len(data['selected'][case])} repositories"
            if "groups" in data:
                line += f", {len(set(data['groups'][case].values()))} publisher groups"
            print(line)
        if args.approved_run:
            differences = sample_differences(data["selected"], data.get("groups"))
            print("Compared with section 3: " + ("; ".join(differences) or "as expected"))
        if "groups" not in data:
            print(f"Decide the {len(data['candidates'])} statements in rule4_candidates.csv, save them as "
                  "rule4_decisions.csv with these columns added, then run prepare again: "
                  + ", ".join(DECISION_HEADER[5:]))
        return

    if "groups" not in data:
        raise Stop("Rule 4 has not been decided")
    for name, content in prepared.items():
        if not (pilot / name).exists() or (pilot / name).read_bytes() != content:
            raise Stop(f"{name} is missing or differs from what the inputs give; run prepare again")
    p1_path, script = pilot / "policies/p1_core.json", Path(__file__).resolve()
    commit = None
    policies = [p1_path, args.core59.resolve()]
    inputs = [args.trace.resolve(), script, script.with_name("repro.py")]
    inputs += data_files(pilot, "exp1")
    core, core59 = load_policy(p1_path), load_policy(args.core59)
    if args.approved_run:
        check_final_p1(p1_path)
        if len(core59) != CORE59_ENTRIES:
            raise Stop(f"The sensitivity file should hold {CORE59_ENTRIES} entries, found {len(core59)}")
        inputs += [p1_path.with_suffix(".provenance.json"), pilot / "preregistration.md"]
        commit = check_committed(pilot, inputs + policies)

    results = result_files(
        data, core, core59, snapshot, args.test_data,
        read_csv(pilot / "data/cause_labels.csv", LABEL_KEY + LABELS),
    )
    write_outputs(pilot, results)
    update_manifest(
        pilot, "exp1", test_data=args.test_data, commit=commit, inputs=inputs, policies=policies,
        outputs=[pilot / name for name in results], environment=environment(),
    )
    print(f"Wrote {len(results)} result files and manifest.json in {pilot}")
    if args.approved_run:
        print("Before any author opens the results: points 18 to 21 must be resolved by a dated amendment"
              " in pilot/amendments.md (section 11).")


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
