#!/usr/bin/env python3
"""Experiment 2 without the human labelling of link rule 4 (Amendment 9, exploratory).

  groups  Check the traces, apply the exclusions, and write both sets of links and groups
          to data/exp2/first/. No coverage.
  run     Check that everything is committed, then calculate coverage in both ways and
          write results/exp2-first/. Gives no decision, interval or test.

  python3 exp2_first.py groups --approved-run
  python3 exp2_first.py run --approved-run --core59 ../evaluation/weights-only/weightsonly.json

"Fewest links" are link rules 1 to 3. "Most links" adds one link for every statement on the rule 4
list. Any answers of two people to that list lie between the two, so for each repository "in every
case" and "at most" are limits. For the means over groups they are not.
All rules come from exp1.py, exp2.py and exp2_settings.py, which this script does not change.
"""

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

import exp1
import exp2
import exp2_settings as rules
import exp2_trace
from repro import Stop, check_committed, data_files, environment, sha256, update_manifest, write_outputs

AMENDMENT = 9
FEWEST, MOST = WAYS = ("fewest links", "most links")
FOLDER, RESULTS = "data/exp2/first", "results/exp2-first"
POLICIES = ("P1", "P2", "P3", "P4", "P5", "P6", "C1")
MAIN, CORE59, SHORT = "main", "59-entry core", "without the yolov5 prefix"
MODELS = ("flair", "pyannote", "yolov5", "ultralytics")
PREFIXES = ("yolov5.models.", "yolov5.utils.")
LINK_HEADER = ("calculation", "test_case", "repository_a", "repository_b", "rule", "evidence")
GROUP_HEADER = ("calculation", "test_case", "repository", "publisher", "group")


# ---- Data and both sets of links ----------------------------------------------------


def load(pilot, approved, command):
    """The checks of exp2.py, without rule 4 decisions. Returns (data, traces)."""
    folder = pilot / "data/exp2"
    listing_bytes, trace_bytes = (folder / "repositories.json").read_bytes(), (folder / "traces.jsonl").read_bytes()
    listing, record = json.loads(listing_bytes), json.loads((folder / "traces.provenance.json").read_text(encoding="utf-8"))
    if record["traces_sha256"] != sha256(trace_bytes):
        raise Stop("traces.jsonl changed after tracing")
    if approved:
        if listing["status"] != "final" or record["status"] != "final":
            raise Stop("The listing or the traces are test data")
        if record["tracer_sha256"] != sha256(Path(exp2_trace.__file__).read_bytes()):
            raise Stop("The traces were made with another version of exp2_trace.py")
        rules.check_amendment((pilot / "amendments.md").read_text(encoding="utf-8"), AMENDMENT)
    elif "final" in (listing["status"], record["status"]):
        raise Stop("This is real data, not test data")
    if not (folder / "hf_snapshot/cards").is_dir():
        raise Stop("The model cards are missing. Get them with exp2_cards.py fetch")
    digest, snapshot = exp1.load_snapshot(folder / "hf_snapshot")
    if digest != sha256(listing_bytes):
        raise Stop("The Hugging Face snapshot was made from another listing")
    if (folder / "rule4_decisions.csv").exists():
        raise Stop("People have decided rule 4. Use exp2.py")
    settings, collected = rules.load(pilot, approved, "prepare" if command == "groups" else "run"), listing.get("libraries", ())
    if settings["suspicious_files"] == "set-aside":
        raise Stop("This script does not set repositories aside")
    if collected:
        rules.check_collected(collected, settings)
    traces = [json.loads(line) for line in trace_bytes.decode("utf-8").splitlines()]
    exp2.check_same_files(traces, snapshot)
    prepared, data = exp2.prepared_files(listing["repositories"], traces, snapshot, None, settings, collected)
    repositories = {case: own for case, own in data["everything"].items() if own}
    unvisited = {r for own in repositories.values() for r in own} - set(snapshot)
    if unvisited:
        raise Stop(f"The snapshot never visited {len(unvisited)} repositories, such as {min(unvisited)}")
    hashed, links = exp2.with_traced_hashes(snapshot, traces), {FEWEST: [], MOST: []}
    for case, own in repositories.items():
        links[FEWEST] += [link for link in exp1.automatic_links(case, {r: exp2.bare(f) for r, f in own.items()}, hashed)
                          if not (link[3] == "2" and link[4] in rules.EXTRA_GENERIC.get(case, ()))]
    listed = {(case, *sorted((a, b), key=str.lower), "4, listed and not decided", f"{source}: {evidence}")
              for case, a, b, source, evidence in data["candidates"]}
    links[FEWEST] = sorted(set(links[FEWEST]))
    links[MOST] = sorted({*links[FEWEST], *listed})
    data.update(repositories=repositories, links=links, groups={
        way: {case: exp1.build_groups(own, [k for k in links[way] if k[0] == case]) for case, own in repositories.items()}
        for way in WAYS})
    left_out = {*data["gone"], *(i[0] for i in data["untraceable"])}
    data["official_left_out"] = sorted({*listing.get("official_left_out", ()), *(
        r for r in left_out if exp1.publisher(r) in {p for names in rules.OFFICIAL.values() for p in names})})
    data["files"] = {f"{FOLDER}/{name.rsplit('/', 1)[1]}": prepared[name] for name in (
        "data/exp2/clean_traces.jsonl", "data/exp2/exclusions.csv", "data/exp2/rule4_candidates.csv", "data/exp2/untraceable.csv")
        if name in prepared}
    data["files"][f"{FOLDER}/links.csv"] = exp1.csv_bytes(LINK_HEADER, [(way, *link) for way in WAYS for link in links[way]])
    data["files"][f"{FOLDER}/groups.csv"] = exp1.csv_bytes(GROUP_HEADER, [
        (way, case, r, exp1.publisher(r), group) for way in WAYS for case in sorted(repositories)
        for r, group in sorted(data["groups"][way][case].items(), key=lambda item: item[0].lower())])
    return data


# ---- Coverage in both ways ------------------------------------------------------------


def shorten(policy):
    """Exploratory Addition 1, B.3: a leading "yolov5." is removed before models. and utils."""
    return frozenset((kind, name[len("yolov5."):] if name.startswith(PREFIXES) else name) for kind, name in policy)


def one_way(repositories, groups, links, core, static):
    """One calculation: covered repositories, means over groups, and what P6 adds to P4."""
    folds = exp2.score_split(repositories, groups, links, core, static, exp2.PRIMARY)
    if not folds:  # a single group: nothing is left to learn from
        fixed = exp2.fold_policies(core, static, {}, groups)
        policies = {next(iter(groups.values())): fixed}
        covered = {p: None if fixed[p] is None else {r for r, f in repositories.items() if all(x <= fixed[p] for x in f.values())}
                   for p in POLICIES}
        added = [] if fixed["P6"] is None else [exp2.kind_count(fixed["P6"] - fixed["P4"], k) for k in exp2.KINDS]
        added = [tuple(added)] if added else []
    else:
        policies = folds
        covered = {p: None if any(fold[p] is None for fold in folds.values()) else
                   {r for fold in folds.values() for r, s in fold[p]["scores"].items() if s["covered"]} for p in POLICIES}
        added = [tuple(fold["P6"]["cost"][k] for k in exp2.KINDS) for fold in folds.values() if fold["P6"] is not None]

    def mean(names):
        parts = {}
        for r in repositories:
            parts.setdefault(groups[r], []).append(r in names)
        return sum(Fraction(sum(v), len(v)) for v in parts.values()) / len(parts)

    out = {"groups": len(policies), "covered": covered, "added": added,
           "mean": {p: None if names is None else mean(names) for p, names in covered.items()}}
    for name, better in (("rescue by P6", "P6"), ("rescue by C1", "C1")):
        out["mean"][name] = None if covered[better] is None else mean(covered[better] - covered["P4"])
    return out


def limits(few, many):
    """{row: (repositories in every case, repositories at most)}. few and many are the covered sets."""
    out = {}
    for p in POLICIES:
        out[p] = None if few[p] is None else (few[p] & many[p], few[p] | many[p])
        if out[p] and not many[p] <= few[p]:
            raise Stop(f"{p}: more links gave more coverage. This cannot happen, so the calculation is wrong")
    for name, better in (("rescue by P6", "P6"), ("rescue by C1", "C1")):
        out[name] = None if few[better] is None else (many[better] - few["P4"], few[better] - many["P4"])
    return out


def calculate(data, policies):
    """{(analysis, test case): {way: one_way(...)}}"""
    results = {}
    for analysis, core, static in ((MAIN, policies["core"], policies["static"]), (CORE59, policies["core59"], policies["static59"]),
                                   (SHORT, policies["core"], policies["static"])):
        for case, own in data["repositories"].items():
            fixed = static.get(case, {})
            if analysis == SHORT:
                if case not in MODELS:
                    continue
                own = {r: {f: shorten(wanted) for f, wanted in files.items()} for r, files in own.items()}
                core = shorten(core)
                fixed = {p: v if v is None else shorten(v) if p != "C1" else
                         sorted({name for _, name in shorten(("global", n) for n in v)}) for p, v in fixed.items()}
            results[analysis, case] = {way: one_way(
                own, data["groups"][way][case], [k for k in data["links"][way] if k[0] == case], core, fixed) for way in WAYS}
    return results


# ---- Files ----------------------------------------------------------------------------------


def number(value):
    return "" if value is None else f"{float(value):.6f}"


def result_files(data, results, seen, missing, test):
    count, single, means, added = [], [], [], []
    for (analysis, case), both in results.items():
        found = limits(both[FEWEST]["covered"], both[MOST]["covered"])
        own = set(data["repositories"][case])
        for part, members in (("all", own), ("in Experiment 1", {r for r in own if r.lower() in seen}),
                              ("not in Experiment 1", {r for r in own if r.lower() not in seen})):
            for row, sets in found.items():
                sure, most = sets or (None, None)
                count.append((analysis, case, part, len(members), row, *(["", "", "", ""] if sets is None else [
                    len(sure & members), len(most & members), len({exp1.publisher(r) for r in sure & members}),
                    len({exp1.publisher(r) for r in most & members})])))
        for way in WAYS:
            means += [(analysis, case, way, both[way]["groups"], row, number(v)) for row, v in both[way]["mean"].items()]
            for i, kind in enumerate(exp2.KINDS):
                values = [a[i] for a in both[way]["added"]]
                added.append((analysis, case, way, kind, *((min(values), max(values)) if values else ("", ""))))
        for r in sorted(own, key=str.lower):
            single.append((analysis, case, r, *(data["groups"][way][case][r] for way in WAYS), *(
                "" if both[way]["covered"][p] is None else "yes" if r in both[way]["covered"][p] else "no"
                for p in POLICIES for way in WAYS)))
    csv = exp1.csv_bytes
    return {
        f"{RESULTS}/limits.csv": csv(("analysis", "test_case", "part", "repositories", "row", "in_every_case", "at_most",
                                      "publishers_in_every_case", "publishers_at_most"), count),
        f"{RESULTS}/means.csv": csv(("analysis", "test_case", "calculation", "publisher_groups", "row", "mean_over_groups"), means),
        f"{RESULTS}/added_permissions.csv": csv(("analysis", "test_case", "calculation", "kind", "fewest_in_a_fold", "most_in_a_fold"), added),
        f"{RESULTS}/repositories.csv": csv(("analysis", "test_case", "repository", "group_fewest_links", "group_most_links", *(
            f"{p}, {way}" for p in POLICIES for way in WAYS)), single),
        f"{RESULTS}/summary.md": summary(data, count, means, added, missing, test).encode("utf-8"),
    }


def summary(data, count, means, added, missing, test):
    out = [*(["**MADE-UP TEST DATA. Not a result.**", ""] if test else []),
           "# Experiment 2 without link rule 4 (exploratory)", "",
           "**H2 was not tested as registered.** Link rule 4 needs two people and was not carried out (Amendment 9)."
           " No Experiment 2 decision is given, and no interval or test.", "",
           "Everything was calculated twice: with the fewest links (rules 1 to 3) and with the most (also every pair on the"
           " rule 4 list). “In every case” holds whatever two people would have answered to that list. “At most” is the largest"
           " number that any answers could give, and it may not be reachable. A relationship that the list missed is not covered.", ""]
    cases = [c for c in (*MODELS, exp1.SETTINGS_CASE) if c in data["repositories"]]
    for analysis in (MAIN, CORE59, SHORT):
        table = {(c[1], c[4]): c for c in count if c[0] == analysis and c[2] == "all"}
        if not table:
            continue
        out += [f"## Repositories covered and rescued, exploratory: {analysis}", "",
                "In every case / at most.", "", "| Test case | Repositories | " + " | ".join((*POLICIES, "Rescued by P6", "Rescued by C1")) + " |",
                "| --- |" + " ---: |" * (len(POLICIES) + 3)]
        for case in cases:
            if (case, "P1") in table:
                cells = [table[case, row] for row in (*POLICIES, "rescue by P6", "rescue by C1")]
                out.append(f"| {case} | {cells[0][3]} | " + " | ".join(
                    "not available" if c[5] == "" else f"{c[5]} / {c[6]}" for c in cells) + " |")
        out.append("")
    table = {(c[1], c[2], c[4]): c for c in count if c[0] == MAIN}
    out += ["## Statements about this sample, exploratory", ""]
    for case in cases:
        c = table[case, "all", "rescue by P6"]
        out.append(f"- {case}: " + ("P6 could not be made, so rescue is unknown." if c[5] == "" else
                   f"Of the {c[3]} repositories, P6 covered {c[5]} that P4 missed, from {c[7]} publishers, whatever the answers would"
                   f" have been, and at most {c[6]}." + (" Both calculations are the same, because rule 4 does not apply here."
                                                   if case == exp1.SETTINGS_CASE else "")))
    out += ["", "## Repositories that were already in Experiment 1, exploratory", "",
            "| Test case | Part | Repositories | P4 | Rescued by P6 |", "| --- | --- | ---: | ---: | ---: |"]
    for case in cases:
        for part in ("in Experiment 1", "not in Experiment 1"):
            a, b = table[case, part, "P4"], table[case, part, "rescue by P6"]
            out.append(f"| {case} | {part} | {a[3]} | {a[5]} / {a[6]} | " + ("not available" if b[5] == "" else f"{b[5]} / {b[6]}") + " |")
    out += ["", "## Means over publisher groups, exploratory", "",
            "These two values are **not limits**: other answers can give a mean outside them.", "",
            "| Test case | Calculation | Groups | P1 | P4 | P5 | P6 | Rescue by P6 |", "| --- | --- | ---: |" + " ---: |" * 5]
    table = {m[1:3] + (m[4],): m for m in means if m[0] == MAIN}
    for case in cases:
        for way in WAYS:
            out.append(f"| {case} | {way} | {table[case, way, 'P1'][3]} | " + " | ".join(
                "not available" if table[case, way, row][5] == "" else f"{100 * float(table[case, way, row][5]):.1f}%"
                for row in ("P1", "P4", "P5", "P6", "rescue by P6")) + " |")
    out += ["", "With one group nothing can be learned, and P4 equals P1.", "",
            "## Permissions that P6 adds to P4, exploratory", "", "Lowest and highest number over the held-out groups.", "",
            "| Test case | Calculation | Imports | Calls |", "| --- | --- | ---: | ---: |"]
    table = {a[1:4]: a for a in added if a[0] == MAIN}
    for case in cases:
        for way in WAYS:
            out.append(f"| {case} | {way} | " + " | ".join(
                "not available" if table[case, way, k][4] == "" else f"{table[case, way, k][4]} to {table[case, way, k][5]}" for k in exp2.KINDS) + " |")
    untraced = {}
    for r, case, *_ in data["untraceable"]:
        untraced.setdefault(case, set()).add(r)
    out += ["", "## Gaps and limitations", "",
            "- Policies that do not exist: " + ("; ".join(missing) or "none") + ". For the settings case, see Amendment 9, part J.",
            "- Repositories left out because a file could not be fully traced: "
            + ("; ".join(f"{c} {len(v)}" for c, v in sorted(untraced.items())) or "none") + ".",
            "- Repositories left out because they could no longer be reached: " + (", ".join(data["gone"]) or "none") + ".",
            "- Repositories of the settings case that could not be reached: " + (", ".join(data["unreachable"]) or "none") + ".",
            "- Official repositories left out: " + (", ".join(data["official_left_out"]) or "none")
            + ". A link through them is missing in both calculations.",
            "- Repositories without a readable model card: " + (", ".join(data["cards_unread"]) or "none") + ". Their card adds nothing to the rule 4 list.",
            "- No causes of missing permissions were labelled (Amendment 9, part I), so “too narrow” is not reported.",
            "- Coverage compares names. It does not show that a model loads or that an attack is blocked.",
            "- The settings case was already seen in Experiment 1 and is supporting evidence only.", ""]
    return "\n".join(out)


# ---- Command line ----------------------------------------------------------------------------


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("groups", "run"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test-data", action="store_true")
    mode.add_argument("--approved-run", action="store_true")
    parser.add_argument("--core59", type=Path, help="evaluation/weights-only/weightsonly.json (run only)")
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args(arguments)
    if args.command == "run" and not args.core59:
        parser.error("run needs --core59")
    pilot = args.pilot.resolve()
    data = load(pilot, args.approved_run, args.command)
    if args.command == "groups":
        write_outputs(pilot, data["files"])
        for case, own in sorted(data["repositories"].items()):
            print(f"{case}: {len(own)} repositories, publisher groups: "
                  + ", ".join(f"{len(set(data['groups'][way][case].values()))} with the {way}" for way in WAYS))
        return
    for name, content in data["files"].items():
        if not (pilot / name).exists() or (pilot / name).read_bytes() != content:
            raise Stop(f"{name} is missing or differs from what the inputs give; run groups again")
    here, core_path = Path(__file__).resolve().parent, pilot / "policies/p1_core.json"
    seen_path = pilot / "data/traces.jsonl"
    inputs = [here / n for n in ("exp1.py", "exp2.py", "exp2_first.py", "exp2_policies.py", "exp2_settings.py", "exp2_trace.py", "repro.py")]
    inputs += [*data_files(pilot, "exp2"), seen_path]
    policy_files = [core_path, args.core59.resolve()] + [
        p for n in ("p2", "p3", "p5", "p5_59", "c1") for p in sorted((pilot / "policies" / n).rglob("*")) if p.is_file()]
    commit = None
    if args.approved_run:
        exp1.check_final_p1(core_path)
        inputs += [core_path.with_suffix(".provenance.json"), pilot / "preregistration.md", pilot / "amendments.md"]
        # The model cards are not in the repository (Data Note 1). load() has compared each with its committed SHA-256.
        cards = pilot / "data/exp2/hf_snapshot/cards"
        commit = check_committed(pilot, [p for p in inputs + policy_files if cards not in p.parents])
    settings = rules.load(pilot, args.approved_run, "run")
    static, static59, _ = exp2.load_static(pilot, core_path, args.core59, args.approved_run, settings)
    if not any("P5" in own for own in static59.values()):
        raise Stop("The policies with the 59-entry core were never generated")
    missing = []
    for case, library in exp2.static_names(settings).items():
        if case in data["repositories"]:
            for policy in ("P2", "P3", "P5", "C1"):
                if policy not in static.get(case, {}) and policy != "C1" and case != exp1.SETTINGS_CASE:  # not the same as missing after 5 attempts
                    raise Stop(f"{policy} was never generated for {library}")
                if static.get(case, {}).get(policy) is None:
                    missing.append(f"{policy} for {case}")
    results = calculate(data, {"core": exp2.load_policy(core_path), "core59": exp2.load_policy(args.core59),
                               "static": static, "static59": static59})
    seen = {json.loads(line)["repository"].lower() for line in seen_path.read_text(encoding="utf-8").splitlines()}
    files = result_files(data, results, seen, missing, args.test_data)
    write_outputs(pilot, files)
    update_manifest(pilot, "exp2", test_data=args.test_data, commit=commit, inputs=inputs, policies=policy_files,
                    outputs=[pilot / name for name in files], environment=environment(),
                    extra={"analysis": "Amendment 9, exploratory, without link rule 4. No Experiment 2 decision."})
    print(f"Written to {RESULTS}/. Exploratory: H2 was not tested as registered.")


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
