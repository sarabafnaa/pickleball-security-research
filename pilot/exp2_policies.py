#!/usr/bin/env python3
"""Experiment 2: generate P2, P3 and P5 with PickleBall's own script, and list C1's classes.

Section numbers refer to the preregistration (Round 8). Needs Python 3.9 or
later and the scripts beside this file, except trim-cache, which runs in the allowlist environment
with PyTorch 2.6.0. PickleBall's source is never changed: everything happens in a
separate copy of the repository (section 6, point 18).

  p5-cache    Write the cache that holds only P1, and check it.
  trim-cache  Apply the P3 trimming rule to a copy of the original cache.
  generate    Write the copied manifest and run evaluation/generate-policies.py for one
              policy, one library at a time, at most 5 attempts each.
  collect     Verify the results again and copy them into <pilot>/policies/.
  c1-classes  List every class in each library's own package from its source.

  confirm     After an approved amendment has named the PickleBall commit: check the
              candidate policies again and copy them, unchanged, as final ones.

Every command needs --test-data, --candidate-run or --approved-run. With --test-data the
real PickleBall script is refused, so a trial can never generate a real policy.

--candidate-run covers the four registered libraries only. Round 8 fixes everything that can
change their policies, but does not say whether "the exact PickleBall repository commit" is
Columbia's or the fork's. The run therefore checks that every file the generator reads is the
same in both, records its results as "candidate", and keeps them in policies-candidate/.
exp2.py refuses them for a real run until confirm has been run.
"""

import argparse
import ast
import datetime
import importlib
import json
import os
import re
import signal
import shutil
import subprocess
import sys
import time
from pathlib import Path

import exp2_settings as rules
from exp1 import check_final_p1
from repro import Stop, git, json_bytes, sha256

ATTEMPT_LIMIT = 5
GENERATOR_TMP = Path("/tmp")  # OUTPATH in evaluation/generate-policies.py
P1_KEY = "torch/nn.py:<module>.Module"
TRIMMED = ("pytorch.json", "transformers.json")
COPIED = ("builtin.json", "collections.json")
TORCH_VERSION = "2.6.0"
# Test cases of section 3 that have an entry in PickleBall's manifest.
LIBRARIES = ("flair", "pyannote", "yolov5", "yolov11")
# p5_59 repeats P5 with the 59-entry file as core, for the sensitivity check in section 6.
POLICIES = ("p2", "p3", "p5", "p5_59")
REAL_GENERATOR_SHA256 = "b23f23a2059cfb747e7d26e2a03e349357e0399483ed49f3cd76e34f5197a1f6"


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def write_new(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as handle:
        handle.write(data)


# ---- Policy and cache files ---------------------------------------------------


def read_policy(data, key=None):
    """{'globals': set, 'reduces': set} of a one-key PickleBall policy, or Stop."""
    try:
        policy = json.loads(data)
        (found, lists), = policy.items()
        result = {part: lists[part] for part in ("globals", "reduces")}
    except (ValueError, AttributeError, KeyError, TypeError) as error:
        raise Stop(f"Not a PickleBall policy with exactly one key: {error!r}") from error
    if key is not None and found != key:
        raise Stop(f"The policy is for {found}, not for {key}")
    if not all(isinstance(v, list) and all(isinstance(n, str) for n in v) for v in result.values()):
        raise Stop("A policy list holds something other than names")
    return {part: set(names) for part, names in result.items()}


def write_p5_cache(core_file, folder):
    """Section 6: the analyzer reads every file in the folder, so it holds exactly one."""
    core = read_policy(core_file.read_bytes())
    if folder.exists():
        raise Stop(f"{folder} already exists")
    entry = {part: sorted(core[part]) for part in ("globals", "reduces")}
    write_new(folder / "p1.json", json_bytes({P1_KEY: entry}))
    return check_p5_cache(core_file, folder)


def check_p5_cache(core_file, folder):
    files = sorted(p for p in folder.rglob("*"))
    if len(files) != 1 or not files[0].is_file():
        raise Stop(f"The P5 cache must hold exactly one file, found {len(files)}")
    data = files[0].read_bytes()
    if read_policy(data, P1_KEY) != read_policy(core_file.read_bytes()):
        raise Stop("The P5 cache differs from the core list")
    if any(len(v) != len(set(v)) for v in json.loads(data)[P1_KEY].values()):
        raise Stop("The P5 cache lists a name twice")
    return {files[0].name: sha256(data)}


def comparable(name):
    """Section 6, trimming step 2. For checking only; the original spelling is stored."""
    if name.startswith("__builtin__."):
        name = "builtins." + name[len("__builtin__."):]
    return name.replace("/", ".")


def resolves_to_class(name):
    """Whether the dotted name is a Python class in this environment."""
    parts = name.split(".")
    for cut in range(len(parts) - 1, 0, -1):
        try:
            value = importlib.import_module(".".join(parts[:cut]))
        except Exception:  # not a module, or one that cannot be imported here
            continue
        try:
            for part in parts[cut:]:
                value = getattr(value, part)
        except Exception:
            continue
        return isinstance(value, type)
    return False


def trim_cache(original, folder, core, is_class):
    """Section 6, trimming steps 1 to 4. Returns counts and hashes for the record."""
    if folder.exists():
        raise Stop(f"{folder} already exists")
    names = sorted(p.name for p in original.iterdir())
    if names != sorted(TRIMMED + COPIED):
        raise Stop(f"The original cache holds {names}; the trimming rule covers only {sorted(TRIMMED + COPIED)}")
    record = {}
    for name in COPIED:
        data = (original / name).read_bytes()
        write_new(folder / name, data)
        record[name] = {"original": sha256(data), "written": sha256(data)}
    known = {}
    for name in TRIMMED:
        data = (original / name).read_bytes()
        kept, counts = {}, {}
        for key, lists in json.loads(data).items():
            kept[key] = {}
            for part, entries in lists.items():
                for entry in entries:
                    rewritten = comparable(entry)
                    if rewritten not in known:
                        known[rewritten] = rewritten in core or bool(is_class(rewritten))
                kept[key][part] = [e for e in entries if known[comparable(e)]]
                counts[f"{key} {part}"] = [len(entries), len(kept[key][part])]
        body = json_bytes(kept)
        write_new(folder / name, body)
        record[name] = {"original": sha256(data), "written": sha256(body), "entries_before_and_after": counts}
    return record


# ---- Manifests ----------------------------------------------------------------


SECTION = re.compile(r"\[([^\]]+)\]\s*(?:#.*)?")
SETTING = re.compile(r'(\w+)\s*=\s*("[^"]*"|\w+)\s*(?:#.*)?')


def read_manifest(text):
    """The few TOML forms PickleBall's manifest uses. Any other line stops."""
    result, section = {}, ""
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        header, setting = SECTION.fullmatch(line), SETTING.fullmatch(line)
        if header:
            section = header.group(1)
            result.setdefault(section, {})
        elif setting:
            name, value = setting.groups()
            value = value[1:-1] if value[0] == '"' else {"true": True, "false": False}.get(value, value)
            result.setdefault(section, {})[name] = value
        else:
            raise Stop(f"Manifest line in an unexpected form: {line}")
    return result


def copied_manifest(text, policies_dir, cache_dir=None, added=None):
    """Change policies_dir, and cache_dir if given, and nothing else (section 6). added holds
    whole new entries, {library: settings}, which only an amendment can allow."""
    wanted = {"policies_dir": policies_dir, **({"cache_dir": cache_dir} if cache_dir else {})}
    lines, changed, section = [], [], ""
    for line in text.splitlines(keepends=True):
        header = SECTION.fullmatch(line.strip())
        section = header.group(1) if header else section
        for name, value in wanted.items():
            if section == "system" and re.match(rf"{name}\s*=", line):
                line = re.sub(r'"[^"]*"', f'"{value}"', line, count=1)
                changed.append(name)
        lines.append(line)
    for name, entry in (added or {}).items():
        lines += [f"\n[libraries.{name}]\n", *(
            f"{k} = {str(v).lower() if isinstance(v, bool) else json.dumps(v)}\n" for k, v in entry.items())]
    result = "".join(lines)
    before, after = read_manifest(text), read_manifest(result)
    expected = json.loads(json.dumps(before))
    expected["system"].update(wanted)
    if {f"libraries.{name}" for name in added or {}} & set(before):
        raise Stop("An added library already has an entry")
    expected.update({f"libraries.{name}": entry for name, entry in (added or {}).items()})
    if sorted(changed) != sorted(wanted) or after != expected:
        raise Stop("The copied manifest does not differ in exactly the intended settings")
    return result


# ---- Running the generator with a limit ----------------------------------------


def run_once(command, folder, limit):
    """Run the generator. With the graph option on, it repeats by itself without a
    limit and prints "retrying..." each time, so it is stopped at `limit` failures.
    Returns (exit code or None if stopped, output, failures it announced)."""
    environment = {**os.environ, "PYTHONUNBUFFERED": "1"}
    process = subprocess.Popen(
        command, cwd=folder, env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, errors="replace", start_new_session=True,
    )
    lines, announced = [], 0
    with process.stdout:
        for line in process.stdout:
            lines.append(line)
            announced += line.strip() == "retrying..."
            if announced >= limit:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                return None, "".join(lines), announced
    return process.wait(), "".join(lines), announced


def generate_library(library, model_class, command, folder, output, logs):
    """At most ATTEMPT_LIMIT analyzer attempts. The generator ends normally even when
    the analyzer failed, so only a valid new policy file counts as success."""
    analyzer_log = GENERATOR_TMP / f"{library}.log"  # written there by PickleBall's script
    if output.exists():
        raise Stop(f"{output} exists before generation")
    runs, used = [], 0
    while used < ATTEMPT_LIMIT:
        for name in (analyzer_log, GENERATOR_TMP / f"{library}.cpg"):  # never read an earlier run's file
            name.unlink(missing_ok=True)
        started, clock = now(), time.monotonic()
        code, text, announced = run_once(command, folder, ATTEMPT_LIMIT - used)
        minutes = (time.monotonic() - clock) / 60
        problem, digest = None, None
        if output.exists():
            data = output.read_bytes()
            try:
                read_policy(data, model_class)
                digest = sha256(data)
            except Stop as error:
                problem = str(error)
        else:
            problem = "no policy file was written"
        if code != 0:  # a file beside an error is not trusted
            problem, digest = "stopped at the attempt limit" if code is None else f"exit code {code}", None
        # Announced failures are attempts of their own; the last one ended the run.
        used += announced + (1 if code is not None else 0)
        log = logs / f"{library}.run{len(runs) + 1}.txt"
        write_new(log, text.encode("utf-8"))
        runs.append({
            "started": started, "minutes": round(minutes, 4), "exit_code": code, "attempts_used": used,
            "problem": problem, "log": log.name, "log_sha256": sha256(log.read_bytes()),
        })
        if analyzer_log.exists():
            kept = logs / f"{library}.run{len(runs)}.analyzer.txt"
            write_new(kept, analyzer_log.read_bytes())
            runs[-1].update(analyzer_log=kept.name, analyzer_log_sha256=sha256(kept.read_bytes()))
        if digest:
            return {"status": "generated", "attempts": used, "retries": used - 1, "runs": runs,
                    "minutes_all_attempts": round(sum(r["minutes"] for r in runs), 4),
                    "minutes_last_run": runs[-1]["minutes"], "policy_sha256": digest}
        if output.exists():
            output.rename(logs / f"{library}.run{len(runs)}.rejected.json")
    return {"status": "missing", "attempts": used, "retries": used - 1, "runs": runs,
            "minutes_all_attempts": round(sum(r["minutes"] for r in runs), 4),
            "minutes_last_run": None, "policy_sha256": None}


# ---- Point 18: the separate copy ------------------------------------------------


def check_copy(copy, original, commit):
    """The copy is separate, at the exact commit, with no tracked file changed."""
    copy, original = copy.resolve(), original.resolve()
    if copy == original or copy in original.parents or original in copy.parents:
        raise Stop("The repository copy must be separate from the original")
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or git(copy, "rev-parse", "HEAD") != commit:
        raise Stop(f"The copy is not at commit {commit}")
    if git(copy, "status", "--porcelain", "--untracked-files=no"):
        raise Stop("A tracked file in the copy was changed")


def hashes(folder, skip=()):
    """Every file of a tree, except Git's own files and the skipped folders."""
    result = {}
    for path in sorted(folder.rglob("*")):
        parts = path.relative_to(folder)
        if path.is_file() and parts.parts[0] != ".git" and "__pycache__" not in parts.parts and not any(
            s == parts or s in parts.parents for s in skip
        ):
            result[str(parts)] = sha256(path.read_bytes())
    return result


def library_state(folder):
    """Commit, patch and added files of the source, or None if it is not a Git checkout.
    PickleBall's PyAnnote patch only adds files, which "git diff" does not show."""
    if not (folder / ".git").exists():  # the analyzed folder can be src/ inside the checkout
        folder = folder.parent
        if not (folder / ".git").exists():
            return None
    difference = subprocess.run(
        ["git", "-C", str(folder), "diff", "--full-index", "HEAD"], capture_output=True, check=True).stdout
    names = subprocess.run(
        ["git", "-C", str(folder), "ls-files", "--others", "-z"], capture_output=True, check=True).stdout
    state = {"commit": git(folder, "rev-parse", "HEAD"), "patch_sha256": sha256(difference) if difference else None}
    files = {n: sha256((folder / n).read_bytes()) for n in sorted(names.decode("utf-8").split("\0")) if n}
    return {**state, "added_files": files} if files else state


CANDIDATE = "candidate, the PickleBall commit is not confirmed"
GENERATOR_INPUTS = ("evaluation", "analyze/analyze.sc", "analyze/joern.diff", "Dockerfile.generate")


def same_inputs(copy, original):
    """{path: Git object}. Stops unless both commits hold the same generator inputs, so that
    the choice between them cannot change a policy. pickleball-generate.py differs in one line
    that runs only when that file is started directly (preregistration, section 1)."""
    found = {}
    for path in GENERATOR_INPUTS:
        found[path] = git(copy, "rev-parse", f"HEAD:{path}")
        if found[path] != git(original, "rev-parse", f"HEAD:{path}"):
            raise Stop(f"{path} differs between the two commits")
    functions = [(folder / "pickleball-generate.py").read_text(encoding="utf-8").split("if __name__ ==")[0]
                 for folder in (copy, original)]
    if functions[0] != functions[1]:
        raise Stop("pickleball-generate.py differs in the part that the main script uses")
    return {**found, "pickleball-generate.py, imported part, sha256": sha256(functions[0].encode("utf-8"))}


def generate(policy, copy, original, commit, libraries, status, core_file=None, added=None, commits=None):
    """Generate one policy for each library. Returns the record, also saved in the copy."""
    check_copy(copy, original, commit)
    same = same_inputs(copy, original) if status == CANDIDATE else None
    evaluation = copy / "evaluation"
    text = (evaluation / "manifest.toml").read_text(encoding="utf-8")
    settings = read_manifest(text)
    # The manifest names the analyzer by absolute path, so the copy must be mounted there.
    if Path(settings["system"]["analyzer_path"]).resolve() != (copy / "analyze/analyze.sc").resolve():
        raise Stop("The manifest's analyzer_path does not lead to this copy of the repository")
    folder_name = policy.replace("_", "-")
    out, logs = evaluation / f"policies-{folder_name}", evaluation / f"logs-{folder_name}"
    manifest = evaluation / f"manifest-{folder_name}.toml"
    for path in (out, logs, manifest):
        if path.exists():
            raise Stop(f"{path} already exists; nothing is overwritten")
    cache = evaluation / (settings["system"]["cache_dir"] if policy == "p2" else f"cache-{folder_name}")
    if not cache.is_dir():
        raise Stop(f"The cache folder {cache} does not exist")
    if policy.startswith("p5"):
        check_p5_cache(core_file, cache)
    added = {n: entry for n, entry in (added or {}).items() if n in libraries}
    settings.update({f"libraries.{n}": entry for n, entry in added.items()})
    unknown = [n for n in libraries if f"libraries.{n}" not in settings]
    if unknown:
        raise Stop(f"No manifest entry for {unknown}")
    for name in libraries:
        source = evaluation / settings["system"]["libraries_dir"] / settings[f"libraries.{name}"]["library_path"]
        if not source.is_dir():
            raise Stop(f"The source of {name} is not at {source}")
        if name in (commits or {}) and library_state(source) != {"commit": commits[name], "patch_sha256": None}:
            raise Stop(f"The source of {name} is not the unpatched commit {commits[name]}")

    # Library sources are large and are tracked by their own commit and patch.
    # Joern keeps its own project files in evaluation/workspace; no policy is read from there.
    workspace = evaluation / "workspace"
    if workspace.exists():
        shutil.rmtree(workspace)
    own = [Path("evaluation/libraries"), Path("evaluation/workspace"), *(p.relative_to(copy) for p in (out, logs))]
    write_new(manifest, copied_manifest(text, f"policies-{folder_name}/", None if policy == "p2" else f"{cache.name}/", added)
              .encode("utf-8"))
    out.mkdir()
    before = {"copy": hashes(copy, own), "original": hashes(original, [Path("evaluation/libraries")])}
    results = {}
    for name in libraries:
        entry = settings[f"libraries.{name}"]
        source = evaluation / settings["system"]["libraries_dir"] / entry["library_path"]
        command = ["python3", "generate-policies.py", manifest.name, "--fixtures", name]
        state = library_state(source)
        results[name] = generate_library(name, entry["model_class"], command, evaluation, out / f"{name}.json", logs)
        if library_state(source) != state:
            raise Stop(f"The source of {name} changed during generation")
        results[name].update(
            command=" ".join(command), folder=str(evaluation), original_output=str(out / f"{name}.json"),
            model_class=entry["model_class"], use_cpg=entry["use_cpg"], library=state,
        )
    after = {"copy": hashes(copy, own), "original": hashes(original, [Path("evaluation/libraries")])}
    if before != after:
        changed = sorted({k for t in before for k in before[t].keys() | after[t].keys()
                          if before[t].get(k) != after[t].get(k)})
        raise Stop(f"Generation changed files outside its own folder: {changed[:5]}")
    expected = {f"{n}.json" for n, r in results.items() if r["status"] == "generated"}
    if {p.name for p in out.iterdir()} != expected:
        raise Stop("The output folder holds a file that was not generated here")
    record = {
        "policy": policy, "status": status, "repository_commit": commit, "finished_at": now(),
        "original_manifest_sha256": sha256(text.encode("utf-8")),
        "manifest": manifest.name, "manifest_sha256": sha256(manifest.read_bytes()),
        "analyzer_sha256": sha256((copy / "analyze/analyze.sc").read_bytes()),
        "generator_sha256": sha256((evaluation / "generate-policies.py").read_bytes()),
        "cache": cache.name, "cache_sha256": hashes(cache), "attempt_limit": ATTEMPT_LIMIT,
        "added_entries": added,
        "core_sha256": sha256(core_file.read_bytes()) if policy.startswith("p5") else None,
        "same_in_both_commits": same, "original_commit": git(original, "rev-parse", "HEAD") if same else None,
        "nothing_else_changed": True, "files_checked": sum(len(t) for t in before.values()),
        "libraries": results,
    }
    write_new(logs / "generation.json", json_bytes(record))
    return record


SHARED = ("policy", "repository_commit", "analyzer_sha256", "generator_sha256", "original_manifest_sha256", "cache",
          "cache_sha256", "core_sha256", "attempt_limit")  # equal in two records that may be joined


def confirm_classes(pilot):
    """The class lists of control C1, from the candidates. Only their status changes."""
    files = {}
    for path in sorted((pilot / "policies-candidate/c1").glob("*.json")):
        listed = json.loads(path.read_text(encoding="utf-8"))
        if listed["status"] != CANDIDATE:
            raise Stop(f"{path.name} is not a candidate")
        files[path.name] = json_bytes({**listed, "status": "final"})
    if not files:
        raise Stop("There are no candidate class lists")
    for name, data in files.items():
        write_new(pilot / "policies/c1" / name, data)
    return sorted(files)


def add_libraries(target, files):
    """Join policies of further libraries, generated later with the same analyzer, cache and
    commit, to a final folder. Existing policies and logs stay as they are."""
    old, new = (json.loads(data) for data in ((target / "generation.json").read_bytes(), files["generation.json"]))
    different = [k for k in SHARED if old[k] != new[k]]
    if different or not old["status"] == new["status"] == "final":
        raise Stop(f"{target} cannot take these libraries: " + (", ".join(different) or "status") + " differs")
    if set(old["libraries"]) & set(new["libraries"]):
        raise Stop(f"{target} already exists; policies are never overwritten")
    record = {**old, "libraries": {**old["libraries"], **new["libraries"]},
              "nothing_else_changed": old["nothing_else_changed"] and new["nothing_else_changed"],
              "added_entries": {**old["added_entries"], **new["added_entries"]},
              "joined": [*old.get("joined", ()), {k: v for k, v in new.items() if k != "libraries"}]}
    for name, data in files.items():
        if name != "generation.json":
            write_new(target / name, data)
    (target / "generation.json").write_bytes(json_bytes(record))


def confirm(policy, pilot, commit):
    """Copy candidate policies as final ones. Nothing is generated and no policy changes."""
    if policy == "c1":
        return confirm_classes(pilot)
    source, target = pilot / "policies-candidate" / policy, pilot / "policies" / policy
    if target.exists():
        raise Stop(f"{target} already exists; policies are never overwritten")
    files = {str(p.relative_to(source)): p.read_bytes() for p in sorted(source.rglob("*")) if p.is_file()}
    record = json.loads(files["generation.json"])
    if record["status"] != CANDIDATE or record["repository_commit"] != commit:
        raise Stop("The candidate was made for another commit, or is not a candidate")
    for name, result in record["libraries"].items():
        if result["status"] == "generated" and sha256(files[f"{name}.json"]) != result["policy_sha256"]:
            raise Stop(f"{policy} for {name} changed after generation")
    record.update(status="final", confirmed_at=now(), candidate_record_sha256=sha256(files["generation.json"]))
    files["generation.json"] = json_bytes(record)
    for name, data in files.items():
        write_new(target / name, data)
    return sorted(files)


def collect(policy, copy, pilot):
    """Copy results only after checking them against the generation record."""
    folder_name = policy.replace("_", "-")
    out = copy / "evaluation" / f"policies-{folder_name}"
    record_file = copy / "evaluation" / f"logs-{folder_name}" / "generation.json"
    record = json.loads(record_file.read_text(encoding="utf-8"))
    target = pilot / ("policies-candidate" if record["status"] == CANDIDATE else "policies") / policy
    if target.exists() and record["status"] != "final":
        raise Stop(f"{target} already exists; policies are never overwritten")
    files = {"generation.json": record_file.read_bytes()}
    for name, result in record["libraries"].items():
        for run in result["runs"]:
            files[f"logs/{run['log']}"] = (record_file.parent / run["log"]).read_bytes()
            if sha256(files[f"logs/{run['log']}"]) != run["log_sha256"]:
                raise Stop(f"{run['log']} changed after generation")
            if "analyzer_log" in run:
                files[f"logs/{run['analyzer_log']}"] = (record_file.parent / run["analyzer_log"]).read_bytes()
                if sha256(files[f"logs/{run['analyzer_log']}"]) != run["analyzer_log_sha256"]:
                    raise Stop(f"{run['analyzer_log']} changed after generation")
        if result["status"] == "generated":
            data = (out / f"{name}.json").read_bytes()
            read_policy(data, result["model_class"])
            if sha256(data) != result["policy_sha256"]:
                raise Stop(f"{policy} for {name} changed after generation")
            files[f"{name}.json"] = data
    if target.exists():
        add_libraries(target, files)
        return sorted(files)
    for name, data in files.items():
        write_new(target / name, data)
    return sorted(files)


# ---- C1: every class in the library's own package --------------------------------


def package_classes(source, model_class):
    """Dotted names of all classes defined in the package that holds the model class.
    Read from the source text; the library is never imported. A class inside a
    function is left out, because pickle cannot refer to it."""
    package = Path(model_class.split(":", 1)[0]).parts[0]
    if package.endswith(".py") or not (source / package).is_dir():
        raise Stop(f"No package folder for {model_class}")
    names, unreadable = set(), []

    def visit(nodes, prefix):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                names.add(f"{prefix}.{node.name}")
                visit(node.body, f"{prefix}.{node.name}")
            elif not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                # classes under if, try or with at module or class level
                visit(ast.iter_child_nodes(node), prefix)

    for path in sorted((source / package).rglob("*.py")):
        relative = path.relative_to(source).with_suffix("")
        parts = relative.parts[:-1] if relative.name == "__init__" else relative.parts
        try:
            visit(ast.parse(path.read_bytes()).body, ".".join(parts))
        except (SyntaxError, ValueError):
            unreadable.append(str(path.relative_to(source)))
    return sorted(names), unreadable


# ---- Command line -----------------------------------------------------------------


def new_libraries(settings):
    """Libraries without an entry in PickleBall's manifest that the settings allow."""
    names = [n for n in rules.main_libraries(settings) if n in rules.NEW_ENTRIES] if settings["libraries"] != "original-four" else []
    return names + (["transformers_settings"] if settings["settings_policy"] != "none" else [])


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("p5-cache", "trim-cache", "generate", "collect", "c1-classes", "confirm"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test-data", action="store_true")
    mode.add_argument("--candidate-run", action="store_true")
    mode.add_argument("--approved-run", action="store_true")
    parser.add_argument("--copy", type=Path, help="separate copy of the PickleBall repository")
    parser.add_argument("--original", type=Path, help="the untouched repository (generate)")
    parser.add_argument("--commit", help="full commit the copy must be at (generate)")
    parser.add_argument("--policy", choices=(*POLICIES, "c1"))
    parser.add_argument("--core", type=Path, help="p1_core.json, or weightsonly.json for p5_59")
    parser.add_argument("--libraries", nargs="+", default=list(LIBRARIES))
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args(arguments)
    needs = {
        "p5-cache": ("core", "policy"), "trim-cache": ("core",), "collect": ("policy",), "c1-classes": (),
        "confirm": ("policy",),
        "generate": ("original", "commit", "policy"),
    }[args.command]
    missing = [n for n in needs if getattr(args, n) is None]
    if args.command == "generate" and (args.policy or "").startswith("p5") and not args.core:
        missing.append("core")
    if missing:
        parser.error(f"{args.command} needs --" + ", --".join(missing))

    if args.policy == "c1" and args.command != "confirm":
        parser.error("c1 is only for confirm; use c1-classes")
    if args.command == "confirm":  # reads the candidates only, so it needs no copy of PickleBall
        if not args.approved_run:
            raise Stop("confirm needs --approved-run")
        settings = rules.load(args.pilot, True, "generate")
        print("\n".join(confirm(args.policy, args.pilot, settings["pickleball_commit"])))
        return
    if args.copy is None:
        parser.error(f"{args.command} needs --copy")
    generator = args.copy / "evaluation/generate-policies.py"
    real = sha256(generator.read_bytes()) == REAL_GENERATOR_SHA256
    if args.test_data and real:
        raise Stop("This is the real PickleBall script, not test data")
    if not args.test_data and not real:
        raise Stop("evaluation/generate-policies.py is not the registered version")
    status = "final" if args.approved_run else CANDIDATE if args.candidate_run else "TEST, made-up data"
    if not args.test_data and args.core and args.policy != "p5_59":
        check_final_p1(args.core)
    evaluation = args.copy / "evaluation"

    if args.candidate_run:  # registered values only; the open commit is handled by same_inputs
        settings = rules.test_values(pickleball_commit=rules.COLUMBIA_COMMIT)
        assert (settings["libraries"], settings["settings_policy"]) == ("original-four", "none")
    else:
        settings = rules.load(args.pilot, args.approved_run, "generate")
    extra = {n: e for n, e in rules.NEW_ENTRIES.items() if n in new_libraries(settings)}
    for name in args.libraries:
        if name == "xtts":
            raise Stop("The XTTS model class needs an amendment of its own")
        if name in rules.NEW_ENTRIES and name not in extra:
            raise Stop(f"{name} is not among the libraries that the settings allow")
    if not args.test_data and args.command == "generate" and args.commit != settings["pickleball_commit"]:
        raise Stop(f"The settings name PickleBall commit {settings['pickleball_commit']}")

    if args.command == "p5-cache":
        if not args.policy.startswith("p5"):
            raise Stop("p5-cache is for p5 or p5_59")
        print(write_p5_cache(args.core, evaluation / f"cache-{args.policy.replace('_', '-')}"))
    elif args.command == "trim-cache":
        if not args.test_data:
            import torch
            if torch.__version__.split("+")[0] != TORCH_VERSION:
                raise Stop(f"The trimming rule needs PyTorch {TORCH_VERSION}, found {torch.__version__}")
        core = {comparable(n) for n in read_policy(args.core.read_bytes())["globals"]}
        record = trim_cache(evaluation / "cache", evaluation / "cache-p3", core, resolves_to_class)
        write_new(args.copy / "evaluation/cache-p3.record.json", json_bytes({"status": status, "files": record}))
        print(json.dumps(record, indent=2))
    elif args.command == "generate":
        record = generate(args.policy, args.copy, args.original, args.commit, args.libraries, status, args.core,
                          extra, rules.NEW_COMMITS if args.approved_run else None)
        for name, result in record["libraries"].items():
            print(f"{args.policy} {name}: {result['status']} after {result['attempts']} attempts")
    elif args.command == "collect":
        print("\n".join(collect(args.policy, args.copy, args.pilot)))
    else:
        manifest = read_manifest((evaluation / "manifest.toml").read_text(encoding="utf-8"))
        for name in args.libraries:
            entry = extra.get(name) or manifest[f"libraries.{name}"]
            source = evaluation / manifest["system"]["libraries_dir"] / entry["library_path"]
            classes, unreadable = package_classes(source, entry["model_class"])
            write_new(args.pilot / f"policies{'-candidate' if args.candidate_run else ''}/c1/{name}.json", json_bytes({
                "status": status, "classes": classes, "unreadable_files": unreadable,
                "library": library_state(source),
            }))
            print(f"c1 {name}: {len(classes)} classes, {len(unreadable)} unreadable files")


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
