#!/usr/bin/env python3
"""Experiment 2: the rules that Round 8 left open or allowed in one form, each as a setting.

A real run (--approved-run) reads data/exp2/settings.json. Until every setting that a
step needs has a value, the step stops and names the missing ones. A value that Round 8 does
not already contain also needs an entry in pilot/amendments.md with a date and an approval.
Letters such as B.2 are parts of Amendment 4 in pilot/amendments.md. No value below is in force
because it is listed here. A value marked NOT_ADOPTED comes from an earlier draft with more
libraries, which the author did not choose. It works on made-up data only.
These checks prevent accidents. They cannot prove who approved something.

  python3 exp2_settings.py              List all settings, their values and where they come from.
  python3 exp2_settings.py --template   Print a settings file in which nothing is decided.

With --test-data a setting without a value takes the test value below, so that the scripts can
be tried on made-up data. That is not a proposal, and such output is marked as a test.
"""

import argparse
import json
import re
from pathlib import Path

import exp1
from repro import Stop

ROUND_8 = "round-8"  # the value repeats a registered rule and needs no amendment
COLUMBIA_COMMIT = "9f69c87af77806421350bccf26bf8152852ae3b9"

# name: (question, where the open point comes from, {value: (meaning, basis)}, test value).
# basis is ROUND_8, the part of Amendment 4 the value rests on, or NOT_ADOPTED.
NOT_ADOPTED = "not adopted, for test data only"
SETTINGS = {
    "libraries": (
        "Which model libraries are analyzed?", "Amendment 4, A.1",
        {"original-four": ("Flair, PyAnnote, YOLOv5, Ultralytics", ROUND_8),
         "expanded": ("Ultralytics, Flair, fastai, then reserves in a fixed order", NOT_ADOPTED),
         "expanded-with-setfit": ("The same with SetFit. The decision is also calculated without it",
                                  NOT_ADOPTED)},
        "original-four"),
    "listing": (
        "How are new repositories found and limited?", "Round 8, section 9, rule 8; Amendment 4, A.2 to A.8",
        {"fixed-queries": ("Fixed queries, 100 publishers by hash order, 3 repositories each, official publishers added", "A")},
        "fixed-queries"),
    "incomplete_traces": (
        "What if an eligible file cannot be fully traced?", "Open in Round 8; Amendment 4, B",
        {"withhold-decision": ("One such file blocks the decision", NOT_ADOPTED),
         "exclude-repository": ("The repository is left out, logged and counted", "B")},
        "withhold-decision"),
    "suspicious_files": (
        "Are repositories with suspicious calls set aside?", "Round 8, limitation 7",
        {"keep": ("No. Limitation 7 is reported", ROUND_8),
         "set-aside": ("Yes, and the analysis is repeated with them, labelled exploratory", NOT_ADOPTED)},
        "keep"),
    "rule4_raters": (
        "Who decides link rule 4 for the new data?", "Round 8, section 4; Amendment 4, D.1 and D.3",
        {"two-people": ("Two people, separately. Without two people the scripts stop", ROUND_8)},
        "two-people"),
    "rule4_reuse": (
        "Are statements decided for Experiment 1 decided again?", "Round 8, section 4; Amendment 4, D.2",
        {"decide-again": ("Yes, all statements are decided", ROUND_8),
         "reuse-stored": ("No, the stored final decision is used. One such pair makes the decision exploratory", NOT_ADOPTED)},
        "decide-again"),
    "missing_policy": (
        "What if P5 is still missing after 5 attempts?", "Open in Round 8; Amendment 4, C",
        {"withhold-decision": ("A decision only if no possible rescue rate changes it", NOT_ADOPTED),
         "rule-out-little": ("“Adds little” and “no benefit observed” are ruled out", "C")},
        "withhold-decision"),
    "too_narrow": (
        "When is “too narrow” reported?", "Open in Round 8; Amendment 4, E.1",
        {"every-reading": ("Only if every reading gives it. All readings are shown", "E")},
        "every-reading"),
    "seen_before": (
        "How are repositories of Experiment 1 treated?", "Round 8, section 3; Amendment 4, E.2",
        {"shown-separately": ("Their coverage is shown separately", ROUND_8),
         "decide-twice": ("Also, the decision is calculated again without them, labelled exploratory", "E")},
        "shown-separately"),
    "pickleball_commit": (
        "Which commit is “the exact PickleBall repository commit”?", "Open in Round 8; Amendment 4, E.4",
        {COLUMBIA_COMMIT: ("Columbia's repository", "E")}, None),
    "file_limit": (
        "Is there a largest file size?", "Open in Round 8; Amendment 4, G.3",
        {"none": ("No. Every eligible file is read", ROUND_8),
         "10-gb": ("A larger file is not downloaded and counts as not traceable", "G")},
        "none"),
    "settings_policy": (
        "Is a static policy generated for the Transformers settings case?", "Round 8, section 6; Amendment 4, F.1",
        {"none": ("No. P2, P3, P5 and P6 stay missing", ROUND_8),
         "training-arguments": ("Yes, for TrainingArguments at release 5.27.1", "F")},
        "none"),
    "settings_data": (
        "Which repositories form the settings case, and at which revision?",
        "Round 8, section 3; Amendment 4, F.2 and F.3",
        {"from-listing": ("Any listed repository with training_args.bin", ROUND_8),
         "experiment-1-revisions": ("The repositories of Experiment 1, at the revision recorded there", "F")},
        "from-listing"),
}
# What each step must know before it may touch real data. Coverage needs every setting (None).
NEEDED = {
    "listing": ("libraries", "listing", "settings_data"),
    "files": ("libraries", "listing", "settings_data", "file_limit"),
    "generate": ("libraries", "pickleball_commit", "settings_policy"),
    "prepare": ("libraries", "listing", "settings_data", "incomplete_traces", "suspicious_files", "rule4_raters",
                "rule4_reuse"),
    "run": tuple(SETTINGS),
}
FILE = "data/exp2/settings.json"


def test_values(**changes):
    return {**{name: entry[3] for name, entry in SETTINGS.items()}, **changes}


def check_amendment(text, number):
    """The numbered section exists, has a date and an approval, and has no blanks left."""
    found = re.search(rf"^## Amendment {number}\b.*?(?=^## |\Z)", text, re.M | re.S)
    if not found:
        raise Stop(f"pilot/amendments.md has no Amendment {number}")
    section = found.group(0)
    for field in ("Date", "Approved by"):
        if not re.search(rf"\*\*{field}:\*\*[ \t]*[^\s\[]", section):
            raise Stop(f"Amendment {number} has no entry under “{field}”")
    if re.search(r"\[[A-Z][A-Z ]{3,}[^\]]*\]|NOT APPROVED|DRAFT", section):
        raise Stop(f"Amendment {number} is still a draft or has empty fields")


def load(pilot, approved, step):
    """{setting: value}. Stops at the first check that a real run does not pass."""
    path = Path(pilot) / FILE
    stored = {"status": "final" if approved else "TEST", "settings": {}}
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
    if (stored["status"] == "final") != approved:
        raise Stop(f"{FILE} is " + ("not final" if approved else "for a real run, not for test data"))
    entries = stored["settings"]
    unknown = sorted(set(entries) - set(SETTINGS))
    if unknown:
        raise Stop(f"Unknown setting: {unknown[0]}")
    values, open_points = test_values(), []
    for name, (question, source, options, _) in SETTINGS.items():
        entry = entries.get(name) or {}
        value = entry.get("value")
        if value is None:
            if approved:
                values[name] = None
                if name in NEEDED[step]:
                    open_points.append(f"  {name}: {question} ({source})")
            continue
        if value not in options:
            raise Stop(f"{name} cannot be {value!r}. Known values: {', '.join(options)}")
        if approved and options[value][1] == NOT_ADOPTED:
            raise Stop(f"{name} = {value} was not adopted. It works on made-up data only")
        if approved and options[value][1] != ROUND_8:
            number = entry.get("amendment")
            if not isinstance(number, int):
                raise Stop(f"{name} = {value} is not in Round 8 and names no amendment")
            amendments = Path(pilot) / "amendments.md"
            check_amendment(amendments.read_text(encoding="utf-8") if amendments.exists() else "", number)
        values[name] = value
    if open_points:
        raise Stop("These points must be decided first. Nothing was read or computed.\n" + "\n".join(open_points))
    return values


# ---- The libraries (Amendment 4, A.2 and A.6. fastai, SetFit and XTTS were not adopted) ----

RESERVES = ("yolov5", "pyannote", "xtts")
FIRST_MATCH = ("ultralytics", "yolov5", "flair", "pyannote", "fastai", "setfit", "xtts")
ORIGINAL = ("flair", "pyannote", "yolov5", "ultralytics")
NEW_FILES = {"fastai": {"model.pkl", "export.pkl"}, "setfit": {"model_head.pkl"}, "xtts": {"model.pth"}}
# Chosen by the library or its upload tool, so a shared name is no sign of a copy.
EXTRA_GENERIC = NEW_FILES
OFFICIAL = {
    "ultralytics": ("ultralytics",), "yolov5": ("ultralytics",), "flair": ("flair",), "fastai": ("fastai",),
    "setfit": ("setfit",), "pyannote": ("pyannote",), "xtts": ("coqui", "tts-hub"),
}
QUERIES = {  # (parameter of the public model listing, value)
    "ultralytics": (("filter", "ultralytics"), ("filter", "ultralyticsplus")),
    "yolov5": (("filter", "yolov5"),),
    "flair": (("filter", "flair"),),
    "pyannote": (("filter", "pyannote"), ("filter", "pyannote-audio"), ("search", "pyannote")),
    "fastai": (("filter", "fastai"),),
    "setfit": (("filter", "setfit"),),
    "xtts": (("search", "xtts"),),
}
# Entries to add to the copied manifest. XTTS has none: its class needs an amendment of its own.
NEW_ENTRIES = {
    "fastai": {"library_path": "fastai", "model_class": "fastai/learner.py:<module>.Learner", "use_cpg": False},
    "setfit": {"library_path": "setfit/src", "model_class": "setfit/modeling.py:<module>.SetFitModel", "use_cpg": False},
    "transformers_settings": {"library_path": "transformers/src",
                              "model_class": "transformers/training_args.py:<module>.TrainingArguments", "use_cpg": False},
}
NEW_COMMITS = {
    "fastai": "89fa4b45a45c9ef9e631d7d933793eb4f25e0359",
    "setfit": "6cb5556359ca558c6321e34986cf0b37320042af",
    "transformers_settings": "7c10499824af65dad91c0f7e0122ab6282d5994c",
}


def main_libraries(settings):
    if settings["libraries"] == "original-four":
        return ORIGINAL
    return ("ultralytics", "flair", "fastai") + (("setfit",) if settings["libraries"] == "expanded-with-setfit" else ())


def check_collected(collected, settings):
    """Part A: all main libraries, then reserves one at a time in the fixed order."""
    if settings["libraries"] == "original-four":
        if tuple(collected) != ORIGINAL:
            raise Stop(f"The libraries must be {', '.join(ORIGINAL)}")
        return
    expected = [main_libraries(settings) + RESERVES[:n] for n in range(len(RESERVES) + 1)]
    if tuple(collected) not in expected:
        raise Stop(f"The libraries must be {', '.join(main_libraries(settings))}, then reserves in the order {', '.join(RESERVES)}")


def is_eligible(case, name):
    if exp1.TRAINING_STATE_FILE.fullmatch(name) and case != exp1.SETTINGS_CASE:
        return False
    return name in NEW_FILES[case] if case in NEW_FILES else exp1.is_eligible(case, name)


def belongs(library, repository, tags):
    if library in ("fastai", "setfit"):
        return library in tags
    if library == "xtts":
        return "xtts" in repository.lower()  # the full name, as for "pyannote" in section 3
    return library in exp1.cases_by_tag_or_name(repository, tags)


def library_of(repository, tags, files, settings):
    """Part C.3: the first library in the fixed order that matches and has an eligible file.
    Reserves count here even when they are not collected, so adding one moves no repository."""
    tags = {t.lower() for t in tags}
    for library in FIRST_MATCH:
        if library not in main_libraries(settings) + RESERVES:
            continue
        if belongs(library, repository, tags) and any(is_eligible(library, exp1.bare_name(f)) for f in files):
            return library
    return None


def cases_of(entry, settings, collected=()):
    """The test cases of one listed repository."""
    if entry.get("settings_case"):
        return [exp1.SETTINGS_CASE]
    if settings["libraries"] != "original-four":
        library = library_of(entry["repository"], entry["tags"], entry["files"], settings)
        cases = [library] if library in collected else []
    else:
        cases = exp1.cases_by_tag_or_name(entry["repository"], {t.lower() for t in entry["tags"]})
        # Section 3 lets a repository match two libraries. It counts only where the limits chose it.
        cases = [c for c in cases if c in entry.get("chosen_for", cases)]
    if settings["settings_data"] == "from-listing" and any(exp1.bare_name(f) == "training_args.bin" for f in entry["files"]):
        cases.append(exp1.SETTINGS_CASE)
    return cases


# ---- Suspicious calls (not adopted, for test data only) ------------------------------------------------

SUSPICIOUS_MODULES = ("os", "posix", "nt", "subprocess", "pty", "socket", "runpy", "webbrowser")
SUSPICIOUS_BUILTINS = {f"{m}.{n}" for m in ("builtins", "__builtin__") for n in ("eval", "exec", "compile", "__import__")}


def suspicious_calls(invocations):
    return sorted(n for n in invocations if n in SUSPICIOUS_BUILTINS or n.startswith(tuple(m + "." for m in SUSPICIOUS_MODULES)))


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--template", action="store_true")
    args = parser.parse_args(arguments)
    if args.template:
        print(json.dumps({"status": "final", "settings": {n: {"value": None, "amendment": None} for n in SETTINGS}}, indent=2))
        return
    for name, (question, source, options, _) in SETTINGS.items():
        print(f"{name}: {question}\n  From: {source}")
        for value, (meaning, basis) in options.items():
            print(f"  - {value}: {meaning} [{'in Round 8' if basis == ROUND_8 else 'needs an amendment: ' + basis}]")


if __name__ == "__main__":
    main()
