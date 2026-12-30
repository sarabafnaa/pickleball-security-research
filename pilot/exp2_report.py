#!/usr/bin/env python3
"""Experiment 2: tables, figures and the draft of the results section, from the result files only.

Every number is read from pilot/results/exp2 and pilot/data/exp2. The one
exception is the 90.5% from Experiment 1 that Amendment 4, F.2 requires every report to state.

  python3 exp2_report.py --pilot pilot --core59 evaluation/weights-only/weightsonly.json \\
      --repeat CLEAN_COPY/pilot --out NEW_FOLDER

It writes nothing unless all of this holds:
  - the results come from an approved run on committed inputs, not from made-up data
  - every result file still has the SHA-256 that the run recorded
  - a second run from a clean copy (--repeat) gave the same files, byte for byte
  - the separate calculation in check_exp2.py finds no difference
With --test-data it accepts made-up results only. Then every file name starts with TEST, and every
page and figure carries the words TEST, MADE-UP DATA.

  RESULTS-SECTION.md       Text for the paper, to be checked and rewritten by the author
  TABLES.md                All tables, with the missing data
  figure-1-coverage.svg    Coverage of every policy in every library
  figure-2-rescue.svg      What static analysis adds, with the two registered limits
  SHA256SUMS.txt
"""

import argparse
import csv
import html
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import check_exp2
import exp1
from repro import Stop, sha256

NAMES = {"ultralytics": "Ultralytics", "flair": "Flair", "pyannote": "PyAnnote", "yolov5": "YOLOv5", "fastai": "fastai",
         "setfit": "SetFit", "xtts": "Coqui XTTS", exp1.SETTINGS_CASE: "Transformers settings"}
POLICIES = (("p1", "P1, shared core"), ("p2", "P2, PickleBall"), ("p3", "P3, static, trimmed cache"), ("p4", "P4, core + learned"),
            ("p5", "P5, core + static"), ("p6", "P6, all three"), ("c1", "C1, control"))
MARK = "TEST, MADE-UP DATA. These numbers are not results."
MEANING = {
    "static analysis helps": "At least two of the qualifying libraries had a rescue of 10 percentage points or more, spread over at"
                             " least two publisher groups each.",
    "static analysis adds little": "In every qualifying library the rescue was at most 2 percentage points, the learned policy already"
                                   " covered at least 95%, and there were at least 60 publisher groups.",
    "no benefit observed": "In every qualifying library the rescue was at most 2 percentage points and the learned policy already covered"
                           " at least 95%, but at least one library had fewer than 60 publisher groups. This does not show that there is"
                           " no benefit.",
    "inconclusive": "Neither registered condition was met. The data support neither a benefit nor its absence.",
    "no experiment 2 decision": "Fewer than three libraries had at least 5 publisher groups and 10 repositories, or traces were"
                                " incomplete. The registered rule then allows no decision, and all numbers are descriptive.",
}


def rows(path):
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def percent(value):
    return "not calculated" if value in ("", None) else f"{float(value) * 100:.1f}%"


def points(value):
    return "not calculated" if value in ("", None) else f"{float(value) * 100:.1f}"


# ---- Checks before anything is written ---------------------------------------------


def verify(pilot, core59, repeat, test_data):
    results = pilot / "results/exp2"
    decision = json.loads((results / "decision.json").read_text(encoding="utf-8"))
    entry = json.loads((pilot / "manifest.json").read_text(encoding="utf-8"))["experiments"]["exp2"]
    made_up = decision["test_data"] or entry["test_data"]
    if made_up and not test_data:
        raise Stop("These results were made from made-up data. No report is written")
    if test_data and not made_up:
        raise Stop("These are real results, not test data")
    changed = [n for n, h in entry["outputs"].items() if sha256((pilot / n).read_bytes()) != (h["sha256"] if isinstance(h, dict) else h)]
    if changed or not entry["outputs"]:
        raise Stop(f"Result files changed after the run: {', '.join(changed) or 'none recorded'}")
    first, second = ({p.name: p.read_bytes() for p in (base / "results/exp2").iterdir()} for base in (pilot, repeat))
    if pilot.resolve() == repeat.resolve() or first != second:
        raise Stop("The second run is missing or gave other files")
    problems = check_exp2.main(["--pilot", str(pilot), "--core59", str(core59)])
    if problems:
        raise Stop(f"The separate calculation differs in {len(problems)} places")
    return decision, entry


# ---- Reading -------------------------------------------------------------------------


def intervals(summary):
    """{(case, name): (low, high)} from the table in summary.md, which check_exp2.py has compared."""
    found = re.findall(r"^\| (\S+) \| (\S+) \| (-?[\d.]+)% to (-?[\d.]+)%", summary, re.M)
    return {(case, name): (float(low), float(high)) for case, name, low, high in found}


def technical_failures(data):
    """Amendment 4, A.2 and B.4: how many reads of the listing broke off, and how many attempts failed."""
    snapshot = json.loads((data / "hf_snapshot/hf_metadata.json").read_text(encoding="utf-8"))["repositories"]
    files = json.loads((data / "failed_attempts.json").read_text(encoding="utf-8"))
    return (len(list((data / "listing_interrupted").glob("[0-9]*"))),
            sum(len(r.get("temporary_failures", [])) for r in snapshot) + sum(map(len, files.values())))


def sample_flow(pilot, main):
    data = pilot / "data/exp2"
    listing = json.loads((data / "repositories.json").read_text(encoding="utf-8"))
    log, own = defaultdict(Counter), defaultdict(set)
    publishers = defaultdict(set)
    for r in rows(data / "selection_log.csv"):
        log[r["library"]][r["result"]] += 1
        if r["result"] == "chosen":
            own[r["library"]].add(r["repository"])
            publishers[r["library"]].add(r["publisher"])
    gone = {r["repository"] for r in rows(data / "exclusions.csv") if "not available at the revision" in r["reason"]}
    untraceable = {r["repository"] for r in rows(data / "untraceable.csv")}
    aside = {r["repository"] for r in rows(data / "suspicious.csv")}
    out = []
    for case in [c for c in NAMES if c in own or c in main]:
        c = log[case]
        kept = main.get(case, {})
        out.append((NAMES[case], sum(c.values()), c["needs an account or accepted terms"],
                    c["publisher beyond the limit"] + c["repository beyond the limit"], len(own[case]), len(publishers[case]),
                    len(own[case] & gone), len(own[case] & untraceable), len(own[case] & aside),
                    kept.get("repositories", "0"), kept.get("publisher_groups", "0")))
    return listing, out


# ---- Figures: plain SVG, so the same results always give the same file ------------------

INK, QUIET, GRID, DOT, PAPER = "#191919", "#666666", "#e3e3e3", "#257de0", "#ffffff"


def svg(width, height, body, title, test):
    mark = (f'<text x="{width / 2}" y="{height / 2}" text-anchor="middle" font-size="34" font-weight="700" fill="#b45309"'
            f' fill-opacity="0.45" transform="rotate(-18 {width / 2} {height / 2})">TEST, MADE-UP DATA</text>') if test else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img"'
            f' font-family="Helvetica, Arial, sans-serif" font-size="13"><title>{html.escape(("TEST. " if test else "") + title)}</title>'
            f'<rect width="{width}" height="{height}" fill="{PAPER}"/>{body}{mark}</svg>\n').encode("utf-8")


def text(x, y, words, anchor="start", fill=INK, weight="400", size=13):
    return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" fill="{fill}" font-weight="{weight}" font-size="{size}" stroke="{PAPER}" stroke-width="4" paint-order="stroke">{html.escape(words)}</text>'


def line(x1, y1, x2, y2, stroke=GRID, width=1, dash=""):
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{width}"'
            + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")


def dot(x, y):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{DOT}" stroke="{PAPER}" stroke-width="2"/>'


def coverage_figure(main, spans, test):
    left, right, step, width = 220, 640, 21, 720
    x = lambda v: left + (right - left) * v
    y, body, blocks = 30, "", []
    for case, r in main.items():
        blocks.append((case, y + 22))
        y += 22 + step * len(POLICIES) + 20
    for tick in (0, .25, .5, .75, 1):
        body += line(x(tick), 24, x(tick), y - 14) + text(x(tick), y + 4, f"{tick * 100:.0f}%", "middle", QUIET)
    for case, top in blocks:
        r = main[case]
        body += text(12, top - 6, f"{NAMES[case]}: {r['repositories']} repositories, {r['publisher_groups']} publisher groups", weight="700")
        for n, (key, label) in enumerate(POLICIES):
            at, value = top + step * n + 10, r[f"coverage_{key}"]
            body += text(left - 12, at + 4, label, "end", QUIET)
            if value == "":
                body += text(left + 8, at + 4, "not calculated", fill=QUIET, size=12)
                continue
            if (case, key.upper()) in spans:
                low, high = spans[case, key.upper()]
                body += line(x(low / 100), at, x(high / 100), at, DOT, 2)
                edge = max(high / 100, float(value))
            else:
                edge = float(value)
            body += dot(x(float(value)), at) + text(x(edge) + 10, at + 4, percent(value), size=12)
    body += text(12, y + 28, "Mean import and call coverage over publisher groups, with each group held out. Lines are 95% intervals, shown from", fill=QUIET, size=12)
    body += text(12, y + 44, "20 groups. Coverage does not show that a model loads or that an attack is blocked.", fill=QUIET, size=12)
    return svg(width, y + 58, body, "Coverage of each policy in each library", test)


def rescue_figure(main, spans, test):
    cases = [c for c in main if c != exp1.SETTINGS_CASE]
    values = [float(main[c]["rescue"]) * 100 for c in cases if main[c]["rescue"] != ""]
    top = max([20, *(v * 1.15 for v in values), *(spans[c, "rescue"][1] * 1.05 for c in cases if (c, "rescue") in spans)])
    top = min(100, 5 * -(-top // 5))
    left, right, step, width, start = 150, 640, 40, 720, 48
    x = lambda v: left + (right - left) * v / top
    end = start + step * len(cases)
    tick_step = 5 if top <= 40 else 10 if top <= 70 else 20
    body = "".join(line(x(t), start, x(t), end) + text(x(t), end + 18, f"{t}", "middle", QUIET) for t in range(0, int(top) + 1, tick_step))
    for limit, words, anchor, shift in ((2, "2: little", "end", 14), (10, "10: helps", "start", -4)):
        body += line(x(limit), start - 8, x(limit), end, INK, 1, "4 3") + text(x(limit) + shift, start - 14, words, "middle" if limit == 2 else anchor, INK, size=12)
    for n, case in enumerate(cases):
        r, at = main[case], start + step * n + step / 2
        body += text(left - 12, at, NAMES[case], "end", weight="700") + text(left - 12, at + 15, f"{r['publisher_groups']} groups", "end", QUIET, size=12)
        if r["rescue"] == "":
            body += text(left + 8, at + 4, "not calculated: no static policy", fill=QUIET, size=12)
            continue
        value = edge = float(r["rescue"]) * 100
        if (case, "rescue") in spans:
            low, high = spans[case, "rescue"]
            body += line(x(low), at, x(high), at, DOT, 2)
            edge = max(value, high)
        near = edge > top * 0.72
        body += dot(x(value), at) + text(x(value) if near else x(edge) + 10, at - 10 if near else at + 4,
                                         f"{value:.1f}, in {r['rescued_groups']} groups", "middle" if near else "start", size=12)
    body += text(left, end + 38, "Rescue: coverage of P6 minus coverage of P4, in percentage points", fill=QUIET)
    return svg(width, end + 52, body, "What static analysis adds beyond the core and learned permissions", test)


# ---- Text ------------------------------------------------------------------------------------


def table(header, body):
    return ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header), *("| " + " | ".join(map(str, r)) + " |" for r in body), ""]


def tables(pilot, main, everything, spans, decision, flow, entry):
    data = pilot / "data/exp2"
    head = ("Library", "Repositories", "Publisher groups", *(n.split(",")[0] for _, n in POLICIES))
    out = ["# Experiment 2: tables", "", "## Table 1. Coverage with publisher hold-out", ""]
    out += table(head, [(NAMES[c], r["repositories"], r["publisher_groups"], *(percent(r[f"coverage_{k}"]) for k, _ in POLICIES)) for c, r in main.items()])
    out += ["## Table 2. What static analysis adds", ""]
    out += table(("Library", "Rescue, points", "95% interval", "Rescued repositories", "Rescued groups", "Upper 95% limit for rescued groups",
                  "Learned-only gain, points", "Gain of control C1, points"),
                 [(NAMES[c], points(r["rescue"]), "{:.1f} to {:.1f}".format(*spans[c, "rescue"]) if (c, "rescue") in spans else "fewer than 20 groups",
                   r["rescued_repositories"] or "", r["rescued_groups"] or "", percent(r["rescued_groups_upper_95"]), points(r["learned_only_gain"]),
                   points(r["c1_rescue"])) for c, r in main.items()])
    out += ["## Table 3. The decision, and the same rule under other choices", ""]
    out += table(("Analysis", "Status", "Outcome"), [("Main analysis", "Registered rule", decision["label"]),
                                                      *((k, "Exploratory or sensitivity check", v) for k, v in decision["sensitivity_checks"].items())])
    out += ["## Table 4. From the listing to the analysis", ""]
    out += table(("Library", "Found by the queries", "Needs an account", "Beyond the limits", "Chosen repositories", "Chosen publishers", "No longer reachable",
                  "Not fully traceable", "Set aside", "Analyzed repositories", "Publisher groups"), flow)
    out += ["## Table 5. Repositories that were chosen and then lost", ""]
    lost = [(r["repository"], r["reason"], "") for r in rows(data / "exclusions.csv") if "not available at the revision" in r["reason"]]
    lost += [(r["repository"], f"not fully traceable: {r['file']}", r["problem"]) for r in rows(data / "untraceable.csv")]
    lost += [(r["repository"], "set aside as suspicious", r["calls_found"]) for r in rows(data / "suspicious.csv")]
    out += table(("Repository", "Reason", "Detail"), sorted(set(lost))) if lost else ["None.", ""]
    others = [(NAMES[r["test_case"]], r["analysis"], percent(r["coverage_p4"]), percent(r["coverage_p6"]), points(r["rescue"])) for r in everything if r["analysis"] != exp1.MAIN]
    broken, attempts = technical_failures(data)
    out += ["## Technical failures", "", f"Reads of the listing that broke off and were not used: {broken}. Failed attempts for single repositories and"
            f" files, all repeated: {attempts}. None of them excluded a repository by itself.", ""]
    out += ["## Table 6. Other analyses", ""] + table(("Library", "Analysis", "P4", "P6", "Rescue, points"), others)
    out += ["## Provenance", "", f"- Commit of all inputs: `{entry['commit']}`", "- Two runs from separate copies gave the same files, byte for byte.",
            "- A separate calculation found the same coverage, rescue, intervals and decision.", ""]
    return out


def section(pilot, main, spans, decision, listing, flow):
    label = decision["label"].split(" (")[0].lower()
    counts_file = pilot / "data/exp2/labelling_counts.json"
    counts = json.loads(counts_file.read_text(encoding="utf-8")) if counts_file.exists() else None
    unresolved = sum(r["final_decision"] == exp1.UNRESOLVED for r in rows(pilot / "data/exp2/rule4_decisions.csv"))
    expanded = decision["settings"]["libraries"] != "original-four"
    libraries = [c for c in main if c != exp1.SETTINGS_CASE]
    out = ["# Experiment 2: results section, draft", "",
           "Drafted by an AI model from the result files. The author checks and rewrites it before use.", "",
           "## Data", "",
           f"We read the public Hugging Face listing without an account on {listing['listing_date']}. The rules chose "
           + "; ".join(f"{f[4]} repositories from {f[5]} publishers for {f[0]}" for f in flow if f[0] != NAMES[exp1.SETTINGS_CASE])
           + f". After losses (Table 4), {sum(int(main[c]['repositories']) for c in libraries)} entries in {len(libraries)} libraries were analyzed. "
           + ("The model libraries and sample rules" if expanded else "The four model libraries were preregistered. The rules that chose their repositories")
           + " were fixed after the Experiment 1 results were known and before these data were collected.", ""]
    if counts:
        third = len(counts["decided_by_labeller_3_instead_of_1"])
        out += [f"Two people decided each of {counts['statements']} statements about possible copies separately. Labeller 1 was the author."
                + (f" A third person took the author's place where AI had rated the pair in Experiment 1 (statements: {third})." if third else "")
                + f" First answers that differed: {counts['first_answers_differ']}. Statements left unresolved, which make no link: {unresolved}.", ""]
    out += ["## Registered decision", "", f"**{decision['label'][0].upper() + decision['label'][1:]}.** {MEANING[label]}"
            + (f" Qualifying libraries: {', '.join(NAMES[c] for c in decision['qualifying'])}." if decision["qualifying"] else ""), "",
            f"Reason given by the script: {decision['reason']}", ""]
    if decision["state_together_with_the_decision"]:
        out += ["This must be stated wherever the decision is reported: " + "; ".join(decision["state_together_with_the_decision"]) + ".", ""]
    for c in libraries:
        r = main[c]
        words = f"**{NAMES[c]}** ({r['repositories']} repositories, {r['publisher_groups']} publisher groups). The core and learned permissions (P4) covered {percent(r['coverage_p4'])}."
        if r["rescue"] == "":
            words += " No static policy was available, so the rescue was not calculated."
        else:
            words += (f" With static permissions added (P6), coverage was {percent(r['coverage_p6'])}, a rescue of {points(r['rescue'])} percentage points in"
                      f" {r['rescued_groups']} publisher groups.")
            if (c, "rescue") in spans:
                words += " The 95% interval was {:.1f} to {:.1f} points.".format(*spans[c, "rescue"])
            else:
                words += " No interval is given for fewer than 20 groups."
            if r["c1_rescue"] != "":
                words += f" Allowing every class of the library (C1, exploratory) gave {points(r['c1_rescue'])} points."
        out += [words, ""]
    out += ["## Exploratory and sensitivity analyses", ""]
    changed = {k: v for k, v in decision["sensitivity_checks"].items() if v != decision["label"]}
    out += [("These changed the outcome: " + "; ".join(f"{k}: {v}" for k, v in changed.items()) + ".") if changed else
            "None of the calculated checks changed the outcome." if decision["sensitivity_checks"] else "No check was calculated.",
            f"The finding “too narrow”: {decision['too_narrow']}.", ""]
    if exp1.SETTINGS_CASE in main:
        r = main[exp1.SETTINGS_CASE]
        out += ["## Supporting case", "", f"Transformers settings files, all seen in Experiment 1 with P4 coverage of 90.5% there: P4 covered {percent(r['coverage_p4'])}"
                f" and P6 {percent(r['coverage_p6'])} of {r['repositories']} repositories. This case counts towards no decision."
                + (f" Left out because they could not be reached: {len(listing.get('settings_left_out', []))} at selection, more in Table 5." if listing.get("settings_left_out") else ""), ""]
    out += ["## Limits", "",
            "- Coverage compares lists of names. It does not show that a model loads, that it works, or that an attack is blocked.",
            "- The result describes PickleBall's analyzer. Tests on made-up packages before collection showed that it misses some names that models need"
            " and allows some neural network classes that they do not. A low rescue is not evidence against static analysis in general.",
            "- One release of each library was analyzed, while the models were saved with many versions.",
            "- Repositories that need an account were left out. If an official repository is missing, its fine-tunes cannot be linked through it, and"
            " P4 coverage can be too high.",
            "- Learned permissions assume that the training models are benign.",
            "- AI wrote the scripts, both calculations and this draft. It decided no link statement of the new data.", ""]
    return out


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--core59", type=Path, required=True)
    parser.add_argument("--repeat", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--test-data", action="store_true")
    args = parser.parse_args(arguments)
    if args.out.exists():
        raise Stop(f"{args.out} already exists")
    decision, entry = verify(args.pilot, args.core59, args.repeat, args.test_data)
    everything = rows(args.pilot / "results/exp2/library_results.csv")
    found = {r["test_case"]: r for r in everything if r["analysis"] == exp1.MAIN}
    results = {c: found[c] for c in NAMES if c in found}
    spans = intervals((args.pilot / "results/exp2/summary.md").read_text(encoding="utf-8"))
    listing, flow = sample_flow(args.pilot, results)
    test = args.test_data
    note = [f"> **{MARK}**", ""] if test else []
    page = lambda lines: "\n".join([lines[0], "", *note, *lines[2:]]).encode("utf-8")
    files = {
        "RESULTS-SECTION.md": page(section(args.pilot, results, spans, decision, listing, flow)),
        "TABLES.md": page(tables(args.pilot, results, everything, spans, decision, flow, entry)),
        "figure-1-coverage.svg": coverage_figure(results, spans, test),
        "figure-2-rescue.svg": rescue_figure(results, spans, test),
    }
    files = {("TEST-" if test else "") + n: b for n, b in files.items()}
    files["SHA256SUMS.txt"] = "".join(f"{sha256(b)}  {n}\n" for n, b in sorted(files.items())).encode("ascii")
    args.out.mkdir(parents=True)
    for name, body in files.items():
        (args.out / name).write_bytes(body)
    print("\n".join(sorted(files)))


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
