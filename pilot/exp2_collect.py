#!/usr/bin/env python3
"""Experiment 2: turn a fixed listing of repositories into the files that tracing needs.

It does not search for repositories; exp2_listing.py does, once
its rules are approved. It needs data/exp2/repositories.json:
{"status": "final", "repositories": [{"repository", "revision", "tags", "files"}]}.
A real run stops until the settings in exp2_settings.py that it needs are decided.

  files      Offline. List the eligible files for exp2_trace.py: data/exp2/trace_files.json
  snapshot   Online. File hashes and model cards, for the link rules: data/exp2/hf_snapshot/
  download   Online. Save the eligible files to --models, at the listed revision. A file
             is only written to disk here, never opened as a pickle.

  trace-each Online. For disposable machines: download one file, trace it in a container without
             network that sees only this file, record trace and SHA-256, delete the file, go on.
             Can be continued after a stop. Writes --out (traces.jsonl) and its provenance.

  merge      Offline. Join the traces of several parts into data/exp2/traces.jsonl.

Every command needs --test-data or --approved-run. With --test-data the online commands
are refused. Requests carry no account and go to Hugging Face only.
"""

import argparse
import errno
import hashlib
import http.client
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import collect_hf_metadata as hub
import exp1
import exp2_settings as rules
import exp2_trace
from repro import Stop, json_bytes, sha256, write_file


FILE_LIMIT = 10 * 1000 ** 3  # bytes, used only with the setting file_limit = 10-gb
ATTEMPTS = 4  # downloads of one file in a row, as in collect_hf_metadata.py
ATTEMPT_LIMIT = 5  # Amendment 4, B.4: a repository is left out only after 5 failed attempts for it or its file,
GAP = 3600  # each at least this many seconds after the one before, while the same step works for another
FINAL_ANSWERS = (401, 403, 404, 410, 451)  # it does not exist or needs an account. All other errors are technical
MEMORY, SECONDS = "8g", 1700  # Amendment 4, G.7


NOT_AVAILABLE = exp2_trace.unavailable({"repository": "", "revision": "", "file": ""})["problems"][0]


class Unreachable(Exception):
    """The repository or file no longer exists at the recorded revision, or now needs an account."""


class Temporary(Exception):
    """A technical failure (Amendment 4, B.4). It says nothing about the file."""


class OwnFault(Temporary):
    """This machine or this script cannot do the step for any file. It never counts as an attempt."""


def count_failure(entries, error, step_works, clock=time.time):
    """Note one technical failure. entries are the earlier ones for the same repository or file.
    Returns True when the last allowed one was reached. A failure counts only if the same step
    works for another one at that moment, and only once in GAP seconds."""
    last = max((e["time"] for e in entries if e["counts"]), default=None)
    counts = not isinstance(error, OwnFault) and (last is None or clock() - last >= GAP) and step_works()
    entries.append({"time": int(clock()), "at": hub.now(), "error": str(error), "counts": bool(counts)})
    return sum(e["counts"] for e in entries) >= ATTEMPT_LIMIT


def allowed_address(url):
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and (host in ("huggingface.co", "hf.co") or host.endswith((".huggingface.co", ".hf.co")))


class CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_address(newurl):
            raise OwnFault(f"Redirect to a host that is not allowed: {urllib.parse.urlsplit(newurl).hostname}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(repository, revision, file, digest, target, opener=None, limit=None):
    """Save one file at its recorded revision, without an account. The hash must match.
    digest is None only when no hash was recorded before (first download, Experiment 2).
    A broken connection or a busy server is tried again, and then raises Temporary."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise Stop(f"{repository} has no exact revision")
    url = f"https://huggingface.co/{urllib.parse.quote(repository)}/resolve/{revision}/{urllib.parse.quote(file)}"
    opener = opener or urllib.request.build_opener(CheckedRedirects)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(30 * attempt)
        found, size, problem = hashlib.sha256(), 0, None
        try:
            with opener.open(url, timeout=60) as reply, open(part, "wb") as handle:
                announced = int((getattr(reply, "headers", None) or {}).get("Content-Length") or -1)
                while limit is None or max(size, announced) <= limit:
                    block = reply.read(1 << 20)
                    if not block:
                        break
                    size += len(block)
                    found.update(block)
                    handle.write(block)
        except urllib.error.HTTPError as error:
            # Only Hugging Face itself can say that a file is gone or closed. Its storage host says 403
            # when an address has expired, for example.
            answered_by = urllib.parse.urlsplit(error.filename or "").hostname  # the address that answered
            if error.code in FINAL_ANSWERS and answered_by == "huggingface.co":
                raise
            problem = f"HTTP {error.code} from {answered_by}"
        except (OSError, http.client.HTTPException) as error:
            if getattr(error, "errno", None) in (errno.ENOSPC, errno.EACCES, errno.EROFS):
                raise OwnFault(f"this machine cannot store the file: {error}") from None
            problem = repr(error)
        if problem is None and limit is not None and max(size, announced) > limit:
            part.unlink()
            raise Stop(f"larger than {limit} bytes, not downloaded")
        if problem is None and announced >= 0 and size != announced:
            problem = f"{size} of {announced} bytes arrived"
        if problem is None:
            break
    else:
        part.unlink(missing_ok=True)
        raise Temporary(problem)
    if digest is not None and found.hexdigest() != digest:
        part.unlink()
        raise Temporary(f"{repository}/{file} does not have the recorded SHA-256")
    part.rename(target)


def eligible_files(listing, settings=None, collected=()):
    """[{"repository", "revision", "file"}], by the rules that exp2.py applies to the listing."""
    result, settings = [], settings or rules.test_values()
    for r in sorted(listing, key=lambda r: r["repository"].lower()):
        cases = rules.cases_of(r, settings, collected)
        for file in sorted(r["files"]):
            name = exp1.bare_name(file)
            state = name == "training_args.bin" or exp1.TRAINING_STATE_FILE.fullmatch(name)
            if any(rules.is_eligible(c, name) and (c == exp1.SETTINGS_CASE or not state) for c in cases):
                result.append({"repository": r["repository"], "revision": r["revision"], "file": file})
    return result


PASSES = 4  # snapshot: rounds over repositories whose record failed for a temporary reason
PASS_PAUSE = 300  # seconds


OTHER_REVISION = "the reply is about another revision"
OVER_LIMIT = "tracing needs more than"
GIVEN_UP = f"{ATTEMPT_LIMIT} failed attempts"


def temporary(record):
    """Reading the record or the card failed for a technical reason, so it is tried again."""
    problems = [str(record.get(k) or "") for k in ("status", "card_status")]
    final = "|".join(f"HTTP {code}$" for code in FINAL_ANSWERS) + f"|{OTHER_REVISION}$|{GIVEN_UP}"
    return any(p.startswith("unavailable: ") and not re.match(f"unavailable: ({final})", p) for p in problems)


# The registered collector reads only the present revision. Amendment 4, G.6 fixes the revision, so this one
# more kind of address is allowed here. The file collect_hf_metadata.py is not changed.
AT_REVISION = re.compile(r"/api/models/[^/]+(/[^/]+)?/revision/[0-9a-f]{40}")


def record_at(repository, revision, files, cards):
    """One repository with file hashes and card, all at the given revision. Same fields as Experiment 1."""
    record = {"repository": repository, "traced_eligible_files": files, "retrieved_at": hub.now(), "status": "ok"}
    quoted = urllib.parse.quote(repository, safe="/")
    body, problem = hub.fetch(f"https://{hub.HOST}/api/models/{quoted}/revision/{revision}?blobs=true")
    if not problem:
        try:
            info = json.loads(body)
            problem = hub.structure_problem(info)
            if not problem and info["sha"] != revision:
                problem = OTHER_REVISION
        except (ValueError, RecursionError):
            problem = "reply is not JSON"
    if problem:
        return {**record, "status": f"unavailable: {problem}"}
    record.update(current_name=info["id"], revision=revision, last_modified=info.get("lastModified"),
                  base_model=(info.get("cardData") or {}).get("base_model"), card=None, card_status="no README.md",
                  files=sorted(({"path": i["rfilename"], "size": i.get("size"), "sha256": (i.get("lfs") or {}).get("sha256")}
                                for i in info["siblings"]), key=lambda i: i["path"]))
    if "README.md" in {f["path"] for f in record["files"]}:
        current = urllib.parse.quote(record["current_name"], safe="/")
        card, problem = hub.fetch(f"https://{hub.HOST}/{current}/raw/{revision}/README.md")
        if problem:
            return {**record, "card_status": f"unavailable: {problem}"}
        name = f"{repository.replace('/', '__')}.md"
        if cards:
            write_file(cards / name, card)
        record.update(card={"file": name, "sha256": sha256(card)}, card_status="ok")
    return record


def snapshot(wanted, listing_hash, folder):
    """Hashes and cards of every wanted repository. Temporary failures are tried again, and if they last,
    the command stops and goes on from there when it is started again. After ATTEMPT_LIMIT
    attempts, see count_failure, the repository is recorded as unavailable with all its failures."""
    final, partial = folder / "hf_metadata.json", folder / "hf_metadata.partial.json"
    if final.exists():
        raise Stop(f"{folder} already exists. A snapshot is never overwritten")
    (folder / "cards").mkdir(parents=True, exist_ok=True)
    by_repository, found = {}, {}
    for item in wanted:
        by_repository.setdefault((item["repository"], item["revision"]), []).append(item["file"])
    names = [r for r, _ in by_repository]
    if len(names) != len(set(names)):
        raise Stop("A repository is listed at two revisions, so its model card is not clear")
    if partial.exists():
        saved = json.loads(partial.read_text(encoding="utf-8"))
        if saved["trace_sha256"] != listing_hash:
            raise Stop("The unfinished snapshot was made from another listing")
        found = {r["repository"]: r for r in saved["repositories"]}
    save = lambda path: write_file(path, json_bytes({"trace_sha256": listing_hash, "finished_at": hub.now(),
                                                     "repositories": [found[r] for r in names if r in found]}))
    revisions = dict(by_repository.keys())

    def step_works():
        """Can a repository that was read before be read right now?"""
        known = next((r for r in names if r in found and found[r]["status"] == "ok" and not temporary(found[r])), None)
        return known is not None and record_at(known, revisions[known], [], None)["status"] == "ok"

    allowed, hub.ALLOWED_PATHS = hub.ALLOWED_PATHS, (*hub.ALLOWED_PATHS, AT_REVISION)
    try:
        for number in range(PASSES):
            left = [k for k in by_repository if k[0] not in found or temporary(found[k[0]])]
            if number and left:
                hub.time.sleep(PASS_PAUSE)
            for repository, revision in left:
                failures = found.get(repository, {}).get("temporary_failures", [])
                found[repository] = record_at(repository, revision, by_repository[repository, revision], folder / "cards")
                if failures:
                    found[repository]["temporary_failures"] = failures
                save(partial)
                hub.time.sleep(hub.PAUSE_SECONDS)
        for name in [r for r in names if temporary(found[r])]:
            record = found[name]
            field = "status" if record["status"] != "ok" else "card_status"
            if count_failure(record.setdefault("temporary_failures", []), record[field], step_works):
                record[field] = f"unavailable: {GIVEN_UP}, last: {record[field].split(': ', 1)[-1]}"
        save(partial)
    finally:
        hub.ALLOWED_PATHS = allowed
    left = [r for r in names if temporary(found[r])]
    if left:
        raise Stop(f"{len(left)} repositories could not be read because of temporary errors, such as {left[0]}. "
                   "Nothing is lost. Run the same command again later")
    save(final)  # the key is called trace_sha256 in Experiment 1. Here it holds the hash of the listing
    partial.unlink()
    return sum(r["status"] != "ok" for r in found.values()), len(found)


def download(wanted, records, models, opener=None):
    """Returns the files that could not be saved. exp2_trace.py then marks them incomplete."""
    missing = []
    for item in wanted:
        target = (models / item["repository"] / item["file"]).resolve()
        if models.resolve() not in target.parents:
            raise Stop(f"{item['file']!r} of {item['repository']} leaves the model folder")
        if target.exists():
            continue
        record = records.get(item["repository"], {})
        known = {f["path"]: f["sha256"] for f in record.get("files", [])} if record.get("revision") == item["revision"] else {}
        try:
            fetch(item["repository"], item["revision"], item["file"], known.get(item["file"]), target, opener)
        except (OSError, Stop, Temporary) as error:
            missing.append(f"{item['repository']}/{item['file']}: {error}")
    return missing


def snapshot_records(folder):
    """Revisions, sizes and hashes only. The model cards need not be on the tracing machine."""
    data = json.loads((folder / "hf_metadata.json").read_text(encoding="utf-8"))
    return data["trace_sha256"], {r["repository"]: r for r in data["repositories"]}


def share(wanted, part, parts):
    """One of several parts with whole repositories, for machines that work side by side."""
    names = sorted({w["repository"] for w in wanted})
    mine = set(names[part::parts])
    return [w for w in wanted if w["repository"] in mine]


def merge_parts(wanted, paths, out, final):
    """Join the parts. Every wanted file must be there exactly once."""
    traces = [json.loads(line) for p in paths for line in p.read_text(encoding="utf-8").splitlines()]
    key = lambda t: (t["repository"], t["revision"], t["file"])
    by_key = {key(t): t for t in traces}
    if len(by_key) != len(traces) or set(by_key) != {key(w) for w in wanted}:
        raise Stop("The parts do not hold every wanted file exactly once")
    if out.exists():
        raise Stop(f"{out} already exists. Traces are never overwritten")
    failed = {}
    for path in paths:  # every failed attempt is published with the traces
        attempts = path.with_suffix(".temporary.json")
        failed.update(json.loads(attempts.read_text(encoding="utf-8")) if attempts.exists() else {})
    write_file(out.with_name("failed_attempts.json"), json_bytes(failed))
    exp2_trace.write_results(out, [by_key[key(w)] for w in wanted], final)


# The tracer sees one read-only file and has no network, no other files and limited memory.
CONTAINER = ("docker", "run", "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt",
             "no-new-privileges", "--user", "65534:65534", "--memory", MEMORY, "--memory-swap", MEMORY, "--pids-limit", "64")


def container_command(image, model):
    here = Path(__file__).resolve().parent
    return [*CONTAINER, "-v", f"{here / 'exp2_trace.py'}:/exp2_trace.py:ro", "-v", f"{model.resolve()}:/model:ro",
            image, "timeout", "-k", "5", str(SECONDS), "python3", "-I", "/exp2_trace.py", "--one", "/model"]


def run_tracer(command, folder):
    """(exit code, output, errors, reached a limit). A container is always removed afterwards.
    Exit code 137 only says that something ended the tracer by force. It is the memory limit if Docker
    says so, and the time limit if that time has passed. Otherwise it is a technical failure."""
    docker, cid, started = command[0] == "docker", folder / "container-id", time.monotonic()
    if docker:
        command = [*command[:2], "--cidfile", str(cid), *command[2:]]
    try:
        run = subprocess.run(command, capture_output=True, text=True, timeout=SECONDS + 100)
        late, memory = time.monotonic() - started >= SECONDS, "MemoryError" in run.stderr
        if docker and cid.exists():
            state = subprocess.run(["docker", "inspect", "-f", "{{.State.OOMKilled}}", cid.read_text()], capture_output=True, text=True)
            memory = memory or state.stdout.strip() == "true"
        return run.returncode, run.stdout, run.stderr, memory or (late and run.returncode in (124, 137))
    finally:
        if docker and cid.exists():
            subprocess.run(["docker", "rm", "-f", cid.read_text()], capture_output=True)


def trace_each(wanted, records, work, out, final, limit, command, opener=None):
    """One file at a time. limit is the largest size to download, or None. Returns the traces.

    A finished trace is final, also if it reports a problem or reached a limit. After a technical
    failure (a lost connection, a damaged download, a tracer without a result) the file stays open,
    and the next run tries it again. After ATTEMPT_LIMIT attempts, see count_failure, it is given up."""
    failures_file, open_files = out.with_suffix(".temporary.json"), []
    failures = json.loads(failures_file.read_text(encoding="utf-8")) if failures_file.exists() else {}
    progress = out.with_suffix(".part.jsonl")
    done = []
    if progress.exists():
        whole = progress.read_bytes()
        whole = whole[:whole.rfind(b"\n") + 1]  # a power cut can leave half a line; that file is traced again
        progress.write_bytes(whole)
        done = [json.loads(line) for line in whole.splitlines()]
    key = lambda t: (t["repository"], t["revision"], t["file"])
    finished = {key(t) for t in done}

    def trace_one(folder, repository, revision, file, digest):
        fetch(repository, revision, file, digest, folder / "model", opener, limit)
        (folder / "model").chmod(0o444)
        try:
            code, output, _, limit_reached = run_tracer(command(folder / "model"), folder)
        except OSError as error:  # Docker is missing, for example
            raise OwnFault(str(error)) from None
        except subprocess.TimeoutExpired:
            raise Temporary("the container did not end") from None
        if limit_reached:
            raise Stop(f"{OVER_LIMIT} {MEMORY} of memory or {SECONDS} seconds (exit code {code})")
        if code in (125, 126, 127):
            raise OwnFault(f"the container did not start (exit code {code})")
        try:
            if code == 0:
                return json.loads(output)
        except ValueError:
            pass
        raise Temporary(f"the tracer ended without a result (exit code {code})")

    def step_works():
        """Can the smallest file that was traced before be downloaded and traced right now?"""
        sizes = {(n, r.get("revision"), f["path"]): f for n, r in records.items() for f in r.get("files", [])}
        known = min((key(t) for t in done if t["complete"]), key=lambda k: sizes.get(k, {}).get("size") or 0, default=None)
        if known is None:
            return False
        with tempfile.TemporaryDirectory(dir=work) as folder:
            try:
                return trace_one(Path(folder), *known, sizes.get(known, {}).get("sha256"))["complete"]
            except (Temporary, Stop, OSError):
                return False
    for item in wanted:
        if key(item) in finished:
            continue
        record = records.get(item["repository"], {})
        listed = {f["path"]: f for f in record.get("files", [])} if record.get("revision") == item["revision"] else {}
        entry = listed.get(item["file"], {})
        folder = Path(tempfile.mkdtemp(dir=work))
        try:
            if record.get("status", "ok") != "ok":  # G.6: not reachable at the recorded revision
                raise Unreachable(record["status"])
            if limit is not None and (entry.get("size") or 0) > limit:
                raise Stop(f"larger than {limit} bytes, not downloaded")
            trace = {**trace_one(folder, *key(item), entry.get("sha256")), **item}
        except (Unreachable, urllib.error.HTTPError) as error:
            trace = {**exp2_trace.unavailable(item), "problems": [NOT_AVAILABLE, str(error)]}
        except Stop as error:
            trace = exp2_trace.unavailable(item, str(error))
        except Temporary as error:
            name = "/".join(key(item))
            gone = count_failure(failures.setdefault(name, []), error, step_works)
            write_file(failures_file, json_bytes(failures))
            if not gone:
                open_files.append(name)
                continue
            trace = exp2_trace.unavailable(item, f"{GIVEN_UP}, last: {error}")
        finally:
            shutil.rmtree(folder)
        done.append(trace)
        with open(progress, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(trace, sort_keys=True) + "\n")
    if open_files:
        raise Stop(f"{len(open_files)} files are still open because of temporary errors, such as {open_files[0]}. "
                   "Nothing is lost. Run the same command again later")
    order = {key(item): n for n, item in enumerate(wanted)}
    done.sort(key=lambda t: order[key(t)])
    exp2_trace.write_results(out, done, final)
    progress.unlink(missing_ok=True)
    return done


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("files", "snapshot", "download", "trace-each", "merge"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test-data", action="store_true")
    mode.add_argument("--approved-run", action="store_true")
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--models", type=Path, help="download: folder outside the repository")
    parser.add_argument("--out", type=Path, help="trace-each: traces.jsonl")
    parser.add_argument("--part", type=int, default=0, help="trace-each: number of this part, from 0")
    parser.add_argument("--parts", type=int, default=1)
    parser.add_argument("--inputs", type=Path, nargs="+", help="merge: the traces of all parts")
    parser.add_argument("--image", help="trace-each: container image with Python, named by digest")
    args = parser.parse_args(arguments)
    if args.command in ("download", "trace-each") and not args.models:
        parser.error(f"{args.command} needs --models")
    if args.command == "trace-each" and (not args.out or "@sha256:" not in (args.image or "")):
        parser.error("trace-each needs --out and --image NAME@sha256:...")
    data = args.pilot.resolve() / "data/exp2"
    body = (data / "repositories.json").read_bytes()
    listing = json.loads(body)
    if args.approved_run != (listing["status"] == "final"):
        raise Stop("The listing is test data" if args.approved_run else "This is real data, not test data")
    if args.command == "merge" and not (args.inputs and args.out):
        parser.error("merge needs --inputs and --out")
    if args.test_data and args.command not in ("files", "merge"):
        raise Stop("Nothing is requested from Hugging Face for test data")
    settings = rules.load(args.pilot.resolve(), args.approved_run, "files")
    wanted = eligible_files(listing["repositories"], settings, listing.get("libraries", ()))
    if args.command == "files":
        (data / "trace_files.json").write_bytes(json_bytes(wanted))
        print(f"{len(wanted)} eligible files in {len({w['repository'] for w in wanted})} repositories")
    elif args.command == "merge":
        merge_parts(wanted, args.inputs, args.out, args.approved_run)
        print(f"{len(wanted)} traces joined")
    elif args.command == "snapshot":
        failed, total = snapshot(wanted, sha256(body), data / "hf_snapshot")
        print(f"{failed} of {total} repositories were unavailable")
    else:
        source, records = snapshot_records(data / "hf_snapshot") if args.command == "trace-each" else \
            exp1.load_snapshot(data / "hf_snapshot")
        if source != sha256(body):
            raise Stop("The Hugging Face snapshot was made from another listing")
        if args.command == "trace-each":
            if args.out.exists():
                raise Stop(f"{args.out} already exists. Traces are never overwritten")
            limit = FILE_LIMIT if settings["file_limit"] == "10-gb" else None
            traces = trace_each(share(wanted, args.part, args.parts), records, args.models, args.out, True, limit,
                                lambda model: container_command(args.image, model))
            print(f"Traced {len(traces)} files, {sum(not t['complete'] for t in traces)} incomplete")
            return
        missing = download(wanted, records, args.models)
        print("\n".join([f"{len(wanted) - len(missing)} of {len(wanted)} files are in place", *missing]))


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
