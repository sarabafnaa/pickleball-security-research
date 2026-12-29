#!/usr/bin/env python3
"""Collect Hugging Face metadata for the duplicate checks in the preregistration.

DRAFT for review. Do not use --collect until the preregistration is approved
and committed.

What it reads from Hugging Face, for repositories in the five test cases only:
  1. The public model record: file names, sizes, SHA-256 values and revision.
  2. The model card, README.md, as text.

It never requests a model file, sends no account token, and never prints or
stores the traced imports. It needs Python 3.9 or later and nothing else.

Step 1, offline. Checks the trace file and lists the repositories:
    python3 collect_hf_metadata.py surveys/traced_models.csv

Step 2, online, once, after approval:
    python3 collect_hf_metadata.py surveys/traced_models.csv --collect --out hf_snapshot
"""

import argparse
import ast
import datetime
import hashlib
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOST = "huggingface.co"
TRACE_SHA256 = "d8cc95e9d94054f52d8b4c3a68d2e34a264d867a469b927c535a69b73143237e"
USER_AGENT = "metadata-snapshot/1.0"
MAX_BYTES = 20_000_000  # no metadata record or card should come near this
ATTEMPTS = 4
PAUSE_SECONDS = 3.5  # fewer than 100 model cards in 5 minutes

# The only two kinds of address this script may open, redirects included.
ALLOWED_PATHS = (
    re.compile(r"/api/models/[^/]+(/[^/]+)?"),
    re.compile(r"/[^/]+(/[^/]+)?/raw/[0-9a-f]{40}/README\.md"),
)


class NotAllowed(Exception):
    """An address outside the two permitted kinds."""


def check_url(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.netloc != HOST:
        raise NotAllowed(url)
    if not any(pattern.fullmatch(parts.path) for pattern in ALLOWED_PATHS):
        raise NotAllowed(url)


class CheckedRedirects(urllib.request.HTTPRedirectHandler):
    """Follow a redirect (a renamed repository) only to a permitted address."""

    # Python 3.9 and 3.10 do not follow HTTP 308 themselves. This gives every version the same result.
    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        query = urllib.parse.urlsplit(req.full_url).query
        if query and not urllib.parse.urlsplit(newurl).query:
            newurl += "?" + query  # without blobs=true the reply has no hashes
        return super().redirect_request(req, fp, 307 if code == 308 else code, msg, headers, newurl)


OPENER = urllib.request.build_opener(CheckedRedirects)


def fetch(url):
    """Return (bytes, None) or (None, reason)."""
    check_url(url)
    reason = "not attempted"
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(5 * 2**attempt)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with OPENER.open(request, timeout=60) as response:
                body = response.read(MAX_BYTES + 1)
                expected = str(response.headers.get("Content-Length"))
            if expected.isdigit() and len(body) < min(int(expected), MAX_BYTES + 1):
                raise http.client.IncompleteRead(body)  # read() does not report this itself
            if len(body) > MAX_BYTES:
                return None, "response too large"
            return body, None
        except NotAllowed as error:
            return None, f"redirect refused: {error}"
        except urllib.error.HTTPError as error:
            reason = f"HTTP {error.code}"
            if error.code != 429 and error.code < 500:
                return None, reason
        except (OSError, http.client.HTTPException) as error:
            reason = f"network error: {error}"
    return None, reason


def read_rows(path):
    """Yield (line number, repository, tags, [(file name, imports)])."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if lines[-1] == "":
        lines.pop()
    for number, line in enumerate(lines, 1):
        repository, tags, *fields = line.split("|")
        if len(fields) % 3 == 1 and fields[-1] == "":
            fields.pop()
        if len(fields) % 3:
            sys.exit(f"Line {number} cannot be read as file, imports, extensions.")
        files = [(fields[i], fields[i + 1]) for i in range(0, len(fields), 3)]
        yield number, repository, {t.lower() for t in ast.literal_eval(tags)}, files


def canonical(files):
    """File names with their sets of imports, ignoring order (section 4)."""
    return frozenset(
        (name, frozenset(i.strip() for i in imports.split(",") if i.strip()))
        for name, imports in files
    )


def remove_repeats(rows):
    """Keep the first of identical rows; drop names whose rows differ."""
    by_name = {}
    for row in rows:
        by_name.setdefault(row[1].lower(), []).append(row)
    kept, conflicting, identical = [], [], 0
    for same_name in by_name.values():
        if len({canonical(row[3]) for row in same_name}) > 1:
            conflicting.append(same_name[0][1])
            continue
        identical += len(same_name) > 1
        kept.append(same_name[0])
    return kept, identical, sorted(conflicting, key=str.lower)


def eligible_names(case, names):
    if case in ("flair", "pyannote"):
        return [n for n in names if n == "pytorch_model.bin"]
    if case in ("yolov5", "ultralytics"):
        return [n for n in names if n.endswith(".pt")]
    return [n for n in names if n == "training_args.bin"]


def test_cases(repository, tags, names):
    """Map each test case (section 3) to its eligible traced file names."""
    cases = []
    if "flair" in tags:
        cases.append("flair")
    if tags & {"pyannote", "pyannote-audio"} or "pyannote" in repository.lower():
        cases.append("pyannote")
    if tags & {"ultralytics", "ultralyticsplus"}:
        cases.append("ultralytics")
    elif "yolov5" in tags:
        cases.append("yolov5")
    cases.append("transformers_settings")
    found = {case: sorted(eligible_names(case, names)) for case in cases}
    return {case: files for case, files in found.items() if files}


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def structure_problem(info):
    """Say what is wrong with the structure of a model record, or return None.

    The ID, revision and file list must be there. Other fields may be absent or null,
    but not of another type. base_model is kept as received: the owner writes it.
    """
    if not isinstance(info, dict):
        return "not a JSON object"
    if not matches(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)?", info.get("id")):
        return "missing or invalid repository ID"
    if not matches(r"[0-9a-f]{40}", info.get("sha")):
        return "missing or invalid revision"
    if not isinstance(info.get("lastModified"), (str, type(None))):
        return "invalid modification date"
    if not isinstance(info.get("cardData"), (dict, type(None))):
        return "invalid card data"
    if not isinstance(info.get("siblings"), list):
        return "missing or invalid file list"
    for number, item in enumerate(info["siblings"], 1):
        if not isinstance(item, dict) or not matches(r"(?s).+", item.get("rfilename")):
            return f"file entry {number} has no valid name"
        if type(item.get("size")) not in (int, type(None)):
            return f"file entry {number} has an invalid size"
        lfs = item.get("lfs")
        if not isinstance(lfs, (dict, type(None))):
            return f"file entry {number} has invalid hash data"
        digest = (lfs or {}).get("sha256")
        if digest is not None and not matches(r"[0-9a-f]{64}", digest):
            return f"file entry {number} has an invalid SHA-256"
    return None


def collect_one(repository, cases, cards_dir):
    record = {
        "repository": repository,
        "traced_eligible_files": cases,
        "retrieved_at": now(),
        "status": "ok",
    }
    quoted = urllib.parse.quote(repository, safe="/")
    body, problem = fetch(f"https://{HOST}/api/models/{quoted}?blobs=true")
    if problem:
        record["status"] = f"unavailable: {problem}"
        return record
    try:
        info = json.loads(body)
    except (ValueError, RecursionError):
        record["status"] = "unavailable: reply is not JSON"
        return record
    problem = structure_problem(info)
    if problem:
        record["status"] = f"unavailable: unexpected reply, {problem}"
        return record
    record["current_name"] = info["id"]
    record["revision"] = info["sha"]
    record["last_modified"] = info.get("lastModified")
    record["base_model"] = (info.get("cardData") or {}).get("base_model")
    record["files"] = sorted(
        (
            {
                "path": item["rfilename"],
                "size": item.get("size"),
                "sha256": (item.get("lfs") or {}).get("sha256"),
            }
            for item in info["siblings"]
        ),
        key=lambda item: item["path"],
    )

    record["card"] = None
    paths = {item["path"] for item in record["files"]}
    if "README.md" not in paths:
        record["card_status"] = "no README.md"
        return record
    current = urllib.parse.quote(record["current_name"], safe="/")
    card, problem = fetch(f"https://{HOST}/{current}/raw/{record['revision']}/README.md")
    if problem:
        record["card_status"] = f"unavailable: {problem}"
        return record
    card_name = repository.replace("/", "__") + ".md"
    (cards_dir / card_name).write_bytes(card)
    record["card"] = {"file": card_name, "sha256": hashlib.sha256(card).hexdigest()}
    record["card_status"] = "ok"
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("trace_file", type=Path)
    parser.add_argument("--collect", action="store_true", help="contact Hugging Face")
    parser.add_argument("--out", type=Path, help="new folder for the snapshot")
    args = parser.parse_args()
    if args.collect and not args.out:
        parser.error("--collect needs --out")

    digest = hashlib.sha256(args.trace_file.read_bytes()).hexdigest()
    if digest != TRACE_SHA256:
        sys.exit(f"Wrong trace file. SHA-256 is {digest}.")

    rows = list(read_rows(args.trace_file))
    kept, identical, conflicting = remove_repeats(rows)
    print(f"{len(rows)} rows, {identical} repeated names identical, {len(conflicting)} excluded:")
    for name in conflicting:
        print(f"  excluded: {name}")

    planned = {}
    for _, repository, tags, files in kept:
        cases = test_cases(repository, tags, [name for name, _ in files])
        if cases:
            planned[repository] = cases
    counts = {}
    for cases in planned.values():
        for case in cases:
            counts[case] = counts.get(case, 0) + 1
    for case, count in sorted(counts.items()):
        print(f"{case}: {count} repositories")
    print(f"{len(planned)} different repositories in total")

    if not args.collect:
        print("Offline check only. Nothing was requested from Hugging Face.")
        return

    cards_dir = args.out / "cards"
    args.out.mkdir(parents=True)  # stops if a snapshot already exists there
    cards_dir.mkdir()
    records = []
    ordered = sorted(planned, key=str.lower)
    for position, repository in enumerate(ordered, 1):
        record = collect_one(repository, planned[repository], cards_dir)
        records.append(record)
        print(f"[{position}/{len(ordered)}] {repository}: {record['status']}")
        time.sleep(PAUSE_SECONDS)

    snapshot = {"trace_sha256": digest, "finished_at": now(), "repositories": records}
    target = args.out / "hf_metadata.json"
    target.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    failed = sum(record["status"] != "ok" for record in records)
    print(f"Wrote {target}, SHA-256 {hashlib.sha256(target.read_bytes()).hexdigest()}")
    print(f"{failed} of {len(records)} repositories were unavailable.")


if __name__ == "__main__":
    main()
