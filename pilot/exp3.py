#!/usr/bin/env python3
"""Experiment 3: loading and security validation.

Section numbers refer to the preregistration (Round 8). The rules are in exp3_rules.py,
the isolated load in exp3_run.py and exp3_worker.py. Steps, in this order:

  sample    Groups, candidates, revisions and order for H3: data/h3_sample.csv
  fetch     Download the candidates' files at the recorded revision and check hashes
  select    Test candidates without a policy, then lock data/h3_selection.csv
  policies  Build P1 to P6 for each selected model, with its publisher group held out
  load      Load every selected model under every policy, one new process per file
  time      10 timed loads with and without each policy
  security  Load every security test under every policy
  report    Build all result files from the stored records

Every step needs one of these:
  --test-data      made-up files only, in plain processes; outputs are marked as tests
  --approved-run   real files, in containers only; stops unless everything is in place
"""

import argparse
import ast
import csv
import datetime
import hashlib
import json
import re
import shutil
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
from statistics import median

import exp1
import exp2
import exp3_rules as rules
import exp3_settings
from exp3_adapters import NO_INFERENCE
from repro import Stop, check_committed, container_record, csv_bytes, data_files, environment, json_bytes, sha256, update_manifest, write_outputs

SELECTION_SEED = "20261227|"
DEFAULT_TORCH = "2.5.0"
INFERENCE_INPUTS = ("evaluation/enforcement/test-yolov11/zidane.jpg", "evaluation/enforcement/test-pyannote/test.wav")
TRACES, LINKS = "data/exp2/clean_traces.jsonl", "data/exp2/links.csv"
FIRST_TRACES, FIRST_LINKS = "data/exp2/first/clean_traces.jsonl", "data/exp2/first/links.csv"  # without link rule 4 (Amendment 9)
FEWEST_LINKS, MOST_LINKS = "fewest links", "most links"  # the names in links.csv under Amendment 9, B
LINK_HEADER = ("test_case", "repository_a", "repository_b", "rule", "evidence")
SAMPLE_HEADER = ("group", "order", "repository", "selection_sha256", "library", "revision", "files")
SELECTION_HEADER = ("group", "library", "repository", "revision")
SKIP_HEADER = ("group", "order", "repository", "reason", "detail")
UNAVAILABLE_HEADER = ("repository", "file", "note")
# No longer there, or only with an account or permission. A 403 can also be a request limit, so its
# answer must name the restriction. Otherwise the seven days apply.
GONE = re.compile(r"failed: HTTP Error (401|404|410|451)\b|failed: HTTP Error 403\b.*(gated|restricted|authorized list|disabled|private)", re.I | re.S)
WAIT_DAYS = 7  # Amendment 6, I.1: for any other failed download
REVIEW_HEADER = ("record", "question", "decision", "evidence", "reviewer")
SECURITY_HEADER = ("test", "class", "library", "adapter", "file", "sha256", "fold", "marker", "expected_effect", "source")
ALL_GROUPS = "all groups"  # fold of a security file whose publisher is not in the dataset
FETCH_HEADER = ("time_utc", "repository", "revision", "file", "sha256", "bytes", "result")
OVERLAP_HEADER = ("group", "repository", "library", "in_experiment_1", "publisher_in_experiment_1", "reported_to_load")
# Section 1, disclosures of 29 December: files that a comment in load_time.py says PickleBall loads.
REPORTED = {"bingsu/yolo-world-mirror"}
QUESTIONS = {
    "external_cause": {"yes", "no"}, "cause_addressed": {"yes", "no"}, "enforcer_processed": {"yes", "no"},
    "stop_cause": {rules.BY_STAND_IN, rules.BY_OTHER}, "attack_effect": {"yes", "no", rules.UNDETERMINABLE}, "p6_failure_cause": {"found"},
}
CLASSES = ("malicious", "benign", "disputed")
STATIC_POLICIES = {"P2": "p2", "P3": "p3", "P5": "p5"}
NATIVE = "native weights_only"
NONE = "none"
MISSING = "policy missing"


# ---- Inputs ----------------------------------------------------------------------------


def read_traces(path):
    """{library: {repository: {"revision", "files": {file: {"sha256", "wanted"}}}}}"""
    data = defaultdict(dict)
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        row = json.loads(line)
        if row.get("complete") is False:
            raise Stop(f"{path.name} line {number}: the trace of {row['repository']} is not complete")
        entry = data[row["test_case"]].setdefault(row["repository"], {"revision": row["revision"], "files": {}})
        if entry["revision"] != row["revision"] or row["file"] in entry["files"]:
            raise Stop(f"{path.name} line {number}: {row['repository']} has two revisions, or a file twice")
        entry["files"][row["file"]] = {
            "sha256": row["sha256"],
            "wanted": {("global", n) for n in row["globals"]} | {("invocation", n) for n in row["invocations"]},
        }
    return dict(data)


def read_links(path, open_pairs="none"):
    """The links between repositories. If Experiment 2 calculated an open pair both ways (Amendment 8),
    the first column names the calculation. The one that links every open pair is used, and only
    if the setting open_pairs says so."""
    if not path.exists():
        raise Stop(f"{path.name} is missing")
    with open(path, newline="", encoding="utf-8") as handle:
        first = next(csv.reader(handle), [])
    if first[:1] != ["calculation"]:
        if open_pairs == "most-links":
            raise Stop(f"{path.name} does not name its calculations, so the one with the most links cannot be told (Amendment 9)")
        return [tuple(r[c] for c in LINK_HEADER) for r in exp1.read_csv(path, LINK_HEADER)]
    if open_pairs == "none":
        raise Stop(f"{path.name} has an open pair, but the setting open_pairs is {open_pairs!r}. It needs Amendment 8, part E")
    found = defaultdict(set)
    for r in exp1.read_csv(path, ("calculation", *LINK_HEADER)):
        found[r["calculation"]].add(tuple(r[c] for c in LINK_HEADER))
    # Linking a pair only adds rows, so the calculation with every pair linked contains all the others.
    most = max(found.values(), key=len, default=set())
    if not found or any(not rows <= most for rows in found.values()) or sum(rows == most for rows in found.values()) != 1:
        raise Stop(f"{path.name}: no calculation has the links of all the others")
    names = [n for n, rows in found.items() if rows == most]
    if open_pairs == "most-links":
        if names != [MOST_LINKS] or not set(found) <= {FEWEST_LINKS, MOST_LINKS}:
            raise Stop(f"{path.name} must hold the calculations {FEWEST_LINKS!r} and {MOST_LINKS!r}, and nothing else (Amendment 9)")
    elif names != ["pair linked"] and not re.fullmatch(r"linked: pair 1(, \d+)+", names[0]):
        raise Stop(f"{path.name}: {names[0]!r} is not the calculation with every open pair linked")
    return sorted(most)


def read_unavailable(rows, log, data, approved):
    """{repository: why}, for files that can no longer be downloaded (Amendment 6, I.1). A person
    names the file. In a real run the download log must show it: the last try failed, and either the server
    said that the file is gone or needs an account or permission, or it failed for seven days."""
    result = {}
    for row in rows or []:
        repository, file = row["repository"], row["file"]
        if not any(file in own[repository]["files"] for own in data.values() if repository in own):
            raise Stop(f"exp3_unavailable.csv: {repository} has no eligible file {file!r}")
        text = f"{file}: {row['note']}"
        if approved:
            tries = []
            for entry in log or []:
                if (entry["repository"], entry["file"]) == (repository, file):
                    if entry["result"].startswith("failed: "):
                        tries.append(entry)
                    elif entry["result"].startswith("saved"):
                        tries = []  # it was there, so an earlier failure says nothing any more
            if not tries:
                raise Stop(f"exp3_unavailable.csv: {repository}/{file} has no failed download in exp3_fetch_log.csv, or was saved after it")
            first, last = (datetime.datetime.strptime(tries[i]["time_utc"], "%Y-%m-%dT%H:%M:%SZ") for i in (0, -1))
            if not GONE.match(tries[-1]["result"]) and last - first < datetime.timedelta(days=WAIT_DAYS):
                raise Stop(f"exp3_unavailable.csv: {repository}/{file} failed for another reason, and not yet for {WAIT_DAYS} days. Try again later")
            text = f"{file}: {tries[-1]['result'][8:]} (first try {tries[0]['time_utc']}, last {tries[-1]['time_utc']}). {row['note']}"
        result[repository] = f"{result[repository]}; {text}" if repository in result else text
    return result


def policy_bytes(pairs):
    lists = {key: sorted(n for k, n in pairs if k == kind) for key, kind in (("globals", "global"), ("reduces", "invocation"))}
    return (json.dumps({"exp3": lists}, indent=1) + "\n").encode()


class Reviews:
    """Decisions that a person recorded in data/exp3_reviews.csv, with their evidence."""

    def __init__(self, rows):
        self.rows = {}
        for row in rows or []:
            key = row["record"], row["question"]
            if row["decision"] not in QUESTIONS.get(row["question"], ()):
                raise Stop(f"exp3_reviews.csv: {row['question']} cannot be {row['decision']!r}")
            if not row["evidence"].strip() or not row["reviewer"].strip():
                raise Stop(f"exp3_reviews.csv: evidence or reviewer is missing for {row['record']}")
            if key in self.rows:
                raise Stop(f"exp3_reviews.csv decides {key} twice")
            self.rows[key] = row

    def get(self, record, question):
        return self.rows.get((record, question))

    def decision(self, record, question):
        row = self.get(record, question)
        return row and row["decision"]


# ---- H3 sample (section 8, selection steps 1 to 3) -------------------------------------


def selection_hash(repository):
    return hashlib.sha256((SELECTION_SEED + repository.lower()).encode("utf-8")).hexdigest()


def qualifying(data, links, exploratory=False):
    """Model libraries of the minimum size, or with at least two groups if no verdict is given
    (Amendment 9, F.3). The settings case is not a model library."""
    least = (2, 0) if exploratory else (exp1.MIN_GROUPS, exp1.MIN_REPOSITORIES)
    result = []
    for library, repositories in sorted(data.items()):
        own = [link for link in links if link[0] == library]
        groups = set(exp1.build_groups(repositories, own).values())
        if library != exp1.SETTINGS_CASE and len(groups) >= least[0] and len(repositories) >= least[1]:
            result.append(library)
    return result


def left_out_libraries(data, links, exploratory):
    return sorted(set(data) - {exp1.SETTINGS_CASE} - set(qualifying(data, links, exploratory)))


def h3_groups(data, links, libraries):
    """Publisher groups across all qualifying libraries, joined by the links of any of them."""
    members = {r for library in libraries for r in data[library]}
    return exp1.build_groups(members, [link for link in links if link[0] in libraries])


def h3_sample(data, links, two_libraries=None, exploratory=False):
    libraries = qualifying(data, links, exploratory)
    if not libraries:
        raise Stop("No model library has the minimum size, so there is no H3 sample")
    home = {}
    for library in libraries:
        for repository in data[library]:
            if repository in home:
                if two_libraries != "first-match":
                    raise Stop(f"{repository} is in {home[repository]} and {library}; section 8 has no rule for which one tests it")
                home[repository] = min(home[repository], library, key=exp3_settings.LIBRARY_ORDER.index)
            else:
                home[repository] = library
    groups, by_group = h3_groups(data, links, libraries), defaultdict(list)
    for repository in home:
        by_group[groups[repository]].append(repository)
    rows = []
    for group, repositories in sorted(by_group.items()):
        for order, repository in enumerate(sorted(repositories, key=selection_hash), 1):
            entry = data[home[repository]][repository]
            rows.append((group, order, repository, selection_hash(repository), home[repository], entry["revision"],
                         json.dumps(sorted(entry["files"]))))
    return rows


def overlap(sample, earlier):
    """What was known about each candidate before Experiment 3. Description only: it selects
    nothing. earlier: the repositories in the trace file of Experiment 1."""
    earlier = {r.lower() for r in earlier}
    publishers = {exp1.publisher(r) for r in earlier}
    flag = lambda v: "yes" if v else "no"
    return [(row[0], row[2], row[4], flag(row[2].lower() in earlier), flag(exp1.publisher(row[2]) in publishers),
             flag(row[2].lower() in REPORTED)) for row in sample]


# ---- Policies for the held-out group (sections 6 and 9) ----------------------------------


def fold_policies(data, links, groups, group, library, fixed):
    """P1 to P6 for one library with one H3 group held out, built by the Experiment 2 code.
    fixed: {"P1", "P2", "P3", "P5"} as sets, None for a policy whose generation failed."""
    held_out = {r for r in data[library] if groups[r] == group}
    if not held_out and group != ALL_GROUPS:
        raise Stop(f"{group} has no repository in {library}")
    training = {r: e for r, e in data[library].items() if r not in held_out}
    exp1.check_no_leak(held_out, training, links, exp1.PRIMARY)
    wanted = {r: {name: file["wanted"] for name, file in e["files"].items()} for r, e in training.items()}
    built = exp2.fold_policies(frozenset(fixed["P1"]), fixed, wanted, groups)
    return {policy: built[policy] for policy in rules.POLICIES}


def training_rows(data, groups, needed):
    """Provenance of the hold-out: what each policy was learned from, and that no repository
    of the held-out group is in it."""
    rows = []
    for library, group in sorted(needed):
        training = sorted(r for r in data[library] if groups[r] != group)
        held_out = sorted(r for r in data[library] if groups[r] == group)
        hashes = "".join(f"{r} {f} {e['sha256']}\n" for r in training for f, e in sorted(data[library][r]["files"].items()))
        rows.append((library, group, len(held_out), len(training), len({groups[r] for r in training}),
                     len(set(held_out) & set(training)), sha256(hashes.encode())))
    return rows


def covered(entry, policy):
    return all(file["wanted"] <= policy for file in entry["files"].values())


# ---- Loading and records -------------------------------------------------------------------


def slug(name):
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)[:80] + "-" + sha256(name.encode())[:8]


NO_FILE = "a file is not in the model folder"


class Bench:
    """Runs loads and keeps one record per load. A record is never overwritten."""

    def __init__(self, pilot, models, config, runner, reviews, test_data, settings):
        self.settings = settings
        self.pilot, self.models, self.config = pilot, models, config
        self.runner, self.reviews, self.test_data = runner, reviews, test_data
        self.records = pilot / "results/exp3/records"
        self.unavailable = {}

    def library(self, name):
        try:
            return self.config["libraries"][name]
        except KeyError:
            raise Stop(f"exp3_config.json has no entry for {name}") from None

    def model_file(self, repository, file):
        path = (self.models / slug(repository) / file).resolve()
        if self.models.resolve() not in path.parents:
            raise Stop(f"The file name {file!r} of {repository} leaves the model folder")
        return path

    def raised(self, repository):
        """All limits of a model for which one was raised, or None (Amendment 6, B)."""
        change = self.config.get("raised_limits", {}).get(repository)
        return change and {**self.config["limits"], **change}

    def load(self, key, library, file, digest, policy, policy_file, repository=None, **options):
        """Run one load and store its record under key."""
        settings = self.library(library)
        path = self.records / f"{key}.json"
        if path.exists():
            raise Stop(f"{key} is already recorded")
        request = {
            "file": file, "sha256": digest, "adapter": options.pop("adapter", settings["adapter"]),
            "policy_file": policy_file, "packages": sorted(settings["versions"]),
            "image": settings["enforcer_image" if policy_file else "control_image"], "limits": self.raised(repository), **options,
        }
        evidence = {
            "test_data": self.test_data, "key": key, "library": library, "policy": policy if policy_file else None,
            "row": policy, "file_sha256": digest, "adapter": request["adapter"], "planned": settings,
            "policy_sha256": sha256(Path(policy_file).read_bytes()) if policy_file else None,
            **self.runner.run(request),
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "x", encoding="utf-8") as handle:
            json.dump(evidence, handle, indent=1, sort_keys=True)
        return evidence

    def read(self, key):
        path = self.records / f"{key}.json"
        if not path.exists():
            return None
        evidence = json.loads(path.read_text(encoding="utf-8"))
        if evidence["test_data"] != self.test_data:
            raise Stop(f"{key} is a test record in a real run, or the reverse")
        settings = self.library(evidence["library"])
        planned, commit = settings["versions"], settings.get("library_commit", "none")
        for event in rules.events(evidence, "ready"):
            if event["versions"] != planned:
                raise Stop(f"{key} ran with {event['versions']}, planned {planned}")
            if event["library_commit"] != commit:
                raise Stop(f"{key} ran with the library from {event['library_commit']}, planned {commit}")
        return evidence

    def outcome(self, key):
        evidence = self.read(key)
        if evidence is None:
            return None
        return rules.file_outcome(evidence, lambda question: self.reviews.get(key, question),
                                  self.settings["time_limit_rule"])

    def gone(self, repository, files):
        """A file of this model can no longer be obtained, and there is no local copy."""
        return repository in self.unavailable and not all(self.model_file(repository, f).is_file() for f in files)

    def addressed(self, base, number):
        """Was the cause of an infrastructure failure addressed? If the container reached the highest
        memory limit, it cannot be, and there is no retry (Amendment 6, J)."""
        key, highest = f"{base}/attempt-{number}", self.config.get("highest_memory")
        if highest and any(rules.reached_memory(self.read(f"{key}/{p.stem}"), highest) for p in (self.records / key).glob("file-*.json")):
            return "no"
        return self.reviews.decision(key, "cause_addressed")

    def attempts(self, base, files):
        """Status of each attempt that has started: [(status, {file: (status, reason, question)})]."""
        result = []
        for number in range(1, rules.MAX_ATTEMPTS + 1):
            found = {f: self.outcome(f"{base}/attempt-{number}/file-{i}") for i, f in enumerate(sorted(files), 1)}
            present = [v for v in found.values() if v]
            if not present:
                break
            if len(present) < len(found):  # stopped between two files: the rest is run first
                result.append((None, found))
                break
            result.append((rules.model_status([v[0] for v in found.values()]), found))
        return result

    def due(self, base, files, stepper):
        """What comes next: (step, attempts, attempt number, files to load in it)."""
        attempts = self.attempts(base, files)
        number = len(attempts)
        if attempts and attempts[-1][0] is None:
            return rules.RETRY, attempts, number, [f for f, v in attempts[-1][1].items() if v is None]
        addressed = self.addressed(base, number)
        step = stepper([status for status, _ in attempts], addressed)
        return step, attempts, number + 1, list(files) if step == rules.RETRY else []

    def settle(self, base, repository, library, entry, policy, policy_file, stepper, **options):
        """Make the allowed attempts. Returns (step, attempts); step is DONE, WAIT or NO_FILE.
        NO_FILE: a file for the next load is not in the model folder. Nothing is recorded then."""
        files = entry["files"]
        while True:
            step, attempts, number, todo = self.due(base, files, stepper)
            if step != rules.RETRY:
                return step, attempts
            if not all(self.model_file(repository, f).is_file() for f in todo):
                return NO_FILE, attempts
            for i, file in enumerate(sorted(files), 1):
                if file in todo:
                    self.load(f"{base}/attempt-{number}/file-{i}", library, self.model_file(repository, file),
                              files[file]["sha256"], policy, policy_file, repository, **options)


def compatibility_base(config, library, repository):
    """The PyTorch version is part of the key: after a version change the checks are
    repeated for the whole library (section 11, loading rule 6)."""
    return f"without-policy/{library}-torch-{config['libraries'][library]['versions'].get('torch', 'none')}/{slug(repository)}"


# Reasons to skip a candidate (selection step 5). There are no others.
UNAVAILABLE, NOT_LOADING, NOT_PASSING = (
    "file unavailable", "does not load without a policy", "fails the inference check without a policy")


def skip_reason(attempts):
    """After the last attempt: which of the two allowed reasons applies, and its cause."""
    details = [f"{file}: {reason or status}" for file, (status, reason, _) in attempts[-1][1].items() if status != rules.LOADS]
    return details


def select(bench, sample, data, unavailable):
    """Selection steps 4 to 6. Returns (selected, skips, waiting)."""
    by_group = defaultdict(list)
    for row in sample:
        by_group[row["group"]].append(row)
    selected, skips, waiting = [], [], []
    for group, rows in by_group.items():
        for row in sorted(rows, key=lambda r: int(r["order"])):
            repository, library = row["repository"], row["library"]
            entry = data[library][repository]
            if repository in unavailable:
                skips.append((group, row["order"], repository, UNAVAILABLE, unavailable[repository]))
                continue
            base = compatibility_base(bench.config, library, repository)
            step, attempts = bench.settle(
                base, repository, library, entry, NONE, None, rules.next_step_without_policy)
            if step == NO_FILE:
                missing = [f for f in entry["files"] if not bench.model_file(repository, f).is_file()]
                waiting.append(f"{repository}: {missing[0]} is not in the model folder and not logged as unavailable")
                break
            if step == rules.WAIT:
                waiting += open_items(base, attempts)
                break
            if attempts[-1][0] == rules.LOADS:
                selected.append((group, library, repository, row["revision"]))
                break
            last = [bench.read(f"{base}/attempt-{len(attempts)}/file-{i}") for i in range(1, len(entry["files"]) + 1)]
            not_opened = any(not rules.events(e, "opened") for e in last)
            skips.append((group, row["order"], repository, NOT_LOADING if not_opened else NOT_PASSING,
                          "; ".join(skip_reason(attempts))))
    return selected, skips, waiting


def next_candidates(bench, sample, data, unavailable):
    """For each group, the first candidate that nothing has ruled out yet. Only its files are
    needed now. It is None if the group has none left."""
    by_group = defaultdict(list)
    for row in sample:
        by_group[row["group"]].append(row)
    result = {}
    for group, rows in by_group.items():
        result[group] = None
        for row in sorted(rows, key=lambda r: int(r["order"])):
            repository, library = row["repository"], row["library"]
            if repository in unavailable:
                continue
            base = compatibility_base(bench.config, library, repository)
            attempts = bench.attempts(base, data[library][repository]["files"])
            if attempts and attempts[-1][0] not in (None, rules.LOADS):
                addressed = bench.addressed(base, len(attempts))
                if rules.next_step_without_policy([s for s, _ in attempts], addressed) == rules.DONE:
                    continue
            result[group] = row
            break
    return result


def needed_to_select(bench, sample, data, unavailable):
    """[(row, files)]: what the next check without a policy of each group has to open."""
    result = []
    for row in next_candidates(bench, sample, data, unavailable).values():
        if row:
            files = data[row["library"]][row["repository"]]["files"]
            base = compatibility_base(bench.config, row["library"], row["repository"])
            todo = bench.due(base, files, rules.next_step_without_policy)[3]
            if todo:
                result.append((row, sorted(todo)))
    return result


def needed_to_load(bench, selection, data, policies, native=False):
    """[(row, files)]: what the next loads under any policy have to open."""
    result = []
    for row in selection:
        files, todo = data[row["library"]][row["repository"]]["files"], set()
        if bench.gone(row["repository"], files):
            continue
        for policy in rules.POLICIES + ((NATIVE,) if native else ()):
            if policy == NATIVE or policies[row["group"]][policy] is not None:
                todo.update(bench.due(f"load/{slug(policy)}/{slug(row['repository'])}", files, rules.next_step)[3])
        if todo:
            result.append((row, sorted(todo)))
    return result


def timed_loads(bench, row, data, results):
    """[(file, policy, key)]: the timed loads of one model that have no record yet, in order."""
    kinds = [p for p in (NONE, *rules.POLICIES)
             if p == NONE or results[row["group"], p]["status"] in (rules.CLEAN, rules.WITH_STAND_INS)]
    keys = [(file, policy, f"time/{policy}/{slug(row['repository'])}/file-{i}/load-{number:02d}")
            for i, file in enumerate(sorted(data[row["library"]][row["repository"]]["files"]), 1)
            for number in range(1, rules.TIMED_LOADS + 1) for policy in timing_order(kinds, number)]
    return [entry for entry in keys if bench.read(entry[2]) is None]


def needed_to_time(bench, selection, data, results):
    result = [(row, sorted({file for file, _, _ in timed_loads(bench, row, data, results)})) for row in selection
              if not bench.gone(row["repository"], data[row["library"]][row["repository"]]["files"])]
    return [(row, files) for row, files in result if files]


def open_items(base, attempts):
    """What a person must record before the work can go on."""
    number, (status, files) = len(attempts), attempts[-1]
    if status == rules.INFRASTRUCTURE:
        reason = next(v[1] for v in files.values() if v[0] == rules.INFRASTRUCTURE)
        return [f"{base}/attempt-{number}: cause_addressed? ({reason})"]
    return [
        f"{base}/attempt-{number}/file-{i}: {question}? ({reason})"
        for i, (_, (state, reason, question)) in enumerate(sorted(files.items()), 1) if state == rules.OPEN
    ]


# ---- Reporting --------------------------------------------------------------------------------


def show_limit(value):
    return "n/a" if value is None else f"{value * 100:.1f}%"


def rate(count, total):
    return f"{count} of {total}" + (f" ({100 * count / total:.1f}%)" if total else "")


def limits_of(bench, base, number, outcomes):
    """(our limits that stopped a file in this attempt, was every infrastructure failure one of them)."""
    stopped = [rules.own_limit(bench.read(f"{base}/attempt-{number}/file-{i}"))
               for i, (_, v) in enumerate(sorted(outcomes.items()), 1) if v and v[0] == rules.INFRASTRUCTURE]
    return sorted({s for s in stopped if s}), bool(stopped) and all(stopped)


def lost_load(bench, base, attempts):
    """The outcome of a load that can no longer be made or repeated, because the file is lost
    (Amendment 6, I.2). A limit of ours that was reached in any attempt stays the outcome."""
    reached = [limits_of(bench, base, n, outcomes) for n, (_, outcomes) in enumerate(attempts, 1)]
    limits = next((names for names, only in reversed(reached) if only), [])
    seen = {v[0] for _, outcomes in attempts[-1:] for v in outcomes.values() if v}
    return {"status": rules.INFRASTRUCTURE, "attempts": attempts, "base": base, "own_limit": bool(limits), "limits_reached": limits,
            "lost": not limits, "other_file_problem": bool(seen & {rules.FAILED, rules.NOT_PROCESSED, rules.UNIDENTIFIED})}


def loading_rows(bench, selection, data, policies):
    """Final status of every selected model under every policy. Returns (results, waiting)."""
    results, waiting = {}, []
    for row in selection:
        repository, library = row["repository"], row["library"]
        entry = data[library][repository]
        for policy in (*rules.POLICIES, NATIVE):
            base = f"load/{slug(policy)}/{slug(repository)}"
            if policy != NATIVE and policies[row["group"]][policy] is None:
                results[row["group"], policy] = {"status": MISSING, "attempts": [], "base": base, "own_limit": False, "limits_reached": [], "lost": False}
                continue
            attempts = bench.attempts(base, entry["files"])
            if not attempts and policy == NATIVE:
                continue
            gone = bench.gone(repository, entry["files"])
            if not attempts or attempts[-1][0] is None:
                if gone:
                    results[row["group"], policy] = lost_load(bench, base, attempts)
                else:
                    waiting.append(f"{base}: not loaded yet")
                continue
            step = rules.next_step([s for s, _ in attempts], bench.addressed(base, len(attempts)))
            if step != rules.DONE:
                if gone and attempts[-1][0] == rules.INFRASTRUCTURE:  # no retry without the file
                    results[row["group"], policy] = lost_load(bench, base, attempts)
                    continue
                waiting += open_items(base, attempts) if step == rules.WAIT else [f"{base}: not loaded yet"]
            files = [v[0] for v in attempts[-1][1].values()]
            limits, only_limits = limits_of(bench, base, len(attempts), attempts[-1][1])
            results[row["group"], policy] = {
                "status": attempts[-1][0], "attempts": attempts, "base": base,
                "own_limit": attempts[-1][0] == rules.INFRASTRUCTURE and only_limits, "limits_reached": limits, "lost": False,
                "other_file_problem": bool(set(files) & {rules.FAILED, rules.NOT_PROCESSED, rules.UNIDENTIFIED}),
            }
    return results, waiting


def load_details(bench, selection, data, results):
    """One line per file and attempt, one per stand-in operation, one per infrastructure failure."""
    loads, operations, failures = [], [], []
    for row in selection:
        files = sorted(data[row["library"]][row["repository"]]["files"])
        kinds = [(p, results[row["group"], p]["base"], results[row["group"], p]["attempts"])
                 for p in (*rules.POLICIES, NATIVE) if (row["group"], p) in results]
        base = compatibility_base(bench.config, row["library"], row["repository"])
        kinds.insert(0, (NONE, base, bench.attempts(base, files)))
        for policy, base, attempts in kinds:
            for number, (_, outcomes) in enumerate(attempts, 1):
                for i, file in enumerate(files, 1):
                    key = f"{base}/attempt-{number}/file-{i}"
                    if outcomes[file] is None:
                        continue  # the file was gone before this load
                    evidence, (status, reason, _) = bench.read(key), outcomes[file]
                    created = rules.events(evidence, "stand_in_created")
                    invoked = rules.events(evidence, "stand_in_invoked")
                    entered = rules.events(evidence, "enforcer_enter")
                    printed = evidence["printed_stand_ins"]
                    loads.append((
                        row["group"], row["library"], row["repository"], policy, number, file, status, reason,
                        "yes" if rules.events(evidence, "opened") else "no",
                        "yes" if rules.events(evidence, "inference_passed") else "no",
                        "; ".join(sorted({e["name"] for e in created})), len(created), "" if printed is None else printed,
                        len(invoked), sum(e["matched"] for e in entered), len(entered),
                        evidence.get("image", {}).get("id", ""), evidence["policy_sha256"] or "", key,
                    ))
                    operations += [(row["repository"], policy, number, file, e["name"], e["operation"], e["detail"],
                                    e["phase"], reason) for e in invoked]
                    if status in rules.EXCLUDED:
                        errors = rules.events(evidence, "error")
                        failures.append((
                            row["group"], row["repository"], policy, number, file, status, reason,
                            errors[0]["trace"] if errors else "", evidence["exit_code"], json.dumps(evidence["container"], sort_keys=True),
                            json.dumps(evidence["limits"], sort_keys=True), evidence["output_end"][-500:],
                            bench.addressed(base, number) or "",
                            "final" if number == len(attempts) else "retried",
                        ))
    return loads, operations, failures


def timing_order(kinds, number):
    """The loads take turns in every round, and each round starts one place later. So no kind
    always runs first, when the file may not be in memory yet (Amendment 6, G.9)."""
    start = (number - 1) % len(kinds)
    return kinds[start:] + kinds[:start]


def timing_rows(bench, selection, data, results):
    """Median over 10 loads with the policy, divided by the median without it (section 7)."""
    rows = []
    for row in selection:
        entry = data[row["library"]][row["repository"]]
        for i, file in enumerate(sorted(entry["files"]), 1):
            medians = {}
            for policy in (NONE, *rules.POLICIES):
                if policy != NONE and results[row["group"], policy]["status"] not in (rules.CLEAN, rules.WITH_STAND_INS):
                    continue
                records = [bench.read(f"time/{policy}/{slug(row['repository'])}/file-{i}/load-{n:02d}")
                           for n in range(1, rules.TIMED_LOADS + 1)]
                if None in records:
                    rows.append((row["group"], row["repository"], file, policy, sum(r is not None for r in records), "", "", "incomplete"))
                    continue
                times = [e["seconds"] for r in records for e in rules.events(r, "opened")]
                if len(times) < rules.TIMED_LOADS:
                    rows.append((row["group"], row["repository"], file, policy, len(times), "", "", "a timed load failed"))
                    continue
                medians[policy] = median(times)
                base = medians.get(NONE)
                ratio = "" if policy == NONE or not base else f"{medians[policy] / base:.4f}"
                rows.append((row["group"], row["repository"], file, policy, len(times), f"{medians[policy]:.6f}", ratio, ""))
    return rows


def failed_then_loaded(loads):
    """Files with a genuine failed load in an earlier attempt that load in the last one
    (Amendment 6, G.3). loads: the rows of loads.csv under a policy."""
    seen, found = defaultdict(dict), []
    for row in loads:
        if row[3] != NONE:
            seen[row[2], row[3], row[5]][row[4]] = row
    for (repository, policy, file), attempts in seen.items():
        last = attempts[max(attempts)]
        early = [n for n, row in sorted(attempts.items()) if row[6] == rules.FAILED]
        if last[6] in (rules.CLEAN, rules.WITH_STAND_INS, rules.LOADS) and early:
            found += [(repository, policy, file, n, attempts[n][7], last[4], last[6]) for n in early]
    return found


def lost_and_too_large(bench, sample, selection, skips, data, results, sizes):
    """Amendment 6, I and J.4. sizes: {(repository, file): bytes} from the download log."""
    library, groups = {r["repository"]: r["library"] for r in sample}, {r["group"] for r in selection}
    large = []
    for row in skips:
        name = row["repository"]
        files = sorted(data[library[name]][name]["files"])
        base = compatibility_base(bench.config, library[name], name)
        attempts = bench.attempts(base, files)
        if row["reason"] == UNAVAILABLE or not attempts or attempts[-1][0] != rules.INFRASTRUCTURE:
            continue
        for i, file in enumerate(files, 1):
            if rules.own_limit(bench.read(f"{base}/attempt-{len(attempts)}/file-{i}")) == rules.MEMORY:
                large.append((row["group"], name, library[name], file, sizes.get((name, file), "not recorded")))
    lost = [(r["group"], r["repository"], *(f"{results[r['group'], p]['status']}{', file lost' if results[r['group'], p]['lost'] else ''}"
                                            for p in rules.H3_POLICIES))
            for r in selection if any(results[r["group"], p]["lost"] for p in rules.H3_POLICIES)]
    out = ["## Models that disappeared or were too large", "",
           f"Groups left out of H3 because a file could no longer be downloaded: {len(lost)}. Amendment 1, E counts them as disagreements. This can favour H3.", ""]
    if lost:
        out += table_lines(("Group", "Repository", *rules.H3_POLICIES), lost) + [""]
    out += [f"Candidates skipped because they need more memory than the limit: {len({r[1] for r in large})}. Groups without a usable model"
            f" in which this happened: {len({r[0] for r in large} - groups)}. Groups left out because a load under a policy reached the memory limit: "
            f"{sum(any(rules.MEMORY in results[g, p]['limits_reached'] for p in rules.H3_POLICIES) for g in groups)}."
            " Skipping large models makes the sample lean towards smaller ones.", ""]
    if large:
        out += table_lines(("Group", "Repository", "Library", "File", "Bytes"), large) + [""]
    return out


def compatibility_table(selection, results):
    """Held-out compatibility and false blocking, per library and policy. Every selected
    model works without a policy, so on this sample one rate is 1 minus the other."""
    table = []
    for library in sorted({r["library"] for r in selection}):
        groups = [r["group"] for r in selection if r["library"] == library]
        for policy in (*rules.POLICIES, NATIVE):
            states = {g: results[g, policy]["status"] for g in groups if (g, policy) in results}
            if not states:
                continue
            tested = {g: s for g, s in states.items() if s in rules.TESTED | {rules.LOADS}}
            works = {g: s != rules.FAILED for g, s in tested.items()}
            interval = ""
            if len(works) >= exp1.INTERVAL_MIN_GROUPS:
                low, high = exp1.intervals({"loads": works})["loads"]
                interval = f"{100 * low:.1f}% to {100 * high:.1f}%{exp1.zero_width_note(low, high)}"
            table.append({
                "library": library, "policy": policy, "tested": len(tested), "loads": sum(works.values()),
                "clean": sum(s in (rules.CLEAN, rules.LOADS) for s in tested.values()),
                "stand_ins": sum(s == rules.WITH_STAND_INS for s in tested.values()),
                "failed": sum(s == rules.FAILED for s in tested.values()),
                "not_processed": sum(s == rules.NOT_PROCESSED for s in states.values()),
                "excluded": sum(s in rules.EXCLUDED for s in states.values()),
                "missing": sum(s == MISSING for s in states.values()), "interval": interval,
                "limit": sum(results[g, policy]["own_limit"] for g in states),
            })
    return table


def security_results(bench, tests, is_missing):
    """One entry per test and policy that has a record, what is still open, and the
    tests that could not run because a policy was never generated."""
    rows, waiting, missing = [], [], []
    for test in tests:
        for policy in rules.POLICIES:
            if is_missing(test, policy):
                missing.append(f"{test['test']} under {policy}")
                continue
            key = f"security/{policy}/{slug(test['test'])}"
            evidence = bench.read(key)
            if evidence is None:
                waiting.append(f"{key}: not run")
                continue
            effect = evidence["marker_found"] if test["marker"] else None
            decided = bench.reviews.decision(key, "attack_effect")
            activity = sorted({e["name"] for e in rules.events(evidence, "activity")})
            # Measured outside the process that runs the file, so the file cannot hide it.
            own = {test["marker"], "/root/.loader_used"}
            activity += [f"wrote {name}" for name, _ in (evidence.get("inside") or {}).get("files_written", ()) if name not in own]
            if effect is not True:
                if decided:
                    effect = {"yes": True, "no": False}.get(decided, decided)
                elif activity:
                    effect = None  # something was started or written, and nobody has judged it yet
            seen = rules.observations(evidence, effect, bench.reviews.decision(key, "stop_cause"), bench.settings["point_22"])
            if test["adapter"] in NO_INFERENCE:
                seen["inference_passed"] = None
            category = rules.security_category(seen, bench.settings["fixed_refusals"])
            if category == rules.OPEN_EFFECT:
                waiting.append(f"{key}: attack_effect? ({', '.join(activity) or 'no marker is defined for this test'})")
            if category == rules.OPEN_REFUSAL:
                waiting.append(f"{key}: no approved rule for a stop that the enforcer makes under every policy")
            if category == rules.OPEN_POINT_22:
                waiting.append(f"{key}: stop_cause? ({seen['stop_cause']}). Needs the amendment on point 22")
            rows.append({
                "test": test["test"], "class": test["class"], "policy": policy, "category": category, "seen": seen,
                "processed": any(e["matched"] for e in rules.events(evidence, "enforcer_enter")),
                "denied": sorted({e["name"] for e in rules.events(evidence, "stand_in_created")}),
                "operations": [f"{e['operation']} {e['detail']} on {e['name']}".replace("  ", " ")
                               for e in rules.events(evidence, "stand_in_invoked")],
                "behavior": next((rules.message(e) for e in rules.events(evidence, "error")), "no error"),
                "activity": activity,
            })
    return rows, waiting, missing


def check_same_setup(bench):
    """Section 11, loading rule 7: within a library, P1 to P6 use one and the same image."""
    images, inputs = defaultdict(set), set()
    for path in bench.records.rglob("*.json"):
        evidence = json.loads(path.read_text(encoding="utf-8"))
        if evidence.get("image"):
            images[evidence["library"], evidence["policy"] is not None].add(evidence["image"]["id"])
        if "inference_inputs" in evidence:
            inputs.add(json.dumps(evidence["inference_inputs"], sort_keys=True))
    if len(inputs) > 1:
        raise Stop("The input files of the inference check were not the same in every load")
    for (library, enforced), found in images.items():
        if len(found) > 1:
            raise Stop(f"{library} was loaded with {len(found)} different {'enforcer' if enforced else 'control'} images")


def table_lines(header, rows):
    clean = lambda v: str(v).replace("|", "\\|").replace("\n", " ")
    return ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)] + [
        "| " + " | ".join(clean(v) for v in row) + " |" for row in rows]


def exploratory_h3_lines(result):
    """Amendment 9, F.2: the number of groups, D as a count and the table. Nothing else is shown."""
    count = lambda r, kind="": f"{r[kind + 'disagree']} of {r[kind + 'n']}"
    second = result["limits_as_failed"]
    out = ["## H3, exploratory: does coverage stand in for loading?", "", rules.NOT_TESTED, "", *group_counts(result),
           "D is the number of groups in which coverage and loading disagree. The conservative D also counts the groups whose"
           " file the enforcer did not process.", ""]
    out += table_lines(
        ("Policy", "D", "Conservative D", "Covered loads", "Covered fails", "Uncovered loads", "Uncovered fails", "Models that load with stand-ins", "Notes"),
        [(policy, count(r), count(r, "conservative_"), *(r["table"][k] for k in ("covered_loads", "covered_fails", "uncovered_loads", "uncovered_fails")),
          r["with_stand_ins"], "; ".join(r["notes"]) or "none") for policy, r in result["policies"].items()])
    out += ["", f"**The same with loads that our own limits stopped counted as failed loads.** Groups put back: {len(second['put_back'])}.", ""]
    out += table_lines(("Policy", "D", "Conservative D"), [(policy, count(r), count(r, "conservative_")) for policy, r in second["policies"].items()])
    out += ["", "**The same with excluded groups counted as disagreements** (Amendment 1, E):", ""]
    return out + table_lines(("Policy", "Counted as disagreements", "Groups", "Conservative D would be"), [
        (policy, label, r["visibility"][key]["groups"], count(r["visibility"][key]))
        for policy, r in result["policies"].items() for label, key in LEFT_OUT]) + [""]


LEFT_OUT = (("all groups left out", "left_out"), ("only groups with a failed load, an unprocessed file or an unidentified crash", "affected"))


def group_counts(result):
    return [
        f"Fixed before policy testing: {result['fixed']} publisher groups. Tested under both P4 and P6: {len(result['primary'])}."
        f" Not processed by the enforcer: {len(result['unprocessed'])}. Unresolved infrastructure failure:"
        f" {len(result['infrastructure'])}. Crash without an identified cause: {len(result['unidentified'])}.", "",
        "P4 and P6 are tested separately on the same models. The results are not pooled.", "",
    ]


def h3_lines(result):
    if result.get("exploratory"):
        return exploratory_h3_lines(result)
    out = [
        "## H3: does coverage stand in for loading?", "",
        *group_counts(result),
    ]
    rows = []
    for policy, r in result["policies"].items():
        t = r["table"]
        rows.append((
            policy, r["verdict"], f"{rate(r['disagree'], r['n'])}", f"{show_limit(r['lower'])} / {show_limit(r['upper'])}",
            f"{rate(r['conservative_disagree'], r['conservative_n'])}, upper {show_limit(r['conservative_upper'])}",
            f"{t['covered_loads']}, {t['covered_fails']}, {t['uncovered_loads']}, {t['uncovered_fails']}",
            "n/a" if r["fisher_p"] is None else f"{float(r['fisher_p']):.4g}", r["with_stand_ins"], "; ".join(r["notes"]) or "none",
        ))
    out += table_lines(
        ("Policy", "Verdict", "Primary D", "One-sided 95% limits, lower / upper", "Conservative D",
         "Covered loads, covered fails, uncovered loads, uncovered fails", "Fisher p", "Models that load with stand-ins", "Notes"), rows)
    second = result["limits_as_failed"]
    out += ["", "**The same with loads that our own limits stopped counted as failed loads.** Descriptive only, it replaces no verdict."
            f" Groups put back: {len(second['put_back'])}.", ""]
    out += table_lines(("Policy", "Verdict would be", "Primary D", "One-sided 95% limits, lower / upper", "Conservative D", "Fisher p", "Notes"), [
        (policy, r["verdict"], rate(r["disagree"], r["n"]), f"{show_limit(r['lower'])} / {show_limit(r['upper'])}",
         f"{rate(r['conservative_disagree'], r['conservative_n'])}, upper {show_limit(r['conservative_upper'])}",
         "n/a" if r["fisher_p"] is None else f"{float(r['fisher_p']):.4g}", "; ".join(r["notes"]) or "none")
        for policy, r in second["policies"].items()])
    if second["verdicts_differ"]:
        out += ["", f"**The two verdicts differ for {' and '.join(second['verdicts_differ'])}. Both must be named wherever H3 is reported.**"]
    n = len(result["primary"])
    out += ["", f"The evidence target is {rules.TARGET_GROUPS} groups."
            + (" Below 29 tested groups, support is impossible." if n < 29 else "")
            + (f" {n} were tested, so the preregistered chances of support do not apply." if n != rules.TARGET_GROUPS else ""), ""]
    rows = []
    for policy, r in result["policies"].items():
        for label, key in LEFT_OUT:
            v = r["visibility"][key]
            rows.append((policy, label, v["groups"], rate(v["disagree"], v["n"]), show_limit(v["upper"])))
    out += ["Excluded groups (Amendment 1, E). Descriptive only, it changes no verdict:", ""]
    out += table_lines(("Policy", "Counted as disagreements", "Groups", "Conservative D would be", "Upper limit"), rows)
    return out + [""]


def security_lines(rows, missing, point_22):
    out = ["## Security tests", "",
           "A load-stopping denial is not a clean policy block, and neither it nor a denial with a stand-in proves that an"
           " attack was prevented. " + ("The definition of a stand-in invocation is provisional until point 22 is settled." if point_22 is None
                                        else "Point 22 is applied as the amendment sets it: only operations that enter the stand-in's own code count."), ""]
    for kind in CLASSES:
        own = [r for r in rows if r["class"] == kind]
        if not own:
            continue
        title = {"disputed": "Disputed file, in no total of the other classes"}.get(kind, f"Class: {kind}")
        out += [f"### {title}", ""]
        body = []
        for policy in rules.POLICIES:
            mine = [r for r in own if r["policy"] == policy]
            if mine:
                body.append((policy, len(mine), *(sum(r["category"] == c for r in mine) for c in rules.CATEGORIES),
                             sum(r["category"] not in rules.CATEGORIES for r in mine),
                             sum(r["seen"]["refused_by_enforcer"] for r in mine), sum(not r["processed"] for r in mine)))
        out += table_lines(("Policy", "Tests", *rules.CATEGORIES, "Open", "Stopped by the enforcer under every policy", "Enforcer not shown to have processed the file"), body)
        names = ("name_denied", "stand_in_created", "stopped_by_stand_in", "stopped_other", "continued", "inference_passed", "attack_effect")
        body = []
        for policy in rules.POLICIES:
            mine = [r["seen"] for r in own if r["policy"] == policy]
            if mine:
                body.append((policy, *(f"{sum(s[n] is True for s in mine)} of {sum(s[n] is not None for s in mine)}" for n in names)))
        out += ["", "Observations, yes out of those determined:", ""]
        out += table_lines(("Policy", "Name denied", "Stand-in created", "Stopped by a stand-in", "Stopped for another reason",
                            "Loading continued", "Inference passed", "Attack effect"), body) + [""]
    if missing:
        out += ["Not run, because the policy could not be generated: " + ", ".join(missing) + ".", ""]
    return out


def report(bench, selection, sample, skips, data, policies, tests, coverage, is_missing, sizes=None):
    check_same_setup(bench)
    results, waiting = loading_rows(bench, selection, data, policies)
    security, more, not_run = security_results(bench, tests, is_missing)
    waiting += more
    if waiting:
        raise Stop(f"{len(waiting)} points are open, so no result is written:\n  " + "\n  ".join(waiting))
    known = {str(p.relative_to(bench.records))[:-5] for p in bench.records.rglob("*.json")}
    known |= {k.rsplit("/", 1)[0] for k in known} | {f"h3/{r['group']}" for r in selection}
    for record, _ in bench.reviews.rows:
        if record not in known:
            raise Stop(f"exp3_reviews.csv names a record that does not exist: {record}")
    for group in {r["group"] for r in selection}:
        if results[group, "P6"]["status"] == MISSING:
            raise Stop("P5 is missing for a selected model, so P6 cannot be built. Round 8 has no rule for H3 in this case")
    groups = {
        r["group"]: {p: {"status": results[r["group"], p]["status"], "covered": coverage[r["group"]][p],
                         "own_limit": results[r["group"], p]["own_limit"],
                         "other_file_problem": results[r["group"], p].get("other_file_problem", False)} for p in rules.H3_POLICIES}
        for r in selection
    }
    found = {r["group"] for r in selection if bench.reviews.get(f"h3/{r['group']}", "p6_failure_cause")}
    result = rules.h3(groups, found, bench.settings["small_sample"])
    if bench.settings["h3_status"] == "exploratory":
        result = rules.without_verdict(result)
    loads, operations, failures = load_details(bench, selection, data, results)
    times = timing_rows(bench, selection, data, results)
    table = compatibility_table(selection, results)
    place = {g: name for name in ("primary", "unprocessed", "infrastructure", "unidentified") for g in result[name]}
    chosen = {r["group"]: r for r in selection}

    out = ["# Experiment 3: loading and security", ""]
    if bench.test_data:
        out += ["**TEST OUTPUT from made-up files. These numbers are not results.**", ""]
    out += h3_lines(result)
    without = len({r["group"] for r in sample}) - len(selection)
    out += [f"Groups in the sample without a usable model, left out before policy testing: {without}. Skipped candidates: {len(skips)}.", ""]
    if result.get("exploratory"):
        absent = sorted(set(data) - {exp1.SETTINGS_CASE} - {r["library"] for r in sample})
        out += ["Libraries without a group in the sample: " + (", ".join(absent) or "none") + ".", ""]
    out += lost_and_too_large(bench, sample, selection, skips, data, results, sizes or {})
    out += ["## Loading, per library (descriptive)", "",
            "Models that open with stand-ins and pass the inference check count as loading.", ""]
    share = (lambda k, n: f"{k} of {n}") if result.get("exploratory") else rate
    per_library = [
        ("Library", "Policy", "Held-out compatibility", "95% interval", "False blocking", "Clean load", "Load with stand-ins", "Failed load",
         "Not processed", "Infrastructure or unidentified", "Of these, stopped by our own limits", "False blocking if those counted as failed", "Policy missing"),
        *((t["library"], t["policy"], share(t["loads"], t["tested"]), t["interval"] or "none (fewer than 20 groups)",
          share(t["tested"] - t["loads"], t["tested"]), t["clean"], t["stand_ins"], t["failed"], t["not_processed"], t["excluded"],
          t["limit"], share(t["tested"] - t["loads"] + t["limit"], t["tested"] + t["limit"]), t["missing"])
          for t in table)]
    if result.get("exploratory"):  # no interval (Amendment 9, F.2)
        per_library = [row[:3] + row[4:] for row in per_library]
    out += table_lines(per_library[0], per_library[1:])
    out += ["", f"The row \"{NATIVE}\", if present, is PyTorch's own loader with its own list. It is not P1.", ""]
    early = failed_then_loaded(loads)
    out += ["Files that failed in an earlier attempt and loaded in the last one, which counts:", ""]
    out += table_lines(("Repository", "Policy", "File", "Failed attempt", "Its error", "Last attempt", "Its status"), early) if early else ["None."]
    out += [""]
    out += security_lines(security, not_run, bench.settings["point_22"])
    out += ["## Decisions recorded by a person", ""]
    out += table_lines(REVIEW_HEADER, [tuple(r[c] for c in REVIEW_HEADER) for r in bench.reviews.rows.values()]) if bench.reviews.rows else ["None."]
    out += ["", "## Limits", "",
            "- Loading results apply to the tested files, versions and inference checks only.",
            "- Security tests cover known cases. No policy or loader is shown to be safe.",
            "- The file under test runs in the same process as the observer, so a hostile file that runs code can write false events."
            " In the security tests, the attack effect rests on the marker and the written files, which are measured outside that process.",
            "- Load times cover opening the file through its library, in a new process each time.", ""]
    flag = lambda v: "" if v is None else "yes" if v else "no"
    seen = ("name_denied", "stand_in_created", "stopped_by_stand_in", "stopped_other", "continued", "inference_passed", "attack_effect")
    flag_effect = lambda v: v if v == rules.UNDETERMINABLE else flag(v)
    return {
        "loads.csv": csv_bytes(
            ("group", "library", "repository", "policy", "attempt", "file", "status", "reason", "opened", "inference_passed",
             "blocked_names", "stand_ins_created", "stand_ins_printed", "stand_in_operations", "enforcer_loads_of_this_file",
             "enforcer_loads", "image_id", "policy_sha256", "record"), loads),
        "stand_in_operations.csv": csv_bytes(
            ("repository", "policy", "attempt", "file", "name", "operation", "detail", "phase", "enforcer_behavior"), operations),
        "infrastructure_failures.csv": csv_bytes(
            ("group", "repository", "policy", "attempt", "file", "status", "cause", "original_error", "exit_code", "container_status",
             "resource_limits", "output_end", "cause_addressed", "attempt_status"), failures),
        "h3_groups.csv": csv_bytes(
            ("group", "library", "repository", "counted_as", "status_p4", "covered_p4", "attempts_p4", "own_limit_p4", "file_lost_p4",
             "status_p6", "covered_p6", "attempts_p6", "own_limit_p6", "file_lost_p6"),
            [(g, chosen[g]["library"], chosen[g]["repository"], place[g],
              *(v for p in rules.H3_POLICIES for v in (groups[g][p]["status"], flag(groups[g][p]["covered"]), len(results[g, p]["attempts"]), flag(results[g, p]["own_limit"]), flag(results[g, p]["lost"]))))
             for g in groups]),
        "h3.json": json_bytes(json.loads(json.dumps(result, default=float))),
        "security.csv": csv_bytes(
            ("test", "class", "policy", "category", *seen, "stop_cause", "refused_by_enforcer", "enforcer_processed", "denied_names",
             "triggering_operations", "enforcer_behavior", "activity"),
            [(r["test"], r["class"], r["policy"], r["category"], *(flag_effect(r["seen"][n]) for n in seen), r["seen"]["stop_cause"] or "",
              flag(r["seen"]["refused_by_enforcer"]), flag(r["processed"]), "; ".join(r["denied"]), "; ".join(r["operations"]),
              r["behavior"], "; ".join(r["activity"])) for r in security]),
        "load_times.csv": csv_bytes(
            ("group", "repository", "file", "policy", "loads", "median_seconds", "ratio_to_no_policy", "note"), times),
        "summary.md": (rules.exploratory_titles("\n".join(out)) if result.get("exploratory") else "\n".join(out)).encode("utf-8"),
    }


# ---- Download (approved runs only) ---------------------------------------------------------------


def allowed_address(url):
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and (host in ("huggingface.co", "hf.co") or host.endswith((".huggingface.co", ".hf.co")))


class CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_address(newurl):
            raise Stop(f"Redirect to a host that is not allowed: {urllib.parse.urlsplit(newurl).hostname}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class NoRoom(Exception):
    """The file is larger than what is left of the portion. Says nothing about the file itself."""


RESERVE = 2 * 10**9  # bytes that stay free on the disk
REFUSED = (403, 429)  # answers after which nothing more is asked: it may be a limit, not the file


def room(models, max_bytes=None):
    """Bytes that may still be downloaded: free disk minus the reserve, and what is left of max_bytes."""
    models.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(models).free - RESERVE
    if max_bytes is None:
        return free
    return min(free, max_bytes - sum(p.stat().st_size for p in models.rglob("*") if p.is_file()))


def fetch(repository, revision, file, digest, target, limit=None, opener=None):
    """Save one file at its recorded revision, without an account. The hash must match.
    limit: the most bytes it may have."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise Stop(f"{repository} has no exact revision")
    url = f"https://huggingface.co/{urllib.parse.quote(repository)}/resolve/{revision}/{urllib.parse.quote(file)}"
    opener = opener or urllib.request.build_opener(CheckedRedirects)
    target.parent.mkdir(parents=True, exist_ok=True)
    part, found = target.with_name(target.name + ".part"), hashlib.sha256()
    try:
        with opener.open(url, timeout=60) as reply, open(part, "wb") as handle:
            size = int(reply.headers.get("Content-Length") or 0)
            while True:
                if limit is not None and max(size, handle.tell()) > limit:
                    raise NoRoom(f"{size or 'more than ' + str(limit)} bytes")
                block = reply.read(1 << 20)
                if not block:
                    break
                found.update(block)
                handle.write(block)
        if found.hexdigest() != digest:
            raise Stop(f"{repository}/{file} does not have the recorded SHA-256")
        part.rename(target)
    finally:
        part.unlink(missing_ok=True)


def log_files(log, rows):
    new = not log.exists()
    with open(log, "a", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        if new:
            writer.writerow(FETCH_HEADER)
        for row in rows:
            writer.writerow((datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), *row))


def fetch_needed(bench, needed, data, log, max_bytes=None, get=fetch):
    """Download the needed files, model by model, until the portion is full. Every attempt is
    logged. Returns (failed, models left for a later portion)."""
    failed = []
    for position, (row, files) in enumerate(needed):
        repository, entries = row["repository"], data[row["library"]][row["repository"]]["files"]
        for file in files:
            target, digest = bench.model_file(repository, file), entries[file]["sha256"]
            if target.exists():
                continue
            record = lambda size, result: log_files(log, [(repository, row["revision"], file, digest, size, result)])
            try:
                get(repository, row["revision"], file, digest, target, room(bench.models, max_bytes))
            except NoRoom as error:
                record("", f"not saved, no room in this portion: {error}")
                ready = any(all(bench.model_file(r["repository"], f).exists() for f in fs) for r, fs in needed[:position])
                if not ready:
                    raise Stop(f"{repository} does not fit into the portion. Run clear first. clear --max-gb N also "
                       "removes models that still have loads to do, down to N GB. If the folder is empty already, "
                               "this model needs a larger --max-gb or disk") from None
                return failed, len(needed) - position
            except (OSError, Stop) as error:
                headers = getattr(error, "headers", None) or {}
                more = "".join(f"; {name}: {headers[name]}" for name in ("X-Error-Code", "X-Error-Message") if headers.get(name))
                record("", f"failed: {error}{more}")
                failed.append(f"{repository}/{file}: {error}")
                if getattr(error, "code", None) in REFUSED:
                    raise Stop(f"Hugging Face refused with {error.code}. Nothing more was asked. This can be a limit, "
                               "so wait before the next fetch and do not log the file as unavailable for it") from None
            else:
                record(target.stat().st_size, "saved, SHA-256 matches")
    return failed, 0


def clear(bench, rows, needed, data, log, max_bytes=None):
    """Remove downloaded copies that no load of this stage needs any more. Their loads are
    recorded, and the log and the trace file name revision and SHA-256, so they can be fetched
    again. With max_bytes, only until the folder is that small. Returns how many were removed."""
    keep = {(row["repository"], file) for row, files in needed for file in files}
    size = lambda: sum(p.stat().st_size for p in bench.models.rglob("*") if p.is_file())
    removed = 0
    for row in rows:
        for file, entry in sorted(data[row["library"]][row["repository"]]["files"].items()):
            target = bench.model_file(row["repository"], file)
            if (row["repository"], file) in keep or not target.is_file():
                continue
            if max_bytes is not None and size() <= max_bytes:
                return removed
            found = target.stat().st_size
            target.unlink()
            log_files(log, [(row["repository"], row["revision"], file, entry["sha256"], found, "local copy removed, not needed in this stage")])
            removed += 1
    return removed


# ---- Command line -----------------------------------------------------------------------------------


def check_config(config, approved=False):
    """Section 11: one PyTorch version per library, 2.5.0 unless an amendment says otherwise.
    A real run must also name the PyTorch version and the exact commit of the library."""
    for name, settings in config["libraries"].items():
        absent = {"adapter", "versions", "enforcer_image", "control_image"} - set(settings)
        if absent:
            raise Stop(f"exp3_config.json, {name}: missing {', '.join(sorted(absent))}")
        version = settings["versions"].get("torch")
        if approved and not (config.get("machine") and config.get("highest_memory")):
            raise Stop("exp3_config.json: machine and highest_memory must be written down before the first load (Amendment 6, J.1)")
        if approved and not version:
            raise Stop(f"exp3_config.json, {name}: versions has no torch")
        if approved and not re.fullmatch(r"https://[^@\s]+@[0-9a-f]{40}", settings.get("library_commit") or ""):
            raise Stop(f"exp3_config.json, {name}: library_commit must be URL@ and the full commit, as given to build.sh")
        exception = settings.get("version_exception") or {}
        if version and version.split("+")[0] != DEFAULT_TORCH and not all(exception.get(k) for k in ("reason", "evidence", "amendment")):
            raise Stop(f"{name} uses PyTorch {version}, which needs a recorded amendment with reason and evidence")


def check_inference_inputs(folder, repository):
    """The inference check needs PickleBall's own test files. Without them every model that uses one
    would fail the check without a policy and be skipped, as if the model were the cause."""
    for source in INFERENCE_INPUTS:
        file = Path(folder or "") / Path(source).name
        if not folder or not file.is_file():
            raise Stop(f"exp3_config.json: inference_inputs must be a folder with {file.name}")
        if sha256(file.read_bytes()) != sha256((repository / source).read_bytes()):
            raise Stop(f"inference_inputs: {file.name} is not PickleBall's {source}")


def machine_memory():
    """Bytes of memory of this machine, as Linux reports them."""
    return next(int(line.split()[1]) * 1024 for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemTotal:"))


def check_memory(config, total):
    """The memory limit must be the limit that a load meets first. If the machine itself had less,
    the kernel could stop something else, and the record would not show why a load ended."""
    for name, limits in {"limits": config["limits"], **config.get("raised_limits", {})}.items():
        if "memory" not in limits:
            continue
        if rules.memory_bytes(limits["memory"]) > total - (1 << 30):
            raise Stop(f"exp3_config.json, {name}: memory {limits['memory']} is more than this machine can give "
                       f"({total / (1 << 30):.1f} GB, 1 GB of it stays free)")


def check_raised(config):
    """A limit may only be raised, for one named model, and all the others stay."""
    from exp3_run import raises
    highest = config.get("highest_memory")
    if highest and config.get("limits") and rules.memory_bytes(config["limits"]["memory"]) > rules.memory_bytes(highest):
        raise Stop("exp3_config.json: the memory limit is above highest_memory")
    for repository, change in config.get("raised_limits", {}).items():
        if not config.get("limits") or not raises(config["limits"], {**config["limits"], **change}):
            raise Stop(f"exp3_config.json, raised_limits of {repository}: a limit is unknown or lower than before")
        if highest and rules.memory_bytes(change.get("memory", "0k")) > rules.memory_bytes(highest):
            raise Stop(f"exp3_config.json, raised_limits of {repository}: highest_memory is never raised (Amendment 6, J.1)")


def own_scripts(start="exp3.py", folder=Path(__file__).resolve().parent):
    """This script and every script beside it that it imports, directly or not. exp3_inside.py
    and exp3_worker.py run in the container, so no import shows them."""
    found, todo = set(), [start, "exp3_inside.py", "exp3_worker.py"]
    while todo:
        name = todo.pop()
        if name in found or not (folder / name).is_file():
            continue
        found.add(name)
        for node in ast.walk(ast.parse((folder / name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                todo += [a.name.split(".")[0] + ".py" for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                todo.append(node.module.split(".")[0] + ".py")
    return [folder / n for n in sorted(found)]


def check_approved(pilot, paths):
    """A real run needs the approved text and committed inputs. exp3_settings.py checks that
    point 22 and the other open points were settled by an approved amendment."""
    for name in ("preregistration.md", "amendments.md"):
        path = pilot / name
        if not path.exists():
            raise Stop(f"pilot/{name} does not exist")
        text = path.read_text(encoding="utf-8")
        if "DRAFT, NOT THE REGISTERED VERSION" in text or "[[" in text or "NOT YET FORMALLY APPROVED" in text:
            raise Stop(f"pilot/{name} is still a draft or has empty fields")
        paths = [*paths, path]
    return check_committed(pilot, paths)


def write_new(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != content:
            raise Stop(f"{path.name} is fixed and differs from what the inputs give now")
        return
    path.write_bytes(content)


def fixed_policies(pilot, approved):
    """{library: {"P1", "P2", "P3", "P5"}}, with the checks of Experiment 2. A policy that is
    recorded as missing after 5 attempts is None."""
    core = pilot / "policies/p1_core.json"
    if approved:
        exp1.check_final_p1(core)
    result = defaultdict(lambda: {"P1": exp2.load_policy(core)})
    for policy, folder in STATIC_POLICIES.items():
        if not (pilot / "policies" / folder / "generation.json").exists():
            raise Stop(f"{policy} was not generated")
        policies, record = exp2.load_generated(pilot / "policies" / folder, approved)
        if policy == "P5" and record["core_sha256"] != sha256(core.read_bytes()):
            raise Stop("P5 was generated with another P1")
        for library, name in exp2.STATIC_NAME.items():
            if name in policies:
                result[library][policy] = policies[name]
    return result


def container_records(bench, pilot):
    """Section 11: image, lockfile and configuration of every loading environment used."""
    found = {}
    for path in sorted(bench.records.rglob("*.json")):
        evidence = json.loads(path.read_text(encoding="utf-8"))
        settings = bench.library(evidence["library"])
        kind = "enforcer" if evidence["policy"] else "control"
        if evidence.get("image") and (evidence["library"], kind) not in found:
            found[evidence["library"], kind] = container_record(
                settings[f"{kind}_image"], evidence["image"]["id"], pilot / settings["lockfile"],
                {"limits": evidence["limits"], "versions": settings["versions"], "registry_digests": evidence["image"]["digests"]})
    return {" ".join(key): value for key, value in found.items()}


def main(arguments=None, runner=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("sample", "fetch", "clear", "select", "policies", "load", "time", "security", "report"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test-data", action="store_true")
    mode.add_argument("--approved-run", action="store_true")
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--models", type=Path, help="folder with the model files, outside the repository")
    parser.add_argument("--security-files", type=Path, help="folder with the security test files")
    parser.add_argument("--native", action="store_true", help="load: also run PyTorch's own weights_only loader")
    parser.add_argument("--stage", choices=("select", "load", "time"),
                        help="fetch and clear: the step that the files are for (default: select, and load once the selection is locked)")
    parser.add_argument("--max-gb", type=float, help="fetch: most data in the model folder. clear: remove only until it is this small")
    args = parser.parse_args(arguments)
    pilot, command = args.pilot.resolve(), args.command
    commit = None
    config = json.loads((pilot / "data/exp3_config.json").read_text(encoding="utf-8"))
    check_config(config, args.approved_run)
    check_raised(config)
    settings = exp3_settings.load(pilot, args.approved_run)
    exploratory = settings["h3_status"] == "exploratory"
    traces_file, links_file = (FIRST_TRACES, FIRST_LINKS) if exploratory else (TRACES, LINKS)
    data, links = read_traces(pilot / traces_file), read_links(pilot / links_file, settings["open_pairs"])
    stage = args.stage or ("load" if (pilot / "data/h3_selection.csv").exists() else "select")
    max_bytes = None if args.max_gb is None else int(args.max_gb * 10**9)
    if args.approved_run:
        scripts = own_scripts()
        inputs = [pilot / traces_file, pilot / links_file, pilot / "data/exp3_config.json", pilot / exp3_settings.FILE, *scripts]
        later = {
            "sample": (), "select": ("data/h3_sample.csv",),
        }.get(stage if command in ("fetch", "clear") else command, ("data/h3_sample.csv", "data/h3_selection.csv", "data/h3_skips.csv"))
        if command not in ("sample", "select") and not (command in ("fetch", "clear") and stage == "select"):
            # Every policy rests on these. The files of the last two groups grow during the work.
            later = (*later, "policies/p1_core.json", "policies/p1_core.provenance.json",
                     *(f"policies/{folder}" for folder in STATIC_POLICIES.values() if (pilot / "policies" / folder).exists()))
        grown = {"security": ("data/security_tests.csv",), "report": (
            "data/security_tests.csv", "data/exp3_reviews.csv", "data/exp3_unavailable.csv", "data/exp3_fetch_log.csv")}
        later = (*later, *(n for n in grown.get(command, ()) if (pilot / n).exists()))
        commit = check_approved(pilot, inputs + [pilot / n for n in later])
        for name, planned in config["libraries"].items():
            if not planned.get("lockfile") or not (pilot / planned["lockfile"]).is_file():
                raise Stop(f"{name} has no lockfile")
        if runner is None and command in ("select", "load", "time", "security"):
            from exp3_run import DockerRunner
            check_inference_inputs(config.get("inference_inputs"), pilot.parent)
            check_memory(config, machine_memory())
            runner = DockerRunner(config["limits"], config.get("inference_inputs"))
            left = runner.sweep()
            if left:
                print(f"Removed {left} containers that an interrupted run had left behind.")
    elif runner is None and command in ("select", "load", "time", "security"):
        raise Stop("Test loads are started by test_exp3.py, which supplies its own made-up files")

    sample_path = pilot / "data/h3_sample.csv"
    if command == "sample":
        rows = h3_sample(data, links, settings["two_libraries"], exploratory)
        if left_out := left_out_libraries(data, links, exploratory):
            print("Not in the sample, too few publisher groups: " + ", ".join(left_out))
        write_new(sample_path, csv_bytes(SAMPLE_HEADER, rows))
        earlier = pilot / "data/traces.jsonl"
        if args.approved_run and not earlier.exists():
            raise Stop("data/traces.jsonl of Experiment 1 is needed to show which candidates were known")
        known = {json.loads(line)["repository"] for line in earlier.read_text(encoding="utf-8").splitlines()} if earlier.exists() else ()
        write_new(pilot / "data/h3_overlap.csv", csv_bytes(OVERLAP_HEADER, overlap(rows, known)))
        print(f"{len({r[0] for r in rows})} publisher groups, {len(rows)} candidates. Commit h3_sample.csv before any loading.")
        return
    sample = exp1.read_csv(sample_path, SAMPLE_HEADER)
    if sample is None or csv_bytes(SAMPLE_HEADER, h3_sample(data, links, settings["two_libraries"], exploratory)) != sample_path.read_bytes():
        raise Stop("h3_sample.csv is missing or differs from what the inputs give")

    reviews = Reviews(exp1.read_csv(pilot / "data/exp3_reviews.csv", REVIEW_HEADER))
    models = args.models or pilot / "models"
    bench = Bench(pilot, models, config, runner, reviews, args.test_data, settings)
    fetch_log = exp1.read_csv(pilot / "data/exp3_fetch_log.csv", FETCH_HEADER)
    unavailable = read_unavailable(exp1.read_csv(pilot / "data/exp3_unavailable.csv", UNAVAILABLE_HEADER), fetch_log, data, args.approved_run)
    bench.unavailable = unavailable

    def transfer(chosen, needed, later=()):
        """fetch or clear, for the files that this stage still needs. chosen: the repositories
        that must be kept. later: those that only a later stage needs again. With --max-gb, clear removes them last."""
        log = pilot / "data/exp3_fetch_log.csv"
        if command == "clear":
            rows = sorted(sample, key=lambda r: (r["repository"] in chosen, r["repository"] in later))
            if stage in ("select", "load") and max_bytes is None:  # Amendment 6, I.3: kept until P4 and P6 are finished
                rows = [r for r in rows if r["repository"] not in chosen]
            print(f"Removed {clear(bench, rows, needed, data, log, max_bytes)} local copies. {len(needed)} models still have loads to do.")
            return
        if not args.approved_run:
            raise Stop("Nothing is downloaded for test data")
        failed, later = fetch_needed(bench, needed, data, log, max_bytes)
        print(f"{len(needed) - later} of {len(needed)} models of this stage were asked for. Now run {stage}, then clear and fetch again until none is left.")
        if failed:
            print("Not fetched:\n  " + "\n  ".join(failed) + "\nIf a file stays unavailable, log it in data/exp3_unavailable.csv.")

    if command in ("fetch", "clear") and stage == "select":
        accepted = {r["repository"] for r in sample if (
            bench.attempts(compatibility_base(config, r["library"], r["repository"]), data[r["library"]][r["repository"]]["files"])
            or [(None, {})])[-1][0] == rules.LOADS}
        transfer(accepted, needed_to_select(bench, sample, data, unavailable))
        return

    if command == "select":
        if (pilot / "data/h3_selection.csv").exists():
            raise Stop("The selection is locked")
        selected, skips, waiting = select(bench, sample, data, unavailable)
        if waiting:
            raise Stop("The selection is not complete:\n  " + "\n  ".join(waiting))
        write_new(pilot / "data/h3_skips.csv", csv_bytes(SKIP_HEADER, skips))
        write_new(pilot / "data/h3_selection.csv", csv_bytes(SELECTION_HEADER, selected))
        print(f"Selection locked: {len(selected)} publisher groups, {len(skips)} candidates skipped.")
        return

    selection = exp1.read_csv(pilot / "data/h3_selection.csv", SELECTION_HEADER)
    skips = exp1.read_csv(pilot / "data/h3_skips.csv", SKIP_HEADER)
    if selection is None or skips is None:
        raise Stop("The selection is not locked yet")
    tests = exp1.read_csv(pilot / "data/security_tests.csv", SECURITY_HEADER) or []
    groups = h3_groups(data, links, qualifying(data, links, exploratory))
    fixed, folds = fixed_policies(pilot, args.approved_run), {}

    def fold(library, group):
        if set(fixed[library]) != {"P1", *STATIC_POLICIES}:
            raise Stop(f"{library} was not part of the policy generation")
        if (library, group) not in folds:
            folds[library, group] = fold_policies(data, links, groups, group, library, fixed[library])
        return folds[library, group]

    def policy_file(library, group, policy):
        return pilot / "policies/exp3" / slug(f"{library} without {group}") / f"{policy}.json"

    if len({t["test"] for t in tests}) != len(tests):
        raise Stop("security_tests.csv names a test twice")
    for test in tests:
        if test["class"] not in CLASSES:
            raise Stop(f"{test['test']}: the class must be one of {', '.join(CLASSES)}")
        if test["library"] not in data or test["fold"] not in {*groups.values(), ALL_GROUPS}:
            raise Stop(f"{test['test']}: name the library, and as fold the file's own publisher group, or \"{ALL_GROUPS}\" if it has none")
        if not test["expected_effect"].strip():
            raise Stop(f"{test['test']}: write down the expected attack effect before the file is loaded")
        same = {groups[repository] for repositories in data.values() for repository, entry in repositories.items()
                if repository in groups and any(f["sha256"] == test["sha256"] for f in entry["files"].values())}
        if same - {test["fold"]}:
            raise Stop(f"{test['test']}: the file is in the dataset, in the publisher group {', '.join(sorted(same))}. That group must be left out")
        if not re.fullmatch(r"[0-9a-f]{64}", test["sha256"]):
            raise Stop(f"{test['test']}: the SHA-256 is not recorded")
    needed = {(r["library"], r["group"]) for r in selection} | {(t["library"], t["fold"]) for t in tests}
    policies = {r["group"]: fold(r["library"], r["group"]) for r in selection}
    coverage = {
        r["group"]: {p: None if q is None else covered(data[r["library"]][r["repository"]], q)
                     for p, q in policies[r["group"]].items()} for r in selection}
    coverage_file = csv_bytes(("group", "library", "repository", "policy", "covered", "globals", "invocations"), [
        (r["group"], r["library"], r["repository"], p, "missing" if q is None else "yes" if coverage[r["group"]][p] else "no",
         "" if q is None else sum(k == "global" for k, _ in q), "" if q is None else sum(k == "invocation" for k, _ in q))
        for r in selection for p, q in policies[r["group"]].items()])
    training_file = csv_bytes(("library", "held_out_group", "held_out_repositories", "training_repositories", "training_groups",
                               "in_both", "training_files_sha256"), training_rows(data, groups, needed))
    if command == "policies":
        for library, group in sorted(needed):
            for policy, pairs in fold(library, group).items():
                if pairs is not None:
                    write_new(policy_file(library, group, policy), policy_bytes(pairs))
        write_new(pilot / "results/exp3/coverage.csv", coverage_file)
        # The security list comes later than the loads, with its own approval, and can add policies.
        training = pilot / "results/exp3/training.csv"
        if training.exists() and set(training.read_bytes().splitlines()) <= set(training_file.splitlines()):
            training.write_bytes(training_file)
        write_new(training, training_file)
        return
    for library, group in needed:
        for policy, pairs in fold(library, group).items():
            path = policy_file(library, group, policy)
            if pairs is not None and (not path.exists() or path.read_bytes() != policy_bytes(pairs)):
                raise Stop(f"{path.name} for {library} without {group} is missing or changed; run policies first")

    if command in ("fetch", "clear") and stage == "load":
        unfinished = {r["repository"] for r in selection if any(
            policies[r["group"]][p] is not None and bench.due(
                f"load/{slug(p)}/{slug(r['repository'])}", data[r["library"]][r["repository"]]["files"], rules.next_step)[0] != rules.DONE
            for p in rules.H3_POLICIES)}
        transfer(unfinished, needed_to_load(bench, selection, data, policies, args.native), {r["repository"] for r in selection})
        return
    if command == "load":
        waiting, absent = [], set()
        for row in selection:
            entry = data[row["library"]][row["repository"]]
            for policy in rules.POLICIES + ((NATIVE,) if args.native else ()):
                native = policy == NATIVE
                if not native and policies[row["group"]][policy] is None:
                    continue
                base = f"load/{slug(policy)}/{slug(row['repository'])}"
                step, attempts = bench.settle(
                    base, row["repository"], row["library"], entry, policy,
                    None if native else policy_file(row["library"], row["group"], policy), rules.next_step, native=native)
                gone = bench.gone(row["repository"], entry["files"])
                if step == rules.WAIT and not (gone and attempts[-1][0] == rules.INFRASTRUCTURE):
                    waiting += open_items(base, attempts)
                elif step == NO_FILE and not gone:
                    absent.add(row["repository"])
        if waiting:
            print("Waiting for a recorded decision:\n  " + "\n  ".join(waiting))
        if absent:
            print(f"{len(absent)} models need files that are not in the model folder. Run clear and fetch, then load again.")
        if not waiting and not absent:
            print("All loads are done.")
        return
    if command == "time" or command in ("fetch", "clear"):
        results, waiting = loading_rows(bench, selection, data, policies)
        if waiting:
            raise Stop("Finish the loads first:\n  " + "\n  ".join(waiting))
        if command != "time":
            transfer({r["repository"] for r in selection}, needed_to_time(bench, selection, data, results))
            return
        absent = set()
        for row in selection:
            entry = data[row["library"]][row["repository"]]
            if bench.gone(row["repository"], entry["files"]):
                continue
            for file, policy, key in timed_loads(bench, row, data, results):
                source = bench.model_file(row["repository"], file)
                if not source.is_file():
                    absent.add(row["repository"])
                    continue
                bench.load(key, row["library"], source, entry["files"][file]["sha256"], policy,
                           None if policy == NONE else policy_file(row["library"], row["group"], policy), row["repository"], timing=True)
        print(f"{len(absent)} models need files that are not in the model folder. Run clear and fetch, then time again."
              if absent else "All timed loads are done.")
        return
    if command == "security":
        for test in tests:
            source = (args.security_files / test["file"]).resolve() if args.security_files else None
            if source is None or not source.is_file():
                raise Stop(f"The file of {test['test']} is not in --security-files")
            for policy in rules.POLICIES:
                key = f"security/{policy}/{slug(test['test'])}"
                if fold(test["library"], test["fold"])[policy] is None:
                    continue  # reported as missing
                if bench.read(key) is None:
                    bench.load(key, test["library"], source, test["sha256"], policy,
                               policy_file(test["library"], test["fold"], policy), adapter=test["adapter"], marker=test["marker"])
        return

    files = report(bench, selection, sample, skips, data, policies, tests, coverage,
                   lambda test, policy: fold(test["library"], test["fold"])[policy] is None,
                   {(r["repository"], r["file"]): r["bytes"] for r in fetch_log or [] if r["result"].startswith("saved")})
    files["coverage.csv"], files["training.csv"] = coverage_file, training_file
    write_outputs(pilot, {f"results/exp3/{name}": content for name, content in files.items()})
    update_manifest(
        pilot, "exp3", test_data=args.test_data, commit=commit,
        inputs=[*data_files(pilot, "exp3"), pilot / traces_file, pilot / links_file, *sorted(bench.records.rglob("*.json")), *own_scripts()],
        policies=[p for p in (pilot / "policies").rglob("*") if p.is_file()],
        outputs=[pilot / "results/exp3" / name for name in files], environment=environment(),
        extra={"containers": container_records(bench, pilot)},
    )
    print(f"Wrote {len(files)} files to {pilot / 'results/exp3'} and updated manifest.json")


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
