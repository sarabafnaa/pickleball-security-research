#!/usr/bin/env python3
"""Experiment 3: the report, from the result files only.

  python3 exp3_report.py template --out FILE.md
      The report with every result marked PENDING. Nothing is read.
  python3 exp3_report.py fill --repeat CLEAN_COPY/pilot --out FILE.md
      The same report with the results of an approved run. It writes nothing unless the
      result files still have their recorded SHA-256, a second report from a clean copy gave
      the same files, and check_exp3.py finds no difference.

With --test-data, fill accepts made-up results only and marks every page as a test.
"""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import check_exp3
import exp3_rules as rules
import repro
from repro import Stop

PENDING = "PENDING"
MARK = "**TEST, MADE-UP DATA. These numbers are not results.**"
SHOWN = ("P4", "P6")
CAUSES = (rules.BY_STAND_IN, rules.BY_REFUSAL, rules.ON_STAND_IN, rules.UNDETERMINED, rules.BY_OTHER)


def read(pilot, name):
    with open(pilot / name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def table(header, rows):
    clean = lambda v: str(v).replace("|", "\\|").replace("\n", " ")
    return "\n".join(["| " + " | ".join(header) + " |", "|" + " --- |" * len(header),
                      *("| " + " | ".join(clean(v) for v in row) + " |" for row in rows)])


def percent(value):
    return "n/a" if value is None else f"{100 * value:.1f}%"


class Results:
    """Everything the report shows, read from the files of one run."""

    def __init__(self, pilot):
        self.h3 = json.loads((pilot / "results/exp3/h3.json").read_text(encoding="utf-8"))
        self.groups = read(pilot, "results/exp3/h3_groups.csv")
        self.loads = read(pilot, "results/exp3/loads.csv")
        self.failures = read(pilot, "results/exp3/infrastructure_failures.csv")
        self.security = read(pilot, "results/exp3/security.csv")
        self.times = read(pilot, "results/exp3/load_times.csv")
        self.sample, self.skips = read(pilot, "data/h3_sample.csv"), read(pilot, "data/h3_skips.csv")
        self.overlap = {r["repository"]: r for r in read(pilot, "data/h3_overlap.csv")}
        self.selection = read(pilot, "data/h3_selection.csv")
        self.training = read(pilot, "results/exp3/training.csv")
        self.config = json.loads((pilot / "data/exp3_config.json").read_text(encoding="utf-8"))
        self.entry = repro.read_manifest(pilot)["experiments"]["exp3"]

    def last(self, policy):
        """The final attempt of every model under one policy: {repository: [rows]}."""
        found = {}
        for row in self.loads:
            if row["policy"] == policy:
                kept = found.setdefault(row["repository"], [])
                if kept and int(row["attempt"]) > int(kept[0]["attempt"]):
                    kept.clear()
                if not kept or row["attempt"] == kept[0]["attempt"]:
                    kept.append(row)
        return found

    def statuses(self, policy):
        return Counter(rules.model_status([r["status"] for r in rows]) for rows in self.last(policy).values())

    def causes(self, policy):
        """Why failed loads failed: one count for each file with a failed load."""
        count = Counter()
        for rows in self.last(policy).values():
            for row in rows:
                if row["status"] == rules.FAILED:
                    count["inference" if row["reason"].startswith("inference failed") else "opening",
                          next((c for c in CAUSES if c + ":" in row["reason"]), "no policy")] += 1
        return count

    def failed_then_loaded(self):
        early = {(r["repository"], r["policy"], r["file"]) for r in self.loads if r["status"] == rules.FAILED}
        return sum((repository, policy, row["file"]) in early for policy in {r["policy"] for r in self.loads} - {"none"}
                   for repository, rows in self.last(policy).items() for row in rows if row["status"] in (rules.CLEAN, rules.WITH_STAND_INS, rules.LOADS))

    def disagreements(self):
        rows = []
        for group in self.groups:
            for policy in ("p4", "p6"):
                loads = group["status_" + policy] != rules.FAILED
                if group["counted_as"] == "primary" and loads != (group["covered_" + policy] == "yes"):
                    reason = next((r["reason"] for r in self.last(policy.upper())[group["repository"]] if r["reason"]), "")
                    rows.append((policy.upper(), group["group"], group["repository"], group["covered_" + policy], group["status_" + policy], reason))
        return sorted(rows)


def registered_results(policy, second, show):
    return [
        "## 6. Statistical results", "",
        table(("Quantity", *SHOWN), [
            ("Verdict", *policy(lambda r: r["verdict"])),
            ("Verdict of the registered rule", *policy(lambda r: r["registered_verdict"])),
            ("D, groups that disagree", *policy(lambda r: f"{r['disagree']} of {r['n']}")),
            ("D, share", *policy(lambda r: percent(r["disagree"] / r["n"] if r["n"] else None))),
            ("Fisher's exact test, one-sided p", *policy(lambda r: "n/a" if r["fisher_p"] is None else f"{r['fisher_p']:.4g}")),
            ("Conservative D", *policy(lambda r: f"{r['conservative_disagree']} of {r['conservative_n']}")),
            ("Models that load with stand-ins", *policy(lambda r: r["with_stand_ins"])),
            ("Notes", *policy(lambda r: "; ".join(r["notes"]) or "none")),
        ]), "",
        "P4 and P6 were tested on the same models. Their results are related and are not pooled.", "",
        "The same calculation with loads that our own time, memory, process or disk limit stopped counted as failed loads. It is"
        " descriptive and replaces no verdict. If a verdict differs, both are named wherever H3 is reported:", "",
        table(("Quantity", *SHOWN), [
            ("Verdict would be", *second(lambda r: r["verdict"])),
            ("Verdict differs", *(show(lambda f, p=p: "YES" if p in f.h3["limits_as_failed"]["verdicts_differ"] else "no") for p in SHOWN)),
            ("Groups put back", *(show(lambda f: len(f.h3["limits_as_failed"]["put_back"])) for p in SHOWN)),
            ("D, groups that disagree", *second(lambda r: f"{r['disagree']} of {r['n']}")),
            ("Exact one-sided 95% limits of D, lower / upper", *second(lambda r: f"{percent(r['lower'])} / {percent(r['upper'])}")),
            ("Fisher's exact test, one-sided p", *second(lambda r: "n/a" if r["fisher_p"] is None else f"{r['fisher_p']:.4g}")),
            ("Conservative D and its upper limit", *second(lambda r: f"{r['conservative_disagree']} of {r['conservative_n']}, {percent(r['conservative_upper'])}")),
        ]), "",
        "## 7. Confidence limits", "",
        table(("Exact one-sided 95% limit", *SHOWN), [
            ("Lower limit of D", *policy(lambda r: percent(r["lower"]))), ("Upper limit of D", *policy(lambda r: percent(r["upper"]))),
            ("Upper limit of the conservative D", *policy(lambda r: percent(r["conservative_upper"]))),
            ("The same if all excluded groups counted as disagreements (changes no verdict)", *policy(lambda r: percent(r["visibility"]["left_out"]["upper"]))),
        ]), "",
        "\"Supported\" needs both upper limits below 10% and p below 0.05. \"Not supported\" needs the lower limit above 10%."
        " Everything else is inconclusive. With fewer than 29 groups, \"supported\" is impossible.", ""]


def exploratory_results(policy, second, show):
    """Amendment 9, F.2: counts only."""
    count = lambda r, kind="": f"{r[kind + 'disagree']} of {r[kind + 'n']}"
    return [
        "## 6. Coverage and loading, counts only", "",
        "No verdict, test, interval or limit is given. The number of groups in which coverage and loading disagree:", "",
        table(("Quantity", *SHOWN), [
            ("D, groups that disagree", *policy(count)),
            ("Conservative D, also counting files that the enforcer did not process", *policy(lambda r: count(r, "conservative_"))),
            ("Models that load with stand-ins", *policy(lambda r: r["with_stand_ins"])),
            ("Notes", *policy(lambda r: "; ".join(r["notes"]) or "none")),
        ]), "",
        "P4 and P6 were tested on the same models. Their results are related and are not pooled.", "",
        "## 7. The same counts with groups put back", "",
        table(("Quantity", *SHOWN), [
            ("Groups put back because our own time, memory, process or disk limit stopped a load, counted as failed", *[show(lambda f: len(f.h3["limits_as_failed"]["put_back"]))] * len(SHOWN)),
            ("D with them", *second(count)),
            ("Conservative D with them", *second(lambda r: count(r, "conservative_"))),
            ("Conservative D if all excluded groups counted as disagreements", *policy(lambda r: count(r["visibility"]["left_out"]))),
        ]), ""]


def report(found=None, test=False, exploratory=False):
    """found is None for the template. Every result goes through show(), so the template
    cannot contain one."""
    show = lambda get: PENDING if found is None else get(found)
    policy = lambda get: [show(lambda f, p=p: get(f.h3["policies"][p])) for p in SHOWN]
    second = lambda get: [show(lambda f, p=p: get(f.h3["limits_as_failed"]["policies"][p])) for p in SHOWN]
    exploratory = bool(found.h3.get("exploratory")) if found else exploratory
    out = ["# Experiment 3: real loading" + (" (exploratory)" if exploratory else ""), ""]
    if exploratory:
        out += [rules.NOT_TESTED, ""]
    if found is None:
        out += ["**Template. Experiment 3 has not been run, and no result exists. Every result is marked PENDING.**", ""]
    if test:
        out += [MARK, ""]

    out += ["## 1. Methodology", "",
            "H3 asks whether permission coverage can stand in for real loading. One model per publisher group was chosen by a fixed"
            " order and had to load and pass an inference check without a policy. It was then loaded under each policy, built"
            " without its own publisher group. Coverage says that every requested permission is in the policy. Loading says that the"
            " file opened under PickleBall's enforcer and passed the inference check. D is the " + ("number" if exploratory else "share") + " of groups in which the two"
            " disagree. The rules are in sections 7, 8 and 11 of the preregistration and its amendments.", "",
            "## 2. Dataset", "",
            table(("Item", "Value"), [
                ("Publisher groups in the sample", show(lambda f: len({r["group"] for r in f.sample}))),
                ("Candidate repositories", show(lambda f: len(f.sample))),
                ("Candidates skipped, by reason", show(lambda f: "; ".join(f"{n}: {c}" for n, c in sorted(Counter(r["reason"] for r in f.skips).items())) or "none")),
                ("Groups with a selected model (fixed before policy testing)", show(lambda f: f.h3["fixed"])),
                ("Selected models by library", show(lambda f: "; ".join(f"{n}: {c}" for n, c in sorted(Counter(r["library"] for r in f.selection).items())))),
                ("Selected models that were also in Experiment 1", show(lambda f: sum(f.overlap[r["repository"]]["in_experiment_1"] == "yes" for r in f.selection))),
                ("Selected models that PickleBall's authors report as loading", show(lambda f: sum(f.overlap[r["repository"]]["reported_to_load"] == "yes" for r in f.selection))),
                ("Held-out repositories found in training", show(lambda f: sum(int(r["in_both"]) for r in f.training))),
            ]), "",
            "Revisions, file hashes and the selection order are in `data/h3_sample.csv`.", "",
            "## 3. Environment and isolation", "",
            table(("Item", "Value"), [
                ("Commit of the scripts and inputs", show(lambda f: f.entry["commit"] or "none (test)")),
                ("Library versions", show(lambda f: "; ".join(f"{n}: " + (", ".join(f"{p} {v}" for p, v in sorted(c["versions"].items())) or "none") for n, c in sorted(f.config["libraries"].items())))),
                ("Images (image ID)", show(lambda f: "; ".join(sorted({r["image_id"] for r in f.loads} - {""})) or "none (test without containers)")),
                ("Limits raised for single models", show(lambda f: json.dumps(f.config.get("raised_limits") or "none", sort_keys=True))),
                ("Limits for every load", show(lambda f: json.dumps(f.config.get("limits", "none (test)"), sort_keys=True))),
            ]), "",
            "Every file was loaded in a new container: no network, no privileges, an ordinary user, a read-only file system, and only"
            " small areas in memory to write to (`/tmp`, `/root`, `/dev/shm` and the message queues). The container was removed after the load.", ""]

    kinds = (rules.CLEAN, rules.WITH_STAND_INS, rules.LOADS, rules.FAILED, rules.NOT_PROCESSED, rules.INFRASTRUCTURE, rules.UNIDENTIFIED)
    out += ["## 4. Loading results: no policy, P4 and P6", "",
            table(("Final status of the selected model", "No policy", *SHOWN),
                  [(k, *(show(lambda f, p=p, k=k: f.statuses(p)[k]) for p in ("none", *SHOWN))) for k in kinds]), "",
            "The column without a policy includes skipped candidates only in section 2, because a selected model loads without a policy"
            " by definition. A load with stand-ins counts as loading, but something was blocked. P1, P2, P3 and P5 are in"
            " `results/exp3/summary.md`.", "",
            "Covered is not the same as loaded:", "",
            table(("Publisher groups", *SHOWN), [
                ("Covered and loads", *policy(lambda r: r["table"]["covered_loads"])), ("Covered, does not load", *policy(lambda r: r["table"]["covered_fails"])),
                ("Not covered, loads", *policy(lambda r: r["table"]["uncovered_loads"])), ("Not covered, does not load", *policy(lambda r: r["table"]["uncovered_fails"])),
            ]), "",
            "## 5. Failure analysis", "",
            "One count for each file with a failed load, last attempt:", "",
            table(("Where and why", *SHOWN), [
                (f"{where}, {cause}", *(show(lambda f, p=p, k=(where, cause): f.causes(p)[k]) for p in SHOWN))
                for where in ("opening", "inference") for cause in CAUSES]), "",
            "Groups in which coverage and loading disagree:", ""]
    header = ("Policy", "Group", "Repository", "Covered", "Status", "Reason")
    rows = [(PENDING,) * 6] if found is None else found.disagreements()
    out += [table(header, rows) if rows else "None.", "",
            "The enforcer checks a call under the function's run-time name, and coverage uses the name in the file. A covered model can"
            " fail for this reason. `results/exp3/stand_in_operations.csv` shows it as an operation `__call__`.", "",
            table(("Infrastructure failures and crashes", "Value"), [
                ("Attempts that ended in one", show(lambda f: len(f.failures))),
                ("Files that failed in an earlier attempt and loaded in the last one", show(lambda f: f.failed_then_loaded())),
                ("Of the attempts, still unresolved after the last one", show(lambda f: sum(r["attempt_status"] == "final" for r in f.failures))),
            ]), "",
            *(exploratory_results(policy, second, show) if exploratory else registered_results(policy, second, show)),
            "## 8. Security tests", ""]
    if found is not None and not found.security:
        out += ["No security test was run.", ""]
    else:
        count = lambda f, p, c: sum(r["class"] == "malicious" and r["policy"] == p and r["category"] == c for r in f.security)
        out += [table(("Malicious files, category", *SHOWN), [(c, *(show(lambda f, p=p, c=c: count(f, p, c)) for p in SHOWN)) for c in rules.CATEGORIES] + [
                    ("Of all these, stopped by the enforcer under every policy", *(show(lambda f, p=p: sum(
                        r["class"] == "malicious" and r["policy"] == p and r["refused_by_enforcer"] == "yes" for r in f.security)) for p in SHOWN))]), "",
                "A load-stopping denial is not a clean policy block, and neither proves that an attack was prevented. The seven"
                " observations and the disputed file are in `results/exp3/security.csv`.", ""]

    def ratio(f, p):
        values = sorted(float(r["ratio_to_no_policy"]) for r in f.times if r["policy"] == p and r["ratio_to_no_policy"])
        if not values:
            return "n/a"
        middle = len(values) // 2
        return f"{values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2:.2f} ({len(values)} files)"

    out += ["## 9. Load time", "",
            table(("Median over files", *SHOWN), [("Load time with the policy ÷ without it", *(show(lambda f, p=p: ratio(f, p)) for p in SHOWN))]), "",
            "## 10. Limitations", "",
            "- The results apply to the libraries, versions, files and inference checks that were tested.",
            ("- Publisher groups may not be independent, because link rule 4 was not carried out. P4" if exploratory else "- Publisher groups are treated as independent. P4")
            + " and P6 share training data between groups.",
            "- The inference check shows that the model runs, not that its output is right.",
            "- The file under test runs in the same process as the observer. A hostile file could write false events or disturb the record.",
            "- An attack effect is seen only by its marker or by files it leaves. \"No effect observed\" does not mean that there was no effect.",
            "- Containers share the kernel of the machine. They are not a complete barrier against an attack on the kernel.",
            "- Security tests cover known cases and do not show that a policy is safe.", "",
            "## 11. Reproducibility", "",
            table(("Item", "Value"), [
                ("Result files with an unchanged SHA-256", show(lambda f: "all")), ("Second report from a clean copy", show(lambda f: "the same files")),
                ("Second calculation (`check_exp3.py`)", show(lambda f: "agrees")), ("Recorded inputs", show(lambda f: len(f.entry["inputs"]))),
            ]), "",
            "The report can be repeated from the stored load records. Loading itself can be repeated only while the model files and"
            " images are available.", "",
            "## 12. Protocol deviations", "",
            "Written by the author from `amendments.md` before publication. Known before the run:", "",
            "- The points that Round 8 left open were settled by amendments after the results of Experiment 1 were known.",
            *(["- Link rule 4 was not carried out, so H3 was not tested as registered (Amendment 9)."] if exploratory else []),
            f"- Other deviations: {PENDING}, to be written by a person.", ""]
    text = "\n".join(out)
    return rules.exploratory_titles(text) if exploratory else text


def checked(pilot, repeat, test):
    entry = repro.read_manifest(pilot)["experiments"].get("exp3")
    if entry is None:
        raise Stop("Experiment 3 has no entry in the manifest, so there is no result to report")
    if entry["test_data"] != test:
        raise Stop("These results were made from made-up data. No report is written" if entry["test_data"] else "This is a real run, not test data")
    problems = repro.verify(pilot, "exp3")[0]
    if problems:
        raise Stop("Files changed after the run:\n  " + "\n  ".join(map(str, problems)))
    if repeat.resolve() == pilot.resolve():
        raise Stop("--repeat must be another copy")
    names = {p.name for p in (pilot / "results/exp3").iterdir() if p.is_file()}
    for name in sorted(names | {p.name for p in (repeat / "results/exp3").iterdir() if p.is_file()}):
        first, second = pilot / "results/exp3" / name, repeat / "results/exp3" / name
        if not first.exists() or not second.exists() or first.read_bytes() != second.read_bytes():
            raise Stop(f"The second run gave another {name}")
    if check_exp3.main(["--pilot", str(pilot)]):
        raise Stop("The two calculations differ")
    return Results(pilot)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("template", "fill"))
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--repeat", type=Path)
    parser.add_argument("--test-data", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(arguments)
    if args.command == "fill" and not args.repeat:
        parser.error("fill needs --repeat")
    if args.command == "template":  # as the settings of this folder say; the filled page follows h3.json
        settings = json.loads((args.pilot / "data/exp3/settings.json").read_text(encoding="utf-8"))["settings"]
        text = report(exploratory=settings["h3_status"]["value"] == "exploratory")
    else:
        text = report(checked(args.pilot, args.repeat, args.test_data), args.test_data)
    with open(args.out, "x", encoding="utf-8") as handle:
        handle.write(text)


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
