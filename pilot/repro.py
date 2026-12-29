#!/usr/bin/env python3
"""Reproducibility tools shared by Experiments 1, 2 and 3 (preregistration, sections 10 and 11).

DRAFT for review. Needs Python 3.9 or later and nothing else. It computes no
result, loads no model and never uses the network.

For the experiment scripts:
  write_outputs     writes result files, each one completely or not at all
  environment       Python, package versions, operating system, processor
  container_record  image digest, lockfile and configuration of a loading run
  check_committed   stops unless every input is committed; returns the commit
  data_files        the files in data/ that belong to one experiment
  update_manifest   records SHA-256 of inputs, policies and outputs in manifest.json,
                    in one entry per experiment, without touching the other entries

Commands:
  python3 repro.py verify PILOT                  Do the files still match the manifest?
  python3 repro.py compare PILOT_1 PILOT_2       Did two runs give the same outputs?
  Both take --experiment NAME to look at one experiment only.
"""

import argparse
import csv
import hashlib
import importlib.metadata
import io
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

EXPERIMENTS = ("exp1", "exp2", "exp3")
MANIFEST = "manifest.json"
MANIFEST_FORMAT = 1
PARTS = ("inputs", "policies", "outputs")
# Paths outside the repository are recorded by name and cannot be checked later.
EXTERNAL = "external:"


class Stop(Exception):
    """A check failed, so no result may be produced."""


# ---- Hashes and fixed file formats ------------------------------------------


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def csv_bytes(header, rows):
    """The same bytes on every operating system."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


# ---- Writing ----------------------------------------------------------------


def write_file(path, content):
    """Write beside the target, then rename, so a stopped run leaves no partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_bytes(content)
    os.replace(partial, path)


def write_outputs(pilot, files):
    """files is {path inside pilot, with forward slashes: bytes}. Names are checked first."""
    for name in files:
        parts = PurePosixPath(name)
        if "\\" in name or ":" in name or parts.is_absolute() or ".." in parts.parts or not parts.parts:
            raise Stop(f"{name!r} is not a path inside the pilot folder")
    for name, content in files.items():
        write_file(Path(pilot) / name, content)


# ---- Environment ------------------------------------------------------------


def environment(packages=()):
    """What section 11 asks to record. packages are names as installed with pip."""
    versions = {}
    for name in packages:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            raise Stop(f"Package {name} is not installed, so its version cannot be recorded") from None
    return {
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "packages": versions or "standard library only",
        "operating_system": platform.platform(),
        "processor": platform.machine(),
    }


def container_record(image, digest, lockfile, configuration):
    """For every loading run: the exact image, dependency lockfile and configuration.
    lockfile is a path. configuration is anything that can be written as JSON."""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise Stop("The image digest must be sha256: and 64 hexadecimal digits. A tag is not exact")
    return {
        "image": image,
        "image_digest": digest,
        "lockfile": Path(lockfile).name,
        "lockfile_sha256": sha256_file(lockfile),
        "configuration": configuration,
        "configuration_sha256": sha256(json_bytes(configuration)),
    }


# ---- Repository state, read only --------------------------------------------


def git(folder, *arguments):
    done = subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, text=True)
    if done.returncode:
        raise Stop(f"git {arguments[0]} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def check_committed(folder, paths):
    """Stop unless every path is tracked and unchanged. Returns the commit."""
    git(folder, "ls-files", "--error-unmatch", "--", *map(str, paths))
    if git(folder, "status", "--porcelain", "--", *map(str, paths)):
        raise Stop("Commit all inputs, scripts and prepared files before computing coverage")
    return git(folder, "rev-parse", "HEAD")


# ---- Manifest ---------------------------------------------------------------


def recorded_name(pilot, path):
    """Relative to pilot, or ../ for files elsewhere in the repository."""
    pilot, path = Path(pilot).resolve(), Path(path).resolve()
    if pilot in path.parents:
        return path.relative_to(pilot).as_posix()
    if pilot.parent in path.parents:
        return "../" + path.relative_to(pilot.parent).as_posix()
    return EXTERNAL + path.name


def data_owner(name):
    """The experiment that a file in data/ belongs to. name is relative to data/."""
    if name.startswith("exp2/"):
        return "exp2"
    return "exp3" if name.startswith(("exp3", "h3_", "security_tests")) else "exp1"


def data_files(pilot, experiment):
    """One experiment's own files in data/. Without this, repeating an experiment would
    record the files of later experiments as its inputs."""
    data = Path(pilot) / "data"
    return [p for p in sorted(data.rglob("*")) if p.is_file() and data_owner(p.relative_to(data).as_posix()) == experiment]


def hash_table(pilot, paths):
    table = {}
    for path in paths:
        name, digest = recorded_name(pilot, path), sha256_file(path)
        if table.setdefault(name, digest) != digest:
            raise Stop(f"Two different files would be recorded as {name}")
    return table


def read_manifest(pilot):
    path = Path(pilot) / MANIFEST
    if not path.exists():
        return {"format": MANIFEST_FORMAT, "experiments": {}}
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        known = manifest["format"] == MANIFEST_FORMAT and isinstance(manifest["experiments"], dict)
    except (ValueError, KeyError, TypeError):
        known = False
    if not known:
        raise Stop(f"{path} is not a manifest this script can read")
    return manifest


def update_manifest(pilot, experiment, *, test_data, commit, inputs, policies, outputs, environment, extra=None):
    """Replace the entry of one experiment and keep the others.

    inputs, policies and outputs are lists of files that exist. extra holds whatever
    else the experiment must record, such as commands or container records.
    """
    if experiment not in EXPERIMENTS:
        raise Stop(f"Unknown experiment {experiment!r}")
    if not test_data and not commit:
        raise Stop("An approved run needs the commit it was made from")
    manifest = read_manifest(pilot)
    if any(e["test_data"] != test_data for n, e in manifest["experiments"].items() if n != experiment):
        raise Stop("The manifest would mix made-up data and real data; use separate folders")
    manifest["experiments"][experiment] = {
        "test_data": test_data,
        "commit": commit,
        "environment": environment,
        "inputs": hash_table(pilot, inputs),
        "policies": hash_table(pilot, policies),
        "outputs": hash_table(pilot, outputs),
        "extra": extra or {},
    }
    write_file(Path(pilot) / MANIFEST, json_bytes(manifest))
    return manifest


def chosen_entries(pilot, experiment):
    entries = read_manifest(pilot)["experiments"]
    if experiment:
        entries = {n: e for n, e in entries.items() if n == experiment}
    if not entries:
        raise Stop(f"{pilot} has no recorded run" + (f" of {experiment}" if experiment else ""))
    return entries


def verify(pilot, experiment=None):
    """Hash every recorded file again. Returns (problems, names that cannot be checked)."""
    pilot, problems, unchecked = Path(pilot), [], []
    for name, entry in chosen_entries(pilot, experiment).items():
        for part in PARTS:
            for file, digest in entry[part].items():
                path = pilot.resolve() / file
                if file.startswith(EXTERNAL):
                    unchecked.append(f"{name} {part}: {file[len(EXTERNAL):]}")
                elif not path.is_file():
                    problems.append(f"{name} {part}: {file} is missing")
                elif sha256_file(path) != digest:
                    problems.append(f"{name} {part}: {file} changed after the run")
    return problems, unchecked


def compare(first, second, experiment=None):
    """Section 11: two runs from clean checkouts must give the same output hashes.

    Returns (problems, notes). A different commit, input or policy is a problem too,
    because equal outputs would then not show that the run is repeatable. A different
    environment is only noted.
    """
    if Path(first).resolve() == Path(second).resolve():
        raise Stop("Give two different folders. Comparing a run with itself shows nothing")
    problems, notes = [], []
    for pilot in (first, second):
        found, _ = verify(pilot, experiment)
        problems += [f"{pilot}: {problem}" for problem in found]
    entries = [chosen_entries(pilot, experiment) for pilot in (first, second)]
    for name in sorted(set(entries[0]) | set(entries[1])):
        if not all(name in e for e in entries):
            problems.append(f"{name} was run in only one of the two folders")
            continue
        a, b = (e[name] for e in entries)
        if a["test_data"] != b["test_data"]:
            problems.append(f"{name}: one run used made-up data")
        if a["commit"] != b["commit"]:
            problems.append(f"{name}: the runs were made from different commits")
        for part in PARTS:
            for file in sorted(set(a[part]) | set(b[part])):
                if a[part].get(file) != b[part].get(file):
                    problems.append(f"{name} {part}: {file} differs")
        if not a["outputs"]:
            problems.append(f"{name}: no outputs are recorded")
        if a["environment"] != b["environment"]:
            notes.append(f"{name}: the environments differ")
    return problems, notes


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, folders in (("verify", ["pilot"]), ("compare", ["first", "second"])):
        sub = commands.add_parser(command)
        for folder in folders:
            sub.add_argument(folder, type=Path)
        sub.add_argument("--experiment", choices=EXPERIMENTS)
    args = parser.parse_args(arguments)
    if args.command == "verify":
        problems, notes = verify(args.pilot, args.experiment)
        notes = [f"cannot be checked, outside the repository: {n}" for n in notes]
        good = "Every other recorded file matches the manifest." if notes else "Every recorded file matches the manifest."
    else:
        problems, notes = compare(args.first, args.second, args.experiment)
        good = "Both runs used the same commit, inputs and policies, and gave the same outputs."
    for note in notes:
        print(f"Note: {note}")
    for problem in problems:
        print(f"PROBLEM: {problem}")
    if problems:
        raise Stop(f"{len(problems)} problems")
    print(good)


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
