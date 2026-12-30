"""Tests for the undecided rules of Experiment 2: settings, listing, and what each value does.

    python3 -m unittest test_exp2_settings

All data is SYNTHETIC. Nothing here goes online, reads a real model or uses a real result.
"""

import contextlib
import csv
import gzip
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import urllib.request
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from unittest import mock

import exp1
import exp2
import exp2_collect
import exp2_listing as listing
import exp2_policies as gen
import exp2_settings as rules
import exp2_trace as tracer
from repro import Stop
from test_exp2 import FakeRepository, facts, made_up_pickle, quiet

HERE = Path(__file__).resolve().parent
APPROVED = "## Amendment 4 — made up\n\n**Date:** 1 January 2000\n**Approved by:** nobody, this is a test\n"
AMENDMENT_4 = {
    "libraries": "expanded", "listing": "fixed-queries", "incomplete_traces": "exclude-repository",
    "suspicious_files": "set-aside", "rule4_raters": "two-people", "rule4_reuse": "reuse-stored",
    "missing_policy": "rule-out-little", "too_narrow": "every-reading", "seen_before": "decide-twice",
    "pickleball_commit": rules.COLUMBIA_COMMIT, "settings_policy": "training-arguments",
    "settings_data": "experiment-1-revisions", "file_limit": "10-gb",
}  # the earlier draft with more libraries, for the functions that can still handle it
ADOPTED = {**AMENDMENT_4, "libraries": "original-four", "suspicious_files": "keep", "rule4_reuse": "decide-again"}


def write_settings(pilot, values, status="TEST", amendment=4):
    path = pilot / rules.FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"status": status, "settings": {
        n: {"value": v, "amendment": amendment} for n, v in values.items()}}))


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.pilot = self.root / "pilot"
        self.pilot.mkdir()


class Settings(Folder):
    def test_nothing_decided_stops_every_step(self):
        for step, needed in rules.NEEDED.items():
            self.assertLessEqual(set(needed), set(rules.SETTINGS))
            with self.assertRaises(Stop) as caught:
                rules.load(self.pilot, True, step)
            self.assertEqual(set(re.findall(r"^  (\w+):", str(caught.exception), re.M)), set(needed))
        self.assertEqual(set(rules.NEEDED["run"]), set(rules.SETTINGS))

    def test_each_single_open_point_stops_the_run(self):
        (self.pilot / "amendments.md").write_text(APPROVED)
        write_settings(self.pilot, ADOPTED, "final")
        self.assertEqual(rules.load(self.pilot, True, "run"), ADOPTED)
        for name in rules.SETTINGS:
            write_settings(self.pilot, {**ADOPTED, name: None}, "final")
            with self.assertRaisesRegex(Stop, f"  {name}:"):
                rules.load(self.pilot, True, "run")

    def test_values_outside_round_8_need_an_approved_amendment(self):
        for name, (*_, options, _) in rules.SETTINGS.items():
            for value, (_, basis) in options.items():
                write_settings(self.pilot, {name: value}, "final")
                step = {**rules.NEEDED, "one": ()}
                with mock.patch.object(rules, "NEEDED", step):
                    (self.pilot / "amendments.md").write_text("## Amendment 2\n")
                    if basis == rules.NOT_ADOPTED:
                        with self.assertRaisesRegex(Stop, "not adopted"):
                            rules.load(self.pilot, True, "one")
                        continue
                    if basis == rules.ROUND_8:
                        self.assertEqual(rules.load(self.pilot, True, "one")[name], value)
                        continue
                    with self.assertRaisesRegex(Stop, "no Amendment 4"):
                        rules.load(self.pilot, True, "one")
                    (self.pilot / "amendments.md").write_text(APPROVED)
                    self.assertEqual(rules.load(self.pilot, True, "one")[name], value)
                    write_settings(self.pilot, {name: value}, "final", None)
                    with self.assertRaisesRegex(Stop, "names no amendment"):
                        rules.load(self.pilot, True, "one")

    def test_unfinished_amendments_are_refused(self):
        rules.check_amendment(APPROVED + "\n## Amendment 5 DRAFT\n", 4)
        for text in (APPROVED.replace("nobody, this is a test", "[TO BE CONFIRMED]"), APPROVED.replace("1 January 2000", ""),
                     APPROVED + "Reason: [SARA BAFNA'S OWN REASON]\n", APPROVED + "DRAFT\n", APPROVED.replace("4", "3")):
            with self.assertRaises(Stop, msg=text):
                rules.check_amendment(text, 4)

    @unittest.skipUnless("## Amendment 4" in (HERE / "amendments.md").read_text(encoding="utf-8"), "Amendment 4 is not in amendments.md")
    def test_the_values_are_those_of_the_amendment(self):
        rules.check_amendment((HERE / "amendments.md").read_text(encoding="utf-8"), 4)
        text = (HERE / "amendments.md").read_text(encoding="utf-8").split("## Amendment 4")[1]
        self.assertIn(rules.COLUMBIA_COMMIT, text)
        self.assertIn(rules.NEW_COMMITS["transformers_settings"], text)
        for library in rules.ORIGINAL:
            for value in (*(v for _, v in rules.QUERIES[library]), *rules.OFFICIAL[library]):
                self.assertIn(f"`{value}`", text)
        self.assertIn(f"`{listing.SEED}`", text)
        self.assertEqual(rules.load(HERE, True, "run"), ADOPTED)

    def test_wrong_files(self):
        for values, status, approved, words in (
            ({}, "TEST", True, "not final"), ({}, "final", False, "real run"), ({"colour": "red"}, "TEST", False, "Unknown"),
            ({"listing": "all"}, "TEST", False, "cannot be"),
        ):
            write_settings(self.pilot, values, status)
            with self.assertRaisesRegex(Stop, words):
                rules.load(self.pilot, approved, "run")

    def test_scripts_stop_before_reading_anything(self):
        """Every command of a real run that rests on an open rule, in a folder with nothing decided."""
        repository = FakeRepository(self.root / "repo", {})
        for command in (["collect"], ["select"]):
            with self.assertRaisesRegex(Stop, "must be decided first"), mock.patch.object(listing, "fetch_page") as fetch:
                listing.main([*command, "--approved-run", "--pilot", str(self.pilot)])
            fetch.assert_not_called()
        digest = exp1.sha256((repository.copy / "evaluation/generate-policies.py").read_bytes())
        with mock.patch.object(gen, "REAL_GENERATOR_SHA256", digest), mock.patch.object(gen, "check_final_p1"), \
                self.assertRaisesRegex(Stop, "must be decided first"):
            gen.main(["generate", "--approved-run", "--copy", str(repository.copy), "--original", str(repository.original),
                      "--commit", repository.commit, "--policy", "p2", "--pilot", str(self.pilot)])
        self.assertFalse((repository.copy / "evaluation/policies-p2").exists())


def item(name, tags=("fastai",), files=("model.pkl",), gated=False, sha="a" * 40):
    return {"id": name, "sha": sha, "tags": list(tags), "gated": gated, "siblings": [{"rfilename": f} for f in files]}


def answers(*items):
    return {"queries": [{"query": ["filter", "x"], "repositories": [listing.reduced(i) for i in items]}]}


EXPANDED = rules.test_values(libraries="expanded")


class Listing(Folder):
    def test_order_matches_the_written_example(self):
        order = sorted(("example-a", "example-b", "example-c"), key=listing.order_key)
        self.assertEqual([(n, listing.order_key(n)[:12]) for n in order], [
            ("example-b", "36b6866da500"), ("example-c", "42d01dd36b5e"), ("example-a", "ed1013020602")])
        self.assertEqual(listing.order_key("Example-A"), listing.order_key("example-a"))

    def test_limits_and_official_publishers(self):
        items = [item(f"pub{i}/m{j}") for i in range(130) for j in range(5)] + [item(f"fastai/m{j}") for j in range(7)]
        chosen, log = listing.choose("fastai", answers(*items), EXPANDED)
        count = {}
        for r in chosen:
            count.setdefault(r["repository"].split("/")[0], []).append(r["repository"])
        self.assertEqual(len(count), 101)
        self.assertEqual(len(count.pop("fastai")), 7)
        first = sorted({f"pub{i}" for i in range(130)}, key=lambda p: exp1.sha256(f"20261227|{p}".encode()))[:100]
        self.assertEqual(set(count), set(first))
        for owner, names in count.items():
            wanted = sorted((f"{owner}/m{j}" for j in range(5)), key=lambda n: exp1.sha256(f"20261227|{n}".encode()))[:3]
            self.assertEqual(set(names), set(wanted))
        self.assertEqual(len(log), len(items))
        backwards, _ = listing.choose("fastai", answers(*items[::-1]), EXPANDED)
        self.assertEqual({r["repository"] for r in backwards}, {r["repository"] for r in chosen})

    def test_what_is_left_out(self):
        items = [item("a/ok"), item("a/ok", sha="b" * 40), item("b/gated", gated="auto"), item("c/none", files=["README.md"]),
                 item("d/other", tags=["ultralytics", "fastai"], files=["best.pt", "model.pkl"]), item("legacy"),
                 item("e/tag", tags=["FastAI"], files=["sub/export.pkl"]), item("f/case", files=["Model.pkl"]),
                 item("g/second", tags=["ultralytics", "fastai"])]
        chosen, log = listing.choose("fastai", answers(*items), EXPANDED)
        self.assertEqual({(r["repository"], r["revision"][0]) for r in chosen}, {("a/ok", "a"), ("e/tag", "a"), ("g/second", "a")})
        reasons = {row[3]: row[5] for row in log}
        self.assertIn("account", reasons["b/gated"])
        self.assertIn("no publisher", reasons["legacy"])
        self.assertTrue(all("eligible" in reasons[n] for n in ("c/none", "d/other", "f/case")))

    def test_first_match(self):
        of = lambda name, tags, files, settings=EXPANDED: rules.library_of(name, tags, files, settings)
        self.assertEqual(of("a/xtts-x", ["yolov5", "flair"], ["x.pt", "pytorch_model.bin", "model.pth"]), "yolov5")
        self.assertEqual(of("a/xtts-x", ["yolov5"], ["model.pth"]), "xtts")
        self.assertEqual(of("a/x", ["ultralytics", "yolov5"], ["x.pt"]), "ultralytics")
        self.assertEqual(of("a/x", ["ultralytics"], ["optimizer.pt"]), None)
        self.assertEqual(of("a/x", ["setfit"], ["model_head.pkl"]), None)
        self.assertEqual(of("a/x", ["setfit"], ["model_head.pkl"], rules.test_values(libraries="expanded-with-setfit")), "setfit")

    def read(self, fetch, libraries=rules.ORIGINAL):
        with mock.patch.object(listing.time, "sleep"):
            with contextlib.redirect_stdout(io.StringIO()):
                return listing.read_everything(self.pilot, libraries, "TEST", fetch)

    def test_all_pages_are_read_once(self):
        pages = {}

        def fetch(url):
            listing.check_listing_url(url)
            place = len(pages)
            pages[url] = place
            return json.dumps([item(f"p{place}/m")]).encode(), url.split("&cursor")[0] + f"&cursor={place}" if place < 2 else None

        self.read(fetch, ["fastai"])
        folder = self.pilot / "data/exp2/listing"
        found, date = listing.stored_answers(folder, ["fastai"], "TEST")
        self.assertEqual([r["repository"] for r in found["fastai"]["queries"][0]["repositories"]], ["p0/m", "p1/m", "p2/m"])
        read = json.loads((folder / "read.json").read_text())
        self.assertEqual(date, read["started_at"][:10])
        self.assertEqual([p.name for p in folder.parent.iterdir()], ["listing"])  # nothing broke off
        with self.assertRaisesRegex(Stop, "missing or has no last page"):
            listing.stored_answers(folder, ["fastai", "flair"], "TEST")
        (folder / read["pages"][0]["file"]).write_bytes(gzip.compress(b"[]"))
        with self.assertRaisesRegex(Stop, "changed after"):
            listing.stored_answers(folder, ["fastai"], "TEST")

    def test_a_repeated_page_stops(self):
        with self.assertRaisesRegex(Stop, "repeats a page"):
            self.read(lambda url: (b"[]", url))

    def test_a_read_that_breaks_off_is_kept_and_never_used(self):
        folder, kept = self.pilot / "data/exp2/listing", self.pilot / "data/exp2/listing_interrupted"
        for number, (last, error) in enumerate(((0, Stop("HTTP 503")), (1, KeyboardInterrupt()), (5, Stop("no page")), (6, OSError("disk"))), 1):
            asked = []

            def fetch(url):
                asked.append(url)
                if len(asked) > last:
                    raise error
                return json.dumps([item("p/old")]).encode(), None

            with self.assertRaises(type(error)):
                self.read(fetch)
            self.assertFalse(folder.exists())
            record = json.loads((kept / f"{number:02d}/read.json").read_text())
            self.assertEqual(len(record["pages"]), last)
            self.assertEqual(len(list((kept / f"{number:02d}").glob("*.gz"))), last)
            self.assertIn(type(error).__name__, record["ended"])
            self.assertEqual(asked[0], listing.first_page(rules.QUERIES[rules.ORIGINAL[0]][0]))  # always from the start
        self.assertEqual(self.read(lambda url: (json.dumps([item("p/new")]).encode(), None)), 4)
        found, _ = listing.stored_answers(folder, rules.ORIGINAL, "TEST")
        self.assertIn("p/new", str(found))
        self.assertNotIn("p/old", str(found))
        self.assertEqual(len(list(kept.iterdir())), 4)
        before = {p: p.read_bytes() for p in folder.iterdir()}
        with self.assertRaisesRegex(Stop, "read once"):
            self.read(lambda url: self.fail("asked again"))
        self.assertEqual(before, {p: p.read_bytes() for p in folder.iterdir()})

    def test_a_power_cut_leaves_a_record_and_no_listing(self):
        with mock.patch.object(listing.hub, "now", side_effect=["2000-01-01T00:00:00", KeyboardInterrupt, KeyboardInterrupt]), self.assertRaises(KeyboardInterrupt):
            self.read(lambda url: (b"[]", None))
        record = json.loads((self.pilot / "data/exp2/listing_interrupted/01/read.json").read_text())
        self.assertEqual(record["ended"], "stopped without a message")
        self.assertFalse((self.pilot / "data/exp2/listing").exists())

    def test_a_folder_without_a_record_counts_as_broken_off(self):
        kept = self.pilot / "data/exp2/listing_interrupted/01"
        kept.mkdir(parents=True)
        (kept / "flair-1-001.json.gz").write_bytes(b"x")
        self.assertEqual(self.read(lambda url: (b"[]", None)), 1)
        self.assertEqual([p.name for p in kept.iterdir()], ["flair-1-001.json.gz"])  # kept as it was
        self.assertTrue((self.pilot / "data/exp2/listing/read.json").exists())

    def test_a_stop_after_the_last_page_is_still_the_one_read(self):
        """The program ends while it renames the folder, or the record was left without its last word."""
        data = self.pilot / "data/exp2"
        for ended in ("complete", "stopped without a message", "KeyboardInterrupt: "):
            with self.subTest(ended):
                shutil.rmtree(data, ignore_errors=True)
                with mock.patch.object(Path, "rename", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                    self.read(lambda url: (json.dumps([item("p/first")]).encode(), None))
                record = data / "listing_interrupted/01/read.json"
                note = json.loads(record.read_text())
                self.assertEqual(note["ended"], "complete")
                record.write_text(json.dumps({**note, "ended": ended}))
                self.assertEqual(self.read(lambda url: self.fail("asked again")), 0)
                self.assertIn("p/first", str(listing.stored_answers(data / "listing", rules.ORIGINAL, "TEST")[0]))

    def test_no_pause_between_the_last_page_and_the_end(self):
        order = []
        with mock.patch.object(listing.time, "sleep", lambda _: order.append("pause")), contextlib.redirect_stdout(io.StringIO()):
            listing.read_everything(self.pilot, ["fastai", "flair"], "TEST", lambda url: order.append("page") or (b"[]", None))
        self.assertEqual((order[0], order[-1], order.count("pause")), ("page", "page", order.count("page") - 1))

    def test_a_file_of_macos_does_not_disturb(self):
        broken = self.pilot / "data/exp2/listing_interrupted"
        broken.mkdir(parents=True)
        (broken / ".DS_Store").write_bytes(b"")
        self.assertEqual(self.read(lambda url: (b"[]", None)), 0)
        self.assertTrue((self.pilot / "data/exp2/listing/read.json").exists())

    def test_a_fault_in_processing_never_needs_a_second_read(self):
        """A complete read with an answer that the script cannot handle stays, and select stops."""
        broken = {k: v for k, v in item("a/b").items() if k != "gated"}
        self.read(lambda url: (json.dumps([broken]).encode(), None))
        folder = self.pilot / "data/exp2/listing"
        with self.assertRaisesRegex(Stop, "no gated"):
            listing.stored_answers(folder, rules.ORIGINAL, "TEST")
        corrected = lambda i: {"repository": i["id"]}
        with mock.patch.object(listing, "reduced", corrected):
            self.assertIn("a/b", str(listing.stored_answers(folder, rules.ORIGINAL, "TEST")))

    def test_one_reply(self):
        def opener(body, link=None):
            reply = io.BytesIO(body)
            reply.headers = {"Link": link} if link else {}
            result = mock.Mock()
            result.open.side_effect = lambda *a, **k: reply
            return result

        url = listing.first_page(("search", "xtts"))
        self.assertIn("search=xtts&sort=createdAt&limit=1000&expand=sha&expand=tags&expand=siblings&expand=gated", url)
        self.assertEqual(listing.fetch_page(url, opener(b"[]", f'<{url}&cursor=x>; rel="next"')), (b"[]", url + "&cursor=x"))
        with mock.patch.object(listing.time, "sleep"), self.assertRaisesRegex(Stop, "completely"):
            listing.fetch_page(url, opener(b'[{"id": '))
        with mock.patch.object(listing.time, "sleep"), self.assertRaisesRegex(Stop, "completely"):
            listing.fetch_page(url, opener(b'{"error": "busy"}'))
        for bad in ("http://huggingface.co/api/models?x", "https://example.com/api/models", "https://huggingface.co/api/datasets"):
            with self.assertRaisesRegex(Stop, "Not the public"):
                listing.fetch_page(bad, opener(b"[]"))
        for change in ({"sha": None}, {"gated": ...}):
            broken = {k: v for k, v in {**item("a/b"), **change}.items() if v is not ...}
            with self.assertRaises(Stop):
                listing.reduced(broken)

    def test_nothing_goes_online_with_test_data(self):
        with self.assertRaisesRegex(Stop, "Nothing is requested"):
            listing.main(["collect", "--test-data", "--pilot", str(self.pilot)])

    def test_reserves_come_in_order(self):
        for good in (["ultralytics", "flair", "fastai"], ["ultralytics", "flair", "fastai", "yolov5", "pyannote"]):
            rules.check_collected(good, EXPANDED)
        for bad in (["ultralytics", "flair"], ["ultralytics", "flair", "fastai", "pyannote"], ["ultralytics", "flair", "fastai", "setfit"]):
            with self.assertRaises(Stop):
                rules.check_collected(bad, EXPANDED)


def joblib_file(kind="f8", shape=(2, 1), aligned=True, body=None):
    """What joblib.dump writes for {'coef': array}, built by hand with pickle opcodes."""
    number = lambda n: b"K" + bytes([n])
    dtype = b"cnumpy\ndtype\n" + f"X{chr(len(kind))}\0\0\0{kind}".encode() + b"\x89\x88\x87R"
    text = lambda s: b"X" + len(s).to_bytes(4, "little") + s.encode()
    state = text("subclass") + b"cnumpy\nndarray\n" + text("shape") + b"(" + b"".join(map(number, shape)) + b"t"
    state += text("order") + text("C") + text("dtype") + dtype + text("allow_mmap") + b"\x88"
    if aligned:
        state += text("numpy_array_alignment_bytes") + number(16)
    head = (b"\x80\x04clib\nHead\n)\x81}" + text("coef") + b"cjoblib.numpy_pickle\nNumpyArrayWrapper\n)\x81}("
            + state + b"ub")
    if body is None:
        body = b"\x0b" * 16  # not a pickle opcode, so reading it as one would fail
    padding = 16 - (len(head) + 1) % 16
    return head + (bytes([padding]) + b"\xff" * padding if aligned else b"") + body + b"s" + b"}b."


class JoblibFiles(unittest.TestCase):
    NAMES = {"lib.Head", "joblib.numpy_pickle.NumpyArrayWrapper", "numpy.ndarray", "numpy.dtype"}

    def trace(self, data):
        t = tracer.trace_bytes(data)
        return t.globals, t.invocations, t.problems

    def test_array_data_is_skipped(self):
        for options in ({}, {"aligned": False}, {"kind": "U2"}, {"kind": "i4", "shape": (4,)}, {"kind": "f8", "shape": (0, 3), "body": b""},
                        {"kind": "b1", "shape": (), "body": b"\1"}):
            self.assertEqual(self.trace(joblib_file(**options)), (self.NAMES, {"numpy.dtype"}, []), options)

    def test_names_in_object_arrays_are_found(self):
        inner = made_up_pickle(["os.system"])
        names, calls, problems = self.trace(joblib_file("O8", aligned=False, body=inner))
        self.assertEqual((names, calls, problems), (self.NAMES | {"os.system"}, {"numpy.dtype", "os.system"}, []))

    def test_what_cannot_be_read_is_incomplete(self):
        for data, words in ((joblib_file("V8"), "type"), (joblib_file(shape=(200, 200)), "too early"),
                            (joblib_file("f8", (3, 1)), "too early|readable|stack"), (b"x\x9c\0\0", "readable")):
            self.assertRegex(" ".join(self.trace(data)[2]), words)


class Values(unittest.TestCase):
    """What a value of a setting does, on small examples."""

    def entry(self, name, *files, tags=("ultralytics",), **more):
        return {"repository": name, "revision": "r", "tags": list(tags), "files": list(files), **more}

    def trace(self, name, file, calls=("lib.x",), complete=True, problem="broken"):
        return {"repository": name, "revision": "r", "file": file, "sha256": None, "globals": sorted(calls),
                "invocations": sorted(calls), "complete": complete, "problems": [] if complete else [problem]}

    def prepare(self, entries, traces, snapshot=None, decisions=None, stored=(), collected=("ultralytics", "flair", "fastai"), **values):
        settings = rules.test_values(libraries="expanded", **values)
        return exp2.prepared_files(entries, traces, snapshot or {}, decisions, settings, collected, stored)

    def test_untraceable_repositories(self):
        entries = [self.entry("a/x", "1.pt", "2.pt", "training_args.bin"), self.entry("b/y", "3.pt")]
        traces = [self.trace("a/x", "1.pt"), self.trace("a/x", "2.pt", complete=False), self.trace("a/x", "training_args.bin"),
                  self.trace("b/y", "3.pt")]
        files, data = self.prepare(entries, traces, incomplete_traces="exclude-repository")
        self.assertEqual({c: set(r) for c, r in data["selected"].items() if r}, {"ultralytics": {"b/y"}})
        self.assertEqual((data["incomplete"], len(data["untraceable"])), ([], 1))
        self.assertIn(b"a/x,ultralytics,2.pt,broken", files["data/exp2/untraceable.csv"])
        self.assertEqual(files["data/exp2/exclusions.csv"].count(exp2.UNTRACEABLE.encode()), 2)
        _, data = self.prepare(entries, traces)
        self.assertEqual((len(data["incomplete"]), set(data["selected"]["ultralytics"])), (1, {"a/x", "b/y"}))

    def test_suspicious_calls(self):
        for name, found in (("os.system", 1), ("os.path.join", 1), ("builtins.eval", 1), ("__builtin__.exec", 1),
                            ("osmosis.f", 0), ("builtins.set", 0), ("torch.os", 0)):
            self.assertEqual(len(rules.suspicious_calls([name])), found, name)

    def test_setting_aside_keeps_links_through_a_repository(self):
        """a and c are copies of the suspicious b, so they stay one group without it."""
        entries = [self.entry(n, "best.pt") for n in ("a/x", "b/y", "c/z", "d/w")]
        traces = [self.trace("a/x", "best.pt"), self.trace("b/y", "best.pt", ["os.system"]), self.trace("c/z", "best.pt"),
                  {**self.trace("d/w", "best.pt"), "globals": ["lib.x", "os.system"]}]  # imported, not called
        hashes = {"a/x": ["1"], "b/y": ["1", "2"], "c/z": ["2"], "d/w": []}
        snapshot = {n: {"files": [{"path": "best.pt", "sha256": h} for h in own]} for n, own in hashes.items()}
        files, data = self.prepare(entries, traces, snapshot, suspicious_files="set-aside")
        self.assertEqual(set(data["selected"]["ultralytics"]), {"a/x", "c/z", "d/w"})
        self.assertEqual(data["sizes"]["ultralytics"][:2], (3, 2))
        self.assertIn(b"b/y,os.system", files["data/exp2/suspicious.csv"])
        self.assertEqual(self.prepare(entries, traces, snapshot)[1]["sizes"]["ultralytics"][:2], (4, 2))

    def test_generic_names_per_library(self):
        for tags, file, groups in ((["fastai"], "model.pkl", 2), (["fastai"], "export.pkl", 2), (["ultralytics"], "special.pt", 1)):
            _, data = self.prepare([self.entry(n, file, tags=tags) for n in ("a/x", "b/y")], [self.trace(n, file) for n in ("a/x", "b/y")])
            self.assertEqual(data["sizes"][tags[0]][:2], (2, groups))

    def test_settings_case_of_experiment_1(self):
        entries = [self.entry("a/x", "1.pt", "training_args.bin"), self.entry("a/x", "training_args.bin", settings_case=True, revision="old"),
                   self.entry("b/y", "training_args.bin", settings_case=True)]
        traces = [self.trace("a/x", "1.pt"), {**self.trace("a/x", "training_args.bin"), "revision": "old"},
                  self.trace("b/y", "training_args.bin", (), False, "file not available")]
        _, data = self.prepare(entries, traces, settings_data="experiment-1-revisions")
        self.assertEqual((set(data["selected"][exp1.SETTINGS_CASE]), data["unreachable"], data["incomplete"]), ({"a/x"}, ["b/y"], []))
        wanted = exp2_collect.eligible_files(entries, rules.test_values(libraries="expanded", settings_data="experiment-1-revisions"), ("ultralytics",))
        self.assertEqual({(w["repository"], w["revision"], w["file"]) for w in wanted}, {
            ("a/x", "r", "1.pt"), ("a/x", "old", "training_args.bin"), ("b/y", "r", "training_args.bin")})

    def decisions(self, header, rows):
        body = exp1.csv_bytes(header, rows)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "d.csv"
            path.write_bytes(body)
            return exp1.read_decisions(path)

    def test_stored_decisions_and_raters(self):
        entries = [self.entry(n, "best.pt") for n in ("a/x", "b/y", "c/z")]
        traces = [self.trace(n, "best.pt") for n in ("a/x", "b/y", "c/z")]
        text = "Copied from y. Trained on z."
        snapshot = {"a/x": {"files": [], "card_text": text}}
        first, second = ("ultralytics", "a/x", "b/y", "card", "Copied from y."), ("ultralytics", "a/x", "c/z", "card", "Trained on z.")
        stored = self.decisions(exp1.AI_HEADER, [(*first, "yes", "no", "unresolved", "made up"),
                                                 ("ultralytics", "a/x", "gone/w", "card", "old", "yes", "yes", "yes", "")])
        human = self.decisions(exp1.DECISION_HEADER, [(*second, "no", "no", "no", *[""] * (len(exp1.DECISION_HEADER) - 8))])
        files, data = self.prepare(entries, traces, snapshot, None, stored, rule4_reuse="reuse-stored")
        self.assertEqual([tuple(c) for c in data["candidates"]], [second])  # only this one is still to be decided
        _, data = self.prepare(entries, traces, snapshot, human, stored, rule4_reuse="reuse-stored")
        self.assertEqual(data["reused"], [("ultralytics", "a/x", "b/y")])
        self.assertEqual(len(exp1.unresolved_pairs(data["decisions"], data["links"], data["groups"])), 1)
        snapshot["a/x"]["card_text"] = "Copied from y, reworded. Trained on z."
        self.assertEqual(self.prepare(entries, traces, snapshot, None, stored, rule4_reuse="reuse-stored")[1]["reused"], [])
        snapshot["a/x"]["card_text"] = text
        both = self.decisions(exp1.DECISION_HEADER, [(*s, "no", "no", "no", *[""] * (len(exp1.DECISION_HEADER) - 8)) for s in (first, second)])
        with self.assertRaisesRegex(Stop, "already decided"):
            self.prepare(entries, traces, snapshot, both, stored, rule4_reuse="reuse-stored")
        with self.assertRaisesRegex(Stop, "two people"):
            self.prepare(entries, traces, snapshot, human, rule4_raters="anything else")
        with self.assertRaisesRegex(Stop, "AI ratings"):
            self.prepare(entries, traces, snapshot, stored)

    def test_missing_policy_rules_out_little(self):
        kinds = {"helps": facts(p4=F(1, 2), rescue=F(1, 5), rescued=5, uncovered=30), "flat": facts(),
                 "missing": facts(rescue=None), "missing low": facts(p4=F(1, 2), rescue=None, uncovered=30)}
        for names in product(kinds, repeat=3):
            chosen = {f"l{i}": dict(kinds[n]) for i, n in enumerate(names)}
            got = exp2.decide(chosen, True, "rule-out-little")
            expected = exp2.HELPS if names.count("helps") >= 2 else exp2.LITTLE if set(names) == {"flat"} else exp2.INCONCLUSIVE
            self.assertEqual(got["label"], expected, names)
            self.assertEqual("prevented rule T6" in got["reason"], any("missing" in n for n in names))
        self.assertEqual(exp2.decide({"a": facts(), "b": facts(rescue=None)}, True, "rule-out-little")["label"], exp2.NO_DECISION)


class WholeRun(Folder):
    """SYNTHETIC listing to report with all values of the Amendment 4 text. Three libraries of 10 publishers; in each,
    7 share a learned name, some need a name only the analyzer finds, the rest need a name of their own.
    Flair also has a repository that calls os.system, and fastai one that cannot be traced."""

    LIBRARY = {"ultralytics": ("best.pt", "yolov11"), "flair": ("pytorch_model.bin", "flair"), "fastai": ("model.pkl", "fastai")}

    def build(self, static, plan=None, publishers=10, values=None, problem=None):
        values = {**AMENDMENT_4, **(values or {})}
        write_settings(self.pilot, values)
        files, answers_ = {}, {n: [] for n in rules.FIRST_MATCH}
        for library, (file, package) in self.LIBRARY.items():
            for i in range(publishers):
                place = i - (publishers - 3)
                own = f"{package}.shared" if place < 0 else f"{package}.model.Static{place}" if place < static[library] else f"{package}.only{i}"
                calls = ["torch.A", own] + (["types.CodeType"] if library == "fastai" else [])
                files[f"{library[:2]}pub{i}/{library}-{i:02}", file] = made_up_pickle(calls, ["torch.A"] * len(files))
        files["evil/flair-evil", "pytorch_model.bin"] = made_up_pickle(["flair.shared", "os.system"])
        files["odd/fastai-odd", "model.pkl"] = b"broken"
        tag = {file: library for library, (file, _) in self.LIBRARY.items()}
        for name, file in files:
            answers_[tag[file]].append(item(name, [tag[file]], [file]))
        data = self.pilot / "data/exp2"
        (data / "listing").mkdir()
        pages = []
        for library, items in answers_.items():
            for number, query in enumerate(rules.QUERIES[library]):
                body = json.dumps([] if number else items).encode()
                (data / f"listing/{library}-{number}").write_bytes(gzip.compress(body))
                pages.append({"library": library, "query": query, "file": f"{library}-{number}", "last": True,
                              "sha256": tracer.hashlib.sha256(body).hexdigest()})
        (data / "listing/read.json").write_text(json.dumps(
            {"status": "TEST", "ended": "complete", "started_at": "2000-01-01T00:00:00", "pages": pages}))
        self.experiment_1(files)
        quiet(listing.main, ["select", "--test-data", "--pilot", str(self.pilot)])
        quiet(exp2_collect.main, ["files", "--test-data", "--pilot", str(self.pilot)])
        for (name, file), body in files.items():
            path = self.root / "models" / name / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        quiet(tracer.main, ["--test-data", "--files", str(data / "trace_files.json"), "--root", str(self.root / "models"),
                            "--out", str(data / "traces.jsonl")])
        if problem:  # what the collection script notes for a file that it could not trace
            traces = [json.loads(line) for line in (data / "traces.jsonl").read_text().splitlines()]
            tracer.write_results(data / "traces.jsonl", [
                tracer.unavailable(t, problem) if t["repository"] == "odd/fastai-odd" else t for t in traces], False)
        (data / "hf_snapshot/cards").mkdir(parents=True)
        body = (data / "repositories.json").read_bytes()
        (data / "hf_snapshot/hf_metadata.json").write_text(json.dumps({"trace_sha256": exp1.sha256(body), "repositories": [
            {"repository": r["repository"], "status": "ok", "base_model": None, "card": None, "files": []}
            for r in json.loads(body)["repositories"]]}))
        self.policies({**{n: {} for n in self.LIBRARY if n in rules.NEW_ENTRIES}, "transformers_settings": {}, **(plan or {})})
        return quiet(exp2.main, ["prepare", "--test-data", "--pilot", str(self.pilot)])

    def experiment_1(self, files):
        old = self.pilot / "data"
        (old / "hf_snapshot/cards").mkdir(parents=True)
        (old / "groups.csv").write_text("test_case,repository,publisher,group,merge_reason\n" + "".join(
            f"transformers_settings,set{i}/m{i},set{i},set{i},\n" for i in range(4)) + "flair,flpub0/flair-00,flpub0,flpub0,\n")
        (old / "hf_snapshot/hf_metadata.json").write_text(json.dumps({"trace_sha256": "0" * 64, "repositories": [
            {"repository": f"set{i}/m{i}", "status": "ok" if i else "HTTP 401", "revision": "c" * 40 if i else None,
             "files": [{"path": "training_args.bin", "sha256": None}]} for i in range(4)]}))
        for i in (1, 2):  # set3 is gone since then
            files[f"set{i}/m{i}", "training_args.bin"] = made_up_pickle(["transformers.shared"], ["torch.A"] * i)
        (old / "rule4_decisions.csv").write_bytes(exp1.csv_bytes(exp1.AI_HEADER, []))
        (old / "traces.jsonl").write_text("".join(json.dumps({"repository": r}) + "\n" for r in (
            "flpub0/flair-00", "ulpub8/ultralytics-08")))

    def policies(self, plan):
        repository = FakeRepository(self.root / "repo", plan)
        libraries = ["--libraries", *(package for _, package in self.LIBRARY.values()), "transformers_settings"]
        here = ["--pilot", str(self.pilot)]
        repository.run("p5-cache", "--policy", "p5", "--core", str(repository.core), *here)
        with mock.patch.object(gen, "resolves_to_class", lambda name: name == "torch.B"):
            repository.run("trim-cache", "--core", str(repository.core), *here)
        for policy in ("p2", "p3", "p5"):
            repository.generate(policy, *here, *libraries)
            repository.run("collect", "--policy", policy, *here)
        repository.run("c1-classes", *here, *libraries)
        (self.pilot / "policies/p1_core.json").write_bytes(repository.core.read_bytes())
        self.repository = repository

    def run_it(self):
        self.shown = quiet(exp2.main, ["run", "--test-data", "--pilot", str(self.pilot), "--core59", str(self.repository.core59)])
        self.summary = (self.pilot / "results/exp2/summary.md").read_text()
        return json.loads((self.pilot / "results/exp2/decision.json").read_text())

    def rows(self, name):
        with open(self.pilot / "results/exp2" / name, newline="") as handle:
            return list(csv.DictReader(handle))

    def test_report(self):
        shown = self.build({"ultralytics": 2, "flair": 2, "fastai": 0})
        self.assertIn("Data gate: 3 of 3", shown)
        decision = self.run_it()
        self.assertEqual((decision["label"], decision["exploratory"]), (exp2.HELPS, False))
        self.assertEqual(decision["settings"], AMENDMENT_4)
        main = {r["test_case"]: r for r in self.rows("library_results.csv") if r["analysis"] == exp1.MAIN}
        for library, rescue in (("ultralytics", "0.200000"), ("flair", "0.200000"), ("fastai", "0.000000")):
            r = main[library]
            self.assertEqual((r["repositories"], r["coverage_p4"], r["rescue"]), ("10", "0.700000", rescue), library)
        self.assertEqual(main[exp1.SETTINGS_CASE]["repositories"], "2")
        # With the suspicious repository: 11 groups, itself uncovered. By hand 7/11 and 2/11.
        wide = next(r for r in self.rows("library_results.csv") if r["analysis"] == exp2.SUSPICIOUS_IN)
        self.assertEqual((wide["test_case"], wide["coverage_p4"], wide["rescue"]), ("flair", "0.636364", "0.181818"))
        # Without the repositories of Experiment 1, Flair and Ultralytics have 9 each and miss the 10 needed.
        self.assertEqual(decision["state_together_with_the_decision"], [f"{exp2.SEEN_OUT}: {exp2.NO_DECISION}"])
        self.assertIn(exp2.SEEN_OUT, self.shown)
        for words in ("TEST OUTPUT", "not preregistered", "evil/flair-evil (os.system)", "fully traced: fastai 1",
                      "Left out: set0/m0, set3/m3", "New libraries, to be read apart from the original four: fastai", "fastai P4 2 to 2",
                      f"But {exp2.SEEN_OUT}"):
            self.assertIn(words, self.summary)
        counts = [r for r in self.rows("permission_counts.csv") if (r["test_case"], r["policy"]) == ("fastai", "P4")]
        self.assertEqual({r["invocations_cloudpickle_or_codetype"] for r in counts}, {"1"})
        before = {p: p.read_bytes() for p in (self.pilot / "results").rglob("*") if p.is_file()}
        self.run_it()
        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_a_file_over_a_limit_is_named_in_the_report(self):
        for problem in (f"{exp2_collect.OVER_LIMIT} 8g of memory or 1800 seconds (exit code 137)", "larger than 10 bytes, not downloaded"):
            with self.subTest(problem):
                self.setUp()
                self.build({"ultralytics": 2, "flair": 2, "fastai": 0}, problem=problem)
                self.run_it()
                self.assertIn(f"- Files over a size limit, not traced: odd/fastai-odd/model.pkl ({problem}).", self.summary)

    def test_missing_policy(self):
        self.build({"ultralytics": 2, "flair": 0, "fastai": 0}, {"fastai": {"failures": 99}})
        decision = self.run_it()
        self.assertEqual(decision["label"], exp2.INCONCLUSIVE)
        self.assertIn("prevented rule T6", decision["reason"])
        main = {r["test_case"]: r for r in self.rows("library_results.csv") if r["analysis"] == exp1.MAIN}
        self.assertEqual((main["fastai"]["coverage_p6"], main["fastai"]["rescue"]), ("", ""))

    def test_a_reserve_is_needed_before_coverage(self):
        shown = self.build({"ultralytics": 2, "flair": 2, "fastai": 0}, publishers=9)
        self.assertIn("Add the next reserve before computing coverage: yolov5", shown)
        with self.assertRaisesRegex(Stop, "add the reserve yolov5"):
            self.run_it()
        self.assertFalse((self.pilot / "results").exists())

    def test_there_is_no_switch_to_ai_ratings(self):
        with self.assertRaisesRegex(Stop, "rule4_raters cannot be"):
            self.build({"ultralytics": 2, "flair": 2, "fastai": 0}, values={"rule4_raters": "two-ai-passes"})

    def test_reused_ai_ratings_make_the_decision_exploratory_everywhere(self):
        with mock.patch.object(exp2, "reused_decisions", lambda *_: [dict(zip(exp1.DECISION_HEADER, (
                "flair", "flpub1/flair-01", "flpub2/flair-02", "name", "x", "no", "no", "no", "")))]), \
                mock.patch.object(exp1, "rule4_links", lambda *_: []):
            self.build({"ultralytics": 2, "flair": 2, "fastai": 0})
            decision = self.run_it()
        self.assertEqual((decision["label"], decision["exploratory"]), (exp2.HELPS + exp2.EXPLORATORY, True))
        self.assertTrue(all(v.endswith(exp2.EXPLORATORY) for v in decision["sensitivity_checks"].values()))
        self.assertTrue(self.shown.startswith(decision["label"]))

    def test_setfit_kept(self):
        with mock.patch.object(WholeRun, "LIBRARY", {**self.LIBRARY, "setfit": ("model_head.pkl", "setfit")}):
            self.build({"ultralytics": 2, "flair": 0, "fastai": 0, "setfit": 2}, values={"libraries": "expanded-with-setfit"})
            decision = self.run_it()
        self.assertEqual(decision["label"], exp2.HELPS)
        self.assertIn(f"{exp2.NO_SETFIT}: {exp2.INCONCLUSIVE}", decision["state_together_with_the_decision"])

    def test_changed_setting_after_prepare_stops(self):
        self.build({"ultralytics": 2, "flair": 2, "fastai": 0})
        write_settings(self.pilot, {**AMENDMENT_4, "suspicious_files": "keep"})
        with self.assertRaisesRegex(Stop, "run prepare again"):
            self.run_it()


class NewPolicies(Folder):
    def test_only_allowed_libraries(self):
        repository = FakeRepository(self.root / "repo", {"fastai": {}, "setfit": {}})
        go = lambda name: repository.generate("p2", "--pilot", str(self.pilot), "--libraries", name)
        with self.assertRaisesRegex(Stop, "not among"):
            go("fastai")
        write_settings(self.pilot, AMENDMENT_4)
        for name, words in (("setfit", "not among"), ("xtts", "amendment of its own")):
            with self.assertRaisesRegex(Stop, words):
                go(name)
        go("fastai")
        text = (repository.copy / "evaluation/manifest-p2.toml").read_text()
        self.assertEqual(gen.read_manifest(text)["libraries.fastai"], rules.NEW_ENTRIES["fastai"])
        self.assertNotIn("fastai", (repository.copy / "evaluation/manifest.toml").read_text())
        self.assertEqual(repository.record("p2")["added_entries"], {"fastai": rules.NEW_ENTRIES["fastai"]})

    def test_source_must_be_the_fixed_commit(self):
        repository = FakeRepository(self.root / "repo", {"fastai": {}})
        with self.assertRaisesRegex(Stop, "not the unpatched commit"):
            gen.generate("p2", repository.copy, repository.original, repository.commit, ["fastai"], "TEST", None,
                         rules.NEW_ENTRIES, rules.NEW_COMMITS)


class TraceEach(unittest.TestCase):
    """One file at a time, as on a disposable machine. The container is replaced by a plain process."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.work = Path(folder.name), Path(folder.name) / "work"
        self.work.mkdir()
        self.body, self.seen = made_up_pickle(["torch.A"]), []
        self.wanted = [{"repository": f"a/{n}", "revision": "1" * 40, "file": "m.pt"} for n in ("good", "changed", "large")]
        digest = tracer.hashlib.sha256(self.body).hexdigest()
        self.records = {f"a/{n}": {"revision": "1" * 40, "files": [{"path": "m.pt", "size": size, "sha256": d}]}
                        for n, size, d in (("good", 9, digest), ("changed", 9, "0" * 64), ("large", 1001, digest))}

    def run_it(self, command=None):
        test = self

        class Opener:
            def open(self, url, timeout):
                test.seen.append(url)
                test.assertLessEqual(len(list(test.work.rglob("*.part*"))) + len(list(test.work.rglob("model"))), 1)
                return tracer.io.BytesIO(test.body)

        return exp2_collect.trace_each(self.wanted, self.records, self.work, self.root / "traces.jsonl", False, 1000,
                                  command or (lambda m: [sys.executable, "-I", str(HERE / "exp2_trace.py"), "--one", str(m)]), Opener())

    def finish(self):
        """Run the command again until nothing is open, as the instructions say. Time passes in between."""
        with mock.patch.object(exp2_collect, "GAP", 0):
            for _ in range(exp2_collect.ATTEMPT_LIMIT):
                try:
                    return self.run_it()
                except Stop as problem:
                    self.assertIn("still open", str(problem))
            self.fail("a file stayed open after the last attempt")

    def test_a_crash_is_repeated_and_a_limit_is_final(self):
        self.wanted = self.wanted[:1]
        with self.assertRaisesRegex(Stop, "still open"):
            self.run_it(lambda m: ["sh", "-c", "exit 1"])
        with self.assertRaisesRegex(Stop, "still open"):
            self.run_it(lambda m: ["echo", "half a res"])
        for code in (124, 137):  # ended by force, but neither the memory nor the time was used up
            with self.assertRaisesRegex(Stop, "still open"):
                self.run_it(lambda m: ["sh", "-c", f"exit {code}"])
        with mock.patch.object(exp2_collect, "SECONDS", 0):
            self.assertIn("more than 8g of memory or 0 seconds", self.run_it(lambda m: ["sh", "-c", "exit 137"])[0]["problems"][0])

    def test_docker_decides_what_was_the_memory_limit(self):
        """A stand-in for Docker notes its calls. The container always ends with 137."""
        self.wanted, calls = self.wanted[:1], self.root / "calls"
        for says, result in (("false", "still open"), ("true", "more than 8g of memory")):
            fake = self.root / says / "docker"
            fake.parent.mkdir()
            fake.write_text(f'#!/bin/sh\necho "$1" >> {calls}\ncase $1 in\nrun) echo made-up-id > "$3"; exit 137;;\ninspect) echo {says};;\nesac\n')
            fake.chmod(0o755)
            with mock.patch.dict("os.environ", {"PATH": f"{fake.parent}:{os.environ['PATH']}"}):
                try:
                    shown = self.run_it(lambda m: exp2_collect.container_command("x@sha256:0", m))[0]["problems"][0]
                except Stop as problem:
                    shown = str(problem)
            self.assertIn(result, shown)
        self.assertEqual(calls.read_text().split(), ["run", "inspect", "rm"] * 2)  # always removed

    def test_only_hugging_face_itself_can_say_that_a_file_is_gone(self):
        for host, error in (("huggingface.co", urllib.error.HTTPError), ("cdn-lfs.hf.co", exp2_collect.Temporary)):
            class Opener:
                def open(self, url, timeout):
                    raise urllib.error.HTTPError(f"https://{host}/x", 403, "made up", {}, None)

            with mock.patch.object(exp2_collect.time, "sleep"), self.assertRaises(error):
                exp2_collect.fetch("a/b", "1" * 40, "m.pt", None, self.work / "m", Opener())

    def test_each_file_is_traced_and_deleted(self):
        good, changed, large = self.finish()
        self.assertEqual((good["complete"], good["globals"], good["repository"]), (True, ["torch.A"], "a/good"))
        self.assertEqual(good, {**tracer.record("a/good", "1" * 40, "m.pt", self.body)})
        self.assertIn("SHA-256", changed["problems"][0])
        self.assertIn("larger than 1000 bytes", large["problems"][0])
        self.assertFalse([u for u in self.seen if "large" in u])  # never requested
        self.assertEqual(sum("changed" in u for u in self.seen), exp2_collect.ATTEMPT_LIMIT)
        self.assertEqual(list(self.work.iterdir()), [])
        self.assertEqual(len((self.root / "traces.jsonl").read_text().splitlines()), 3)

    def test_a_stopped_run_continues(self):
        with self.assertRaises(KeyboardInterrupt):
            self.run_it(lambda m: (_ for _ in ()).throw(KeyboardInterrupt()))
        self.assertEqual(list(self.work.iterdir()), [])
        first = self.finish()[0]
        self.assertTrue(first["complete"])

    def test_a_half_written_line_is_traced_again(self):
        self.finish()
        lines = (self.root / "traces.jsonl").read_bytes().splitlines(True)
        (self.root / "traces.jsonl").rename(self.root / "whole")
        (self.root / "traces.part.jsonl").write_bytes(lines[0] + lines[1][:40])
        (self.root / "traces.temporary.json").unlink()
        self.finish()
        self.assertEqual((self.root / "traces.jsonl").read_bytes(), (self.root / "whole").read_bytes())

    def test_a_fault_of_this_machine_never_excludes_a_file(self):
        with mock.patch.object(exp2_collect, "GAP", 0):
            for _ in range(exp2_collect.ATTEMPT_LIMIT + 2):
                for command in (lambda m: ["/no/such/docker"], lambda m: ["sh", "-c", "exit 125"]):
                    with self.assertRaisesRegex(Stop, "still open"):
                        self.run_it(command)
        self.assertTrue(self.finish()[0]["complete"])

    def test_a_failure_counts_only_while_the_step_works_for_another(self):
        clock, works = [0], [True]
        count = lambda entries, error=exp2_collect.Temporary("HTTP 503"): exp2_collect.count_failure(
            entries, error, lambda: works[0], lambda: clock[0])
        entries = []
        for run in range(4):
            self.assertFalse(count(entries))
            self.assertFalse(count(entries))  # again at once: does not count
            clock[0] += exp2_collect.GAP
        works[0] = False
        self.assertFalse(count(entries))
        works[0] = True
        self.assertFalse(count(entries, exp2_collect.OwnFault("disk full")))
        self.assertTrue(count(entries))
        self.assertEqual(sum(e["counts"] for e in entries), 5)

    def test_a_file_that_the_server_never_delivers(self):
        test = self

        class Opener:
            def open(self, url, timeout):
                if "changed" in url:
                    raise urllib.error.HTTPError(url, 503, "busy", {}, None)
                return tracer.io.BytesIO(test.body)

        run = lambda: exp2_collect.trace_each(
            self.wanted, self.records, self.work, self.root / "traces.jsonl", False, 1000,
            lambda m: [sys.executable, "-I", str(HERE / "exp2_trace.py"), "--one", str(m)], Opener())
        with mock.patch.object(exp2_collect, "GAP", 0), mock.patch.object(exp2_collect.time, "sleep"):
            for _ in range(exp2_collect.ATTEMPT_LIMIT - 1):
                with self.assertRaisesRegex(Stop, "1 files are still open"):
                    run()
            self.assertIn("5 failed attempts", run()[1]["problems"][0])

    def test_parts_cover_every_file_once(self):
        wanted = [{"repository": f"a/{n // 2}", "revision": "1" * 40, "file": f"{n}.pt"} for n in range(11)]
        parts = [exp2_collect.share(wanted, k, 4) for k in range(4)]
        self.assertEqual(sorted(w["file"] for p in parts for w in p), sorted(w["file"] for w in wanted))
        self.assertTrue(all(len({k for k, p in enumerate(parts) if any(w["repository"] == r for w in p)}) == 1
                            for r in {w["repository"] for w in wanted}))  # a repository is never split
        paths = []
        for k, p in enumerate(parts):
            paths.append(self.root / f"p{k}.jsonl")
            tracer.write_results(paths[-1], [tracer.unavailable(w) for w in p], False)
        out = self.root / "all.jsonl"
        for wrong in (paths[1:], [*paths, paths[0]]):
            with self.assertRaises(Stop):
                exp2_collect.merge_parts(wanted, wrong, out, False)
        exp2_collect.merge_parts(wanted, paths, out, False)
        self.assertEqual([json.loads(x)["file"] for x in out.read_text().splitlines()], [w["file"] for w in wanted])

    def test_the_container_is_closed(self):
        command = " ".join(exp2_collect.container_command("python@sha256:0", self.work / "model"))
        for part in ("--network none", "--memory 8g --memory-swap 8g", "--read-only", "--cap-drop ALL", "/model:ro", "python3 -I"):
            self.assertIn(part, command)

    def test_an_enormous_pickle_is_not_unpacked(self):
        path = self.root / "z.pt"
        with tracer.zipfile.ZipFile(path, "w") as archive:
            archive.writestr("a/data.pkl", self.body)
        self.assertTrue(tracer.record("a", "b", "c", path)["complete"])
        with mock.patch.object(tracer, "PICKLE_LIMIT", 3):
            self.assertFalse(tracer.record("a", "b", "c", path)["complete"])


class SnapshotBreaks(Folder):
    """File hashes and cards: a break never changes what is chosen, and nothing is read twice."""

    def run_it(self, fetch):
        wanted = [{"repository": f"a/{n}", "revision": "1" * 40, "file": "m.pt"} for n in ("one", "two", "three")]
        with mock.patch.object(exp2_collect.hub, "fetch", fetch), mock.patch.object(exp2_collect.hub.time, "sleep"), \
                mock.patch.object(exp2_collect, "GAP", 0):
            return exp2_collect.snapshot(wanted, "0" * 64, self.root / "snap")

    def reply(self, url):
        if url.endswith("README.md"):
            return b"card", None
        name = "/".join(url.split("/api/models/")[1].split("/")[:2])
        return json.dumps({"id": name, "sha": "1" * 40, "cardData": {}, "siblings": [
            {"rfilename": "README.md"}, {"rfilename": "m.pt", "size": 1, "lfs": {"sha256": "2" * 64}}]}).encode(), None

    def test_a_stopped_run_goes_on(self):
        asked = []

        def fetch(url, stop=True):
            asked.append(url)
            if stop and "a/three" in url:
                raise KeyboardInterrupt
            return self.reply(url)

        with self.assertRaises(KeyboardInterrupt):
            self.run_it(fetch)
        self.assertFalse((self.root / "snap/hf_metadata.json").exists())
        asked.clear()
        self.assertEqual(self.run_it(lambda url: fetch(url, False)), (0, 3))
        self.assertTrue(all("a/three" in url for url in asked))
        with self.assertRaisesRegex(Stop, "never overwritten"):
            self.run_it(self.reply)

    def test_a_server_that_never_answers_for_one_repository(self):
        for part in ("/api/models/a/two", "a/two/raw"):
            shutil.rmtree(self.root / "snap", ignore_errors=True)
            fetch = lambda url: (None, "HTTP 503") if part in url else self.reply(url)
            for _ in range(exp2_collect.ATTEMPT_LIMIT - 1):
                with self.assertRaisesRegex(Stop, "1 repositories could not be read"):
                    self.run_it(fetch)
            self.run_it(fetch)
            record = json.loads((self.root / "snap/hf_metadata.json").read_text())["repositories"][1]
            self.assertIn("5 failed attempts", record["status"] + record.get("card_status", ""))
            self.assertEqual(len(record["temporary_failures"]), 5)

    def test_no_connection_at_all_never_excludes(self):
        for _ in range(exp2_collect.ATTEMPT_LIMIT + 2):
            with self.assertRaisesRegex(Stop, "3 repositories"):
                self.run_it(lambda url: (None, "network error: down"))


class Redirects(unittest.TestCase):
    def test_only_hugging_face_hosts(self):
        handler, old = exp2_collect.CheckedRedirects(), urllib.request.Request("https://huggingface.co/a/b/resolve/x/y.bin")
        for url in ("https://cas-bridge.xethub.hf.co/x", "https://cdn-lfs.huggingface.co/x", "https://huggingface.co/x"):
            self.assertEqual(handler.redirect_request(old, None, 302, "Found", {}, url).full_url, url)
        for url in ("http://huggingface.co/x", "https://example.org/x", "https://evilhuggingface.co/x", "https://hf.co.example.org/x"):
            with self.assertRaisesRegex(exp2_collect.OwnFault, "not allowed"):
                handler.redirect_request(old, None, 302, "Found", {}, url)


if __name__ == "__main__":
    unittest.main()
