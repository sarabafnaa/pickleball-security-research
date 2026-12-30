#!/usr/bin/env python3
"""Experiment 2: read the public model listing once and choose the repositories.

Every rule here comes from part A of Amendment 4. The settings in exp2_settings.py stop a real run
until that amendment is in pilot/amendments.md with a date and an approval.

  collect  Online. Read all pages of the fixed queries once, without an account, and store each
           page as it arrived. When every page of every query is there, the read becomes
           data/exp2/listing/. That first complete read is the sample: after it, this command
           refuses to start. If a read breaks off, its pages and the reason stay in
           data/exp2/listing_interrupted/ and are never used. The next start begins again with
           the first query of the first library, with a new date.
  select   Offline. Can be repeated: a fault found here is corrected in this script and applied to
           the stored pages, never by reading again. Apply the rules and write data/exp2/repositories.json and
           data/exp2/selection_log.csv. --libraries names the main libraries and any reserve.

Every command needs --test-data or --approved-run. With --test-data nothing goes online.
"""

import argparse
import csv
import gzip
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

import collect_hf_metadata as hub
import exp1
import exp2_settings as rules
from repro import Stop, csv_bytes, json_bytes, sha256, write_file, write_outputs

SEED = "20261227|"
PUBLISHERS, REPOSITORIES = 100, 3
PAGE_SIZE = 1000
FIELDS = ("sha", "tags", "siblings", "gated")
LISTING_PATH = "/api/models"
LOG_HEADER = ("library", "publisher", "publisher_order", "repository", "repository_order", "result")
ATTEMPTS = 4
GATED = "needs an account or accepted terms"


def order_key(name):
    return sha256((SEED + name.lower()).encode("utf-8"))


# ---- Online -----------------------------------------------------------------------


def first_page(query):
    """The order is fixed by the time of creation. An order that moves during the read, such as
    popularity, could hide a repository between two pages."""
    parameter, value = query
    return f"https://{hub.HOST}{LISTING_PATH}?" + urllib.parse.urlencode(
        [(parameter, value), ("sort", "createdAt"), ("limit", PAGE_SIZE), *(("expand", f) for f in FIELDS)])


def check_listing_url(url):
    parts = urllib.parse.urlsplit(url)
    if (parts.scheme, parts.netloc, parts.path) != ("https", hub.HOST, LISTING_PATH):
        raise Stop(f"Not the public model listing: {url}")


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def fetch_page(url, opener=None):
    """(body, address of the next page or None). Any lasting failure stops the collection,
    because a missing page would silently shorten the list."""
    check_listing_url(url)
    opener = opener or urllib.request.build_opener(NoRedirects)
    request = urllib.request.Request(url, headers={"User-Agent": hub.USER_AGENT})
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(60 * attempt)  # 6 minutes in all, longer than Hugging Face's 5-minute limit
        try:
            with opener.open(request, timeout=120) as reply:
                body, link = reply.read(), reply.headers.get("Link") or ""
            if not isinstance(json.loads(body), list):  # a reply that was cut off is not valid JSON
                raise ValueError("the reply is not a list")
            following = re.search(r'<([^>]+)>\s*;\s*rel="next"', link)
            return body, following.group(1) if following else None
        except urllib.error.HTTPError as error:
            problem = f"HTTP {error.code}"
            if error.code != 429 and error.code < 500:
                break
        except (OSError, ValueError, hub.http.client.HTTPException) as error:
            problem = repr(error)
    raise Stop(f"The listing could not be read completely: {problem}")


def reduced(item):
    """The fields that the rules use. A missing field is an error, never a guess."""
    absent = [f for f in ("id", *FIELDS) if f not in item]
    if absent:
        raise Stop(f"The listing gives no {absent[0]} for {item.get('id')}")
    if not re.fullmatch(r"[0-9a-f]{40}", str(item["sha"])):
        raise Stop(f"{item['id']} has no exact revision in the listing")
    return {"repository": item["id"], "revision": item["sha"], "tags": item["tags"], "gated": item["gated"],
            "files": sorted(s["rfilename"] for s in item["siblings"])}


def all_arrived(note, libraries):
    """Whether every page of every query is there (Amendment 4, A.2)."""
    last = {(p["library"], tuple(p["query"])) for p in note["pages"] if p["last"]}
    return last == {(library, tuple(q)) for library in libraries for q in rules.QUERIES[library]}


def read_everything(pilot, libraries, status, fetch=fetch_page):
    """One read of the whole listing, all or nothing. Every page is stored as it arrived, before
    anything looks at what is in it. Returns the number of earlier reads that broke off."""
    folder, interrupted = pilot / "data/exp2/listing", pilot / "data/exp2/listing_interrupted"
    if folder.exists():
        raise Stop(f"{folder} exists. The listing is read once")
    broken = sorted(interrupted.glob("[0-9]*"))
    for old in broken:  # the computer stopped after the last page: that is a complete read
        if not (old / "read.json").exists():  # stopped before its record was there: a read that broke off
            continue
        note = json.loads((old / "read.json").read_text(encoding="utf-8"))
        if note["status"] == status and all_arrived(note, libraries):
            if note["ended"] != "complete":
                note.update(stopped_after_last_page=note["ended"], ended="complete")
                write_file(old / "read.json", json_bytes(note))
            old.rename(folder)
            print("An earlier read had received every page. It is the listing, and nothing is read again")
            return len(broken) - 1
    earlier = len(broken)
    if earlier:
        print(f"Earlier reads that broke off: {earlier}. They are kept and not used. Starting again from the first query")
    unfinished = interrupted / f"{earlier + 1:02d}"
    note = {"status": status, "started_at": hub.now(), "ended": "stopped without a message", "pages": []}
    save = lambda: write_file(unfinished / "read.json", json_bytes(note))
    save()  # from here on, even a power cut leaves a record
    try:
        for library in libraries:
            for number, query in enumerate(rules.QUERIES[library], 1):
                url, seen = first_page(query), set()
                while url:
                    if note["pages"]:  # before a page, so that nothing comes between the last page and the end
                        time.sleep(hub.PAUSE_SECONDS)
                    if url in seen:
                        raise Stop(f"The listing for {library} repeats a page")
                    seen.add(url)
                    body, following = fetch(url)
                    name = f"{library}-{number}-{len(seen):03d}.json.gz"
                    write_file(unfinished / name, gzip.compress(body, mtime=0))
                    note["pages"].append({"library": library, "query": list(query), "url": url, "file": name,
                                          "arrived_at": hub.now(), "sha256": sha256(body), "last": not following})
                    if all_arrived(note, libraries):
                        note.update(ended="complete", ended_at=hub.now())
                    save()
                    url = following
        unfinished.rename(folder)  # one step, so the listing is there completely or not at all
    except BaseException as error:
        if note["ended"] == "complete":  # only the renaming is missing, and the next start does it
            raise
        note.update(ended=f"{type(error).__name__}: {error}", ended_at=hub.now())
        save()
        raise
    if not earlier:
        try:
            interrupted.rmdir()
        except OSError:  # macOS may have left a file of its own there
            pass
    return earlier


# ---- Offline ----------------------------------------------------------------------


def is_member(library, r, settings):
    if settings["libraries"] != "original-four":
        return rules.library_of(r["repository"], r["tags"], r["files"], settings) == library
    return rules.belongs(library, r["repository"], {t.lower() for t in r["tags"]}) and any(
        rules.is_eligible(library, exp1.bare_name(f)) for f in r["files"])


def choose(library, listing, settings):
    """Return (chosen repositories, log rows) for one library."""
    records = {}
    for query in listing["queries"]:
        for r in query["repositories"]:
            records.setdefault(r["repository"].lower(), r)  # found by two queries: the first answer counts
    by_publisher, log = defaultdict(list), []
    for r in records.values():
        owner = exp1.publisher(r["repository"]) if "/" in r["repository"] else ""
        if not is_member(library, r, settings):
            log.append((library, owner, "", r["repository"], "", "does not belong here or has no eligible file"))
        elif not owner:
            log.append((library, "", "", r["repository"], "", "no publisher in the name"))
        elif r["gated"]:
            log.append((library, owner, "", r["repository"], "", GATED))
        else:
            by_publisher[owner].append(r)
    official = [p for p in rules.OFFICIAL[library] if p in by_publisher]
    others = sorted(set(by_publisher) - set(official), key=order_key)
    chosen = []
    for place, owner in [("official", p) for p in official] + list(enumerate(others, 1)):
        own = sorted(by_publisher[owner], key=lambda r: order_key(r["repository"]))
        for number, r in enumerate(own, 1):
            if place != "official" and place > PUBLISHERS:
                result = "publisher beyond the limit"
            elif place != "official" and number > REPOSITORIES:
                result = "repository beyond the limit"
            else:
                result = "chosen"
                chosen.append(r)
            log.append((library, owner, place, r["repository"], number, result))
    return chosen, log


def settings_repositories(pilot):
    """The settings case of Experiment 1, at the revisions recorded there. Reads names and
    revisions only, never coverage."""
    with open(pilot / "data/groups.csv", newline="", encoding="utf-8") as handle:
        names = [r["repository"] for r in csv.DictReader(handle) if r["test_case"] == exp1.SETTINGS_CASE]
    _, snapshot = exp1.load_snapshot(pilot / "data/hf_snapshot")
    entries, log = [], []
    for name in names:
        record = snapshot.get(name, {})
        files = [f["path"] for f in record.get("files") or [] if exp1.bare_name(f["path"]) == "training_args.bin"]
        usable = record.get("status") == "ok" and record.get("revision") and files
        if usable:
            entries.append({"repository": name, "revision": record["revision"], "tags": [], "files": files,
                            "settings_case": True})
        log.append((exp1.SETTINGS_CASE, exp1.publisher(name), "", name, "",
                    "chosen" if usable else "no revision or no settings file recorded in Experiment 1"))
    return entries, log


def stored_answers(folder, libraries, status):
    """{library: its queries with all answers}, from the stored pages, and the date of the read."""
    read = json.loads((folder / "read.json").read_text(encoding="utf-8"))
    if (read["status"], read["ended"]) != (status, "complete"):
        raise Stop("This is not a complete listing of this kind")
    listings = {library: {"queries": [{"query": list(q), "repositories": []} for q in rules.QUERIES[library]]} for library in libraries}
    finished = set()
    for page in read["pages"]:
        body = gzip.decompress((folder / page["file"]).read_bytes())
        if sha256(body) != page["sha256"]:
            raise Stop(f"{page['file']} changed after it arrived")
        if page["library"] in listings:
            query = next(q for q in listings[page["library"]]["queries"] if q["query"] == page["query"])
            query["repositories"] += [reduced(item) for item in json.loads(body)]
            if page["last"]:
                finished.add((page["library"], tuple(page["query"])))
    if finished != {(library, q) for library in libraries for q in rules.QUERIES[library]}:
        raise Stop("A query of the listing is missing or has no last page")
    return listings, read["started_at"][:10]


def one_answer_each(listings):
    """A repository found for two libraries, perhaps minutes apart, keeps its first answer everywhere."""
    first, result = {}, {}
    for library, listing in listings.items():
        result[library] = {**listing, "queries": [
            {**q, "repositories": [first.setdefault(r["repository"].lower(), r) for r in q["repositories"]]}
            for q in listing["queries"]]}
    return result


def select(listings, settings, settings_entries=(), settings_log=()):
    """repositories, log rows. The order of the output does not depend on the listing."""
    repositories, log = [], list(settings_log)
    if settings["libraries"] == "original-four":
        listings = one_answer_each(listings)
    for library, listing in listings.items():
        chosen, rows = choose(library, listing, settings)
        repositories += [{**{k: r[k] for k in ("repository", "revision", "tags", "files")}, "library": library} for r in chosen]
        log += rows
    if settings["libraries"] == "original-four":  # one entry per repository, also if two libraries chose it
        joined = {}
        for r in repositories:
            entry = joined.setdefault(r["repository"].lower(), {**{k: v for k, v in r.items() if k != "library"}, "chosen_for": []})
            entry["chosen_for"].append(r["library"])
        repositories = list(joined.values())
    repositories.sort(key=lambda r: r["repository"].lower())
    return repositories + sorted(settings_entries, key=lambda r: r["repository"].lower()), sorted(log, key=lambda r: tuple(map(str, r)))


def libraries_to_list(settings):
    """Reserves are listed on the same date, but the four registered libraries have none."""
    return rules.main_libraries(settings) + (rules.RESERVES if settings["libraries"] != "original-four" else ())


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("collect", "select"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test-data", action="store_true")
    mode.add_argument("--approved-run", action="store_true")
    parser.add_argument("--libraries", nargs="+", choices=rules.FIRST_MATCH)
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args(arguments)
    if args.test_data and args.command == "collect":
        raise Stop("Nothing is requested from Hugging Face for test data")
    pilot = args.pilot.resolve()
    settings = rules.load(pilot, args.approved_run, "listing")
    folder, status = pilot / "data/exp2/listing", "final" if args.approved_run else "TEST"
    if args.command == "collect":
        read_everything(pilot, libraries_to_list(settings), status)
        print("The listing is complete. It is not read again")
        return
    args.libraries = args.libraries or list(rules.main_libraries(settings))
    rules.check_collected(args.libraries, settings)
    listings, date = stored_answers(folder, args.libraries, status)
    extra = settings_repositories(pilot) if settings["settings_data"] == "experiment-1-revisions" else ((), ())
    left_out = sorted(row[3] for row in extra[1] if row[5] != "chosen")
    repositories, log = select(listings, settings, *extra)
    write_outputs(pilot, {
        "data/exp2/repositories.json": json_bytes(
            {"status": status, "listing_date": date, "libraries": args.libraries, "settings_left_out": left_out,
             "official_left_out": sorted({row[3] for row in log if row[5] == GATED and row[1] in rules.OFFICIAL[row[0]]}), "repositories": repositories}),
        "data/exp2/selection_log.csv": csv_bytes(LOG_HEADER, log)})
    for library in args.libraries:
        own = [r["repository"] for r in repositories if library in r.get("chosen_for", [r.get("library")])]
        print(f"{library}: {len(own)} repositories of {len({exp1.publisher(r) for r in own})} publishers")


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
