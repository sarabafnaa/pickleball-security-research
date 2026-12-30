"""Experiment 2 from the listing to the figures, as in a real run, against a made-up Hugging Face.

    python3 -m unittest -v test_exp2_chain

Every command is started as in the instructions, with --approved-run, in a throwaway Git repository.
A small stand-in answers the requests, so nothing goes online. All names, files, answers and policies
are SYNTHETIC. The settings are those of Amendment 4, with these faults:
a page that fails once, a repository behind terms, one deleted after the listing, one whose
record comes back for another revision, a file whose content does not match its hash, a file that is not a pickle, a file over the size
limit, a connection that breaks once, a server that is busy for a whole run, and a settings repository
that is gone. Two people disagree on one statement and add another.
With EXP2_IMAGE=python@sha256:... the tracer runs in the real container instead of a plain process.
"""

import base64
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD, NEW = "1" * 40, "2" * 40
LISTED = ("flair", "pyannote", "yolov5", "ultralytics")
FILE = {"ultralytics": "best.pt", "yolov5": "best.pt", "flair": "pytorch_model.bin", "pyannote": "pytorch_model.bin",
        "fastai": "model.pkl", "xtts": "model.pth"}
STATIC = {"ultralytics": "yolov11"}

# Starts one script inside the copied folder. Only names of real things and waiting times are replaced.
DRIVER = """
import importlib, json, sys, types, unittest.mock as mock, urllib.request
job = json.loads(sys.argv[1])
sys.path[:0] = [job["pilot"]]
sys.path.append(job["here"])
import exp2_settings as rules, exp1
if job["commit"]:
    question, source, options, test = rules.SETTINGS["pickleball_commit"]
    rules.SETTINGS["pickleball_commit"] = (question, source, {job["commit"]: ("made up", "L")}, test)
    rules.COLUMBIA_COMMIT = job["commit"]
rules.NEW_COMMITS = {}
exp1.CORE59_ENTRIES = 1
import exp2_policies, exp2_collect
exp2_collect.GAP = 0  # as if an hour had passed
exp2_policies.REAL_GENERATOR_SHA256 = job["generator"]
if not job["image"]:
    exp2_collect.container_command = lambda image, model: [sys.executable, "-I", job["pilot"] + "/exp2_trace.py", "--one", str(model)]
from test_exp2_chain import Hub
module = importlib.import_module(job["script"])
with mock.patch("time.sleep"), mock.patch.object(urllib.request.OpenerDirector, "open", Hub(job["hub"]).open):
    try:
        module.main(job["arguments"])
    except importlib.import_module("repro").Stop as problem:
        sys.exit(f"STOPPED: {problem}")
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Reply(io.BytesIO):
    def __init__(self, body, headers=None):
        super().__init__(body)
        self.headers = {"Content-Length": str(len(body)), **(headers or {})}


class Hub:
    """Answers like huggingface.co, from a JSON file. Anything else is an error."""

    def __init__(self, path):
        self.path, self.state = Path(path), Path(path).with_suffix(".state")
        self.repositories = json.loads(self.path.read_text())

    def count(self, name):
        seen = json.loads(self.state.read_text()) if self.state.exists() else {}
        seen[name] = seen.get(name, 0) + 1
        self.state.write_text(json.dumps(seen))
        return seen[name]

    def open(self, request, data=None, timeout=None):
        url = request if isinstance(request, str) else request.full_url
        headers = {} if isinstance(request, str) else request.headers
        assert "Authorization" not in headers and "Cookie" not in headers
        parts = urllib.parse.urlsplit(url)
        assert (parts.scheme, parts.netloc) == ("https", "huggingface.co"), url
        fail = lambda code: urllib.error.HTTPError(url, code, "made up", {}, None)
        path, query = urllib.parse.unquote(parts.path), urllib.parse.parse_qs(parts.query)
        if path == "/api/models":
            number = self.count("pages")
            if number == 2 or 5 <= number < 9:  # once a short fault, once one that lasts
                raise fail(503)
            found = [n for n, r in self.repositories.items() if not r.get("unlisted") and (
                query["filter"][0] in r["tags"] if "filter" in query else query["search"][0] in n)]
            start, size = int(query.get("cursor", ["0"])[0]), 9
            body = [{"id": n, "sha": r["revision"], "tags": r["tags"], "gated": r.get("gated", False),
                     "siblings": [{"rfilename": f} for f in r["files"]]}
                    for n, r in list((n, self.repositories[n]) for n in found)[start:start + size]]
            more = {"Link": f'<{url.split("&cursor")[0]}&cursor={start + size}>; rel="next"'} if start + size < len(found) else {}
            return Reply(json.dumps(body).encode(), more)
        if path.startswith("/api/models/"):
            name, _, revision = path[12:].partition("/revision/")
            r = self.repositories[name]
            assert revision == r["revision"], url  # never the present state
            if r.get("deleted") or r.get("gone"):
                raise fail(404)
            if r.get("busy_record") and self.count("record " + name) <= 20:
                raise fail(503)
            files = [{"rfilename": f, "size": r.get("size", len(base64.b64decode(b))),
                      "lfs": {"sha256": r.get("claims", digest(base64.b64decode(b)))}} for f, b in r["files"].items()]
            files += [{"rfilename": "README.md", "size": 1}] if r.get("card") else []
            return Reply(json.dumps({"id": name, "sha": NEW if r.get("other_revision") else revision, "siblings": files,
                                     "lastModified": None, "cardData": {"base_model": r.get("base_model")}}).encode())
        name = "/".join(path[1:].split("/")[:2])
        r, (kind, revision, *rest) = self.repositories[name], path[1:].split("/")[2:]
        if kind == "raw" and r.get("card") == "gone":
            raise fail(404)
        if kind == "raw":
            return Reply(r["card"].encode())
        if r.get("deleted") or r.get("gone"):
            raise fail(401 if r.get("gone") else 404)
        assert (kind, revision) == ("resolve", r["revision"]), url
        body = base64.b64decode(r["files"]["/".join(rest)])
        tries = self.count("file " + name)
        if r.get("breaks") and tries == 1:
            return Reply(body[:5], {"Content-Length": str(len(body))})
        if r.get("busy") and tries <= 4:  # a whole run
            raise fail(503)
        return Reply(body, {"Content-Length": str(r["size"])} if "size" in r else {})


def world():
    """{repository: record}. In each library, publishers 0 to 9 with one or two models. Publishers 0 to 6 share a
    learned name, 7 and 8 use a name that only the analyzer finds, 9 uses a name of its own."""
    from test_exp2 import made_up_pickle
    found = {}

    def add(library, publisher, name, calls, body=None, **more):
        body = made_up_pickle(calls) if body is None else body
        found[f"{publisher}/{name}"] = {"revision": OLD, "tags": [library] if library != "xtts" else [],
                                        "files": {FILE[library]: base64.b64encode(body).decode()}, **more}

    for library in LISTED:
        package = STATIC.get(library, library)
        for i in range(10):
            own = f"{package}.shared" if i < 7 else f"{package}.model.Static{i - 7}" if i < 9 else f"{package}.only"
            for copy in range(1 + (i < 2)):
                add(library, f"{library[:3]}pub{i}", f"{library}-{i}{'ab'[copy]}", ["torch.A", own, f"{package}.shared"][:3 if i < 9 else 2],
                    made_up_pickle(["torch.A", own], ["torch.A"] * (i * 2 + copy)))
    first = LISTED[0]
    package, tag = STATIC.get(first, first), first
    fine = ["torch.A", f"{package}.shared"]
    add(tag, "faults", f"{tag}-gated", fine, gated="auto")
    add(tag, "deleted", f"{tag}-deleted", fine, deleted=True)
    add(tag, "changed", f"{tag}-changed", fine, other_revision=True)
    add(tag, "mismatch", f"{tag}-mismatch", fine, claims="0" * 64)
    add(tag, "broken", f"{tag}-broken", fine, b"this is no pickle")
    add(tag, "large", f"{tag}-large", fine, size=10 ** 10 + 1)
    add(tag, "breaks", f"{tag}-breaks", fine, made_up_pickle(fine, ["torch.A"] * 31), breaks=True)
    add(tag, "busy", f"{tag}-busy", fine, made_up_pickle(fine, ["torch.A"] * 32), busy=True, busy_record=True, card="Late card.")
    add("flair", "nofile", "flair-nofile", fine)
    found["nofile/flair-nofile"]["files"] = {"README.md": ""}
    one, two = f"{first[:3]}pub1/{first}-1a", f"{first[:3]}pub2/{first}-2a"
    found[one]["card"] = f"# Made up\n\nThis model is a copy of {two}. It was compared with {first}-3a."
    found[two]["card"] = "Fine-tuned from something like model four of pub4."
    found[f"{first[:3]}pub8/{first}-8a"]["card"] = "gone"
    found["flapub5/flair-5a"]["card"] = "Converted from flair-6a."
    found["both/flair-pyannote"] = {"revision": OLD, "tags": ["flair", "pyannote"], "files": {
        "pytorch_model.bin": base64.b64encode(made_up_pickle(["torch.A", "flair.shared", "pyannote.shared"])).decode()}}
    for i in (1, 2, 3):
        found[f"set{i}/m{i}"] = {"revision": OLD, "tags": [], "unlisted": True, "gone": i == 3, "files": {
            "training_args.bin": base64.b64encode(made_up_pickle(["transformers.shared"], ["torch.A"] * i)).decode()}}
    return found


class Chain:
    @classmethod
    def setUpClass(cls):
        from test_exp2 import FakeRepository, gen
        cls.root = Path(tempfile.mkdtemp()).resolve()
        cls.addClassCleanup(shutil.rmtree, cls.root, ignore_errors=True)
        cls.repository, cls.pilot, cls.outputs = cls.root / "repository", cls.root / "repository/pilot", {}
        cls.data = cls.pilot / "data/exp2"
        cls.data.mkdir(parents=True)
        for script in [*HERE.glob("exp1.py"), *HERE.glob("exp2*.py"), *HERE.glob("check_exp2.py"), HERE / "repro.py",
                       HERE / "collect_hf_metadata.py", HERE / "preregistration.md"]:
            shutil.copy(script, cls.pilot)
        subprocess.run(["git", "init", "-q", str(cls.repository)], check=True)
        cls.hub = cls.root / "hub.json"
        cls.hub.write_text(json.dumps(world()))
        plan = {"transformers_settings": {}}
        cls.fake = FakeRepository(cls.root / "generation", plan)
        for name in ("analyze/joern.diff", "Dockerfile.generate", "pickleball-generate.py"):
            for base in (cls.fake.original, cls.fake.copy):
                (base / name).write_text("made up\n")
        for base in (cls.fake.original, cls.fake.copy):
            (base / "evaluation/manifest.toml").write_text((cls.fake.copy / "evaluation/manifest.toml").read_text())
            cls.git(base, "add", "-A")
            cls.git(base, "commit", "-qm", "made up", "--date", "2000-01-01T00:00:00Z")
        cls.commit_name = gen.git(cls.fake.copy, "rev-parse", "HEAD")
        cls.second = cls.root / "second-copy"  # as in a real run: the later libraries use a fresh copy
        cls.inputs()
        cls.steps()

    @staticmethod
    def git(folder, *arguments):
        subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", *arguments], check=True, capture_output=True)

    @classmethod
    def commit(cls):
        cls.git(cls.repository, "add", "-A")
        cls.git(cls.repository, "commit", "-q", "--allow-empty", "-m", "made up")

    @classmethod
    def start(cls, script, *arguments, mode="--approved-run", pilot=None, stops=None):
        job = {"script": script, "pilot": str(pilot or cls.pilot), "here": str(HERE), "hub": str(cls.hub), "commit": cls.commit_name,
               "generator": digest((cls.fake.copy / "evaluation/generate-policies.py").read_bytes()),
               "image": os.environ.get("EXP2_IMAGE"), "arguments": [*map(str, arguments), *([mode] if mode else [])]}
        done = subprocess.run([sys.executable, "-B", "-c", DRIVER, json.dumps(job)], capture_output=True, text=True, cwd=cls.root)
        shown = done.stdout + done.stderr
        if bool(done.returncode) != bool(stops) or (stops and stops not in shown):
            raise AssertionError(f"{script} {arguments}: exit {done.returncode}\n{shown}")
        return shown

    @classmethod
    def inputs(cls):
        """What Experiment 1, Amendment 4 and the settings leave behind."""
        old, core = cls.pilot / "data", cls.pilot / "policies/p1_core.json"
        core.parent.mkdir()
        shutil.copy(cls.fake.core, core)
        entries = len({n for lists in json.loads(core.read_text()).values() for n in lists["globals"]})
        import exp1
        core.with_suffix(".provenance.json").write_text(json.dumps({
            "status": "final", "policy_sha256": digest(core.read_bytes()), "torch_version": "2.6.0+cpu",
            "entries_from_pytorch": 128, "entries_total": len(exp1.load_policy(core)), "entries": entries}))
        cls.core59 = cls.repository / "evaluation/weights-only/weightsonly.json"
        cls.core59.parent.mkdir(parents=True)
        shutil.copy(cls.fake.core59, cls.core59)
        (old / "hf_snapshot").mkdir()
        (old / "groups.csv").write_text("test_case,repository,publisher,group,merge_reason\n" + "".join(
            f"transformers_settings,set{i}/m{i},set{i},set{i},\n" for i in range(4)))
        (old / "hf_snapshot/hf_metadata.json").write_text(json.dumps({"trace_sha256": "0" * 64, "repositories": [
            {"repository": f"set{i}/m{i}", "status": "ok" if i else "unavailable: HTTP 401", "revision": OLD if i else None,
             "files": [{"path": "training_args.bin", "sha256": None}]} for i in range(4)]}))
        cls.rated = tuple(f"flapub{i}/flair-{i}a" for i in (5, 6))  # AI rated this pair in "Experiment 1"
        (old / "rule4_decisions.csv").write_bytes(exp1.csv_bytes(exp1.AI_HEADER, [
            ("flair", *cls.rated, "card", "Converted from flair-6a.", "yes", "yes", "yes", "")]))
        (old / "traces.jsonl").write_text(json.dumps({"repository": "flapub0/flair-0a"}) + "\n")
        (cls.pilot / "amendments.md").write_text(
            "## Amendment 4 — made up\n\n**Date:** 1 January 2000\n**Approved by:** nobody, this is a test\n")
        from test_exp2_settings import ADOPTED, write_settings
        values = {**ADOPTED, "pickleball_commit": cls.commit_name}
        write_settings(cls.pilot, values, "final")

    @classmethod
    def policies(cls):
        """The four registered libraries exist as candidates. The others are generated after the approval."""
        copy, new = cls.fake.copy, ["transformers_settings"]
        shutil.copytree(copy, cls.second)
        first = ["--copy", copy, "--original", cls.fake.original, "--commit", cls.commit_name]
        for mode, base, more in (("--candidate-run", copy, []), ("--approved-run", cls.second, ["--libraries", *new])):
            # The manifest names the analyzer by absolute path, so each copy stands at the same place in turn.
            if base != copy:
                shutil.move(copy, cls.root / "used-copy")
                shutil.move(base, copy)
            for policy, core in (("p5", cls.pilot / "policies/p1_core.json"), ("p5_59", cls.core59)):
                cls.start("exp2_policies", "p5-cache", "--copy", copy, "--policy", policy, "--core", core, mode=mode)
            shutil.copytree(copy / "evaluation/cache", copy / "evaluation/cache-p3")  # trimming needs PyTorch and is tested elsewhere
            if mode == "--approved-run":
                for policy in ("p2", "p3", "p5", "p5_59", "c1"):
                    cls.start("exp2_policies", "confirm", "--policy", policy)
            for policy in ("p2", "p3", "p5", "p5_59"):
                core = cls.core59 if policy == "p5_59" else cls.pilot / "policies/p1_core.json"
                cls.start("exp2_policies", "generate", *first, "--policy", policy, "--core", core, *more, mode=mode)
                cls.start("exp2_policies", "collect", "--copy", copy, "--policy", policy, mode=mode)
            cls.start("exp2_policies", "c1-classes", "--copy", copy, *more, mode=mode)

    @classmethod
    def label(cls):
        """Two made-up people answer. Labeller 1 adds a statement. They differ on one."""
        import exp2_labelling as lab
        from exp1 import CANDIDATE_HEADER
        out = cls.root / "labels"
        out.mkdir()
        candidates = lab.read_candidates(cls.data / "rule4_candidates.csv")
        cls.outputs["make"] = cls.start("exp2_labelling", "make", "--out", out / "pages", mode=None)
        first = LISTED[0]
        copy_of = lambda row: "copy of" in row[4] and row[2].endswith("-2a")
        added = dict(zip(CANDIDATE_HEADER, (first, f"{first[:3]}pub2/{first}-2a", f"{first[:3]}pub4/{first}-4a", "card",
                                            "Fine-tuned from something like model four of pub4.")))
        rated = {tuple(p) for p in json.loads((cls.data / "rule4_rated_before.json").read_text())}
        people = [1, 2, 3]
        assert sorted(p.name for p in (out / "pages").iterdir()) == [f"labeller-{w}.html" for w in people]
        about = lambda who: {"name": f"Made-up person {who}", "relationship": "none", "author": "yes" if who == 1 else "no",
                             "read_before": "none", "read_project": "no", "knows_other": lab.KNOWS[0], "experiment_1": "no", "saw_ai": "no", "used_ai": "no", "saw_other": "no",
                             "saw_data": "no", "publish": "no", "details": "none"}

        def save(rows, who, kind, decide, start=1, missed=()):
            answers = {s["id"]: {"decision": decide(tuple(s[c] for c in CANDIDATE_HEADER)), "deciding_words": "made up",
                                 "reason": "made up"} for s in lab.numbered(rows, start) if lab.is_for(who, s, rated)}
            path = out / f"{kind}-{who}.txt"
            path.write_bytes(lab.encode({"listing": lab.listing_hash(rows), "labeller": who, "kind": kind, "finished": True,
                                         "answers": answers, "missed": list(missed), "declaration": about(who)}))
            return path

        yes = lambda row: "yes" if copy_of(row) else "no"
        kept = ["--received", out / "received"]
        hand_in = lambda path, who, kind="main", **more: cls.start(
            "exp2_labelling", "receive", *kept, "--file", path, "--labeller", who, "--kind", kind, mode=None, **more)
        combine = lambda name, **more: cls.start("exp2_labelling", "combine", *kept, "--out", out / name, mode=None, **more)
        # Labeller 3 disagrees on every pair that AI rated before, so two discussions are needed.
        main = {w: save(candidates, w, "main", yes if w != 3 else lambda row: "no" if yes(row) == "yes" else "yes",
                        missed=[added] if w == 1 else []) for w in people}
        hand_in(main[2], 2, stops="labeller 1 must be in first")
        hand_in(main[1], 1)
        hand_in(main[1], 1, stops="never replaced")
        combine("alone", stops="Nothing was compared")
        for w in people[1:]:
            hand_in(main[w], w)
        combine("early", stops="second page")
        cls.start("exp2_labelling", "follow-up", *kept, "--out", out / "second", mode=None)
        extra = [tuple(added.values())]
        for w, answer in ((1, "yes"), (2, "no")):
            hand_in(save(extra, w, "follow-up", lambda _: answer, len(candidates) + 1), w, "follow-up")
        combine("talk")
        shown = lambda name: {p.name for p in (out / name).glob("discussion*")}
        assert shown("talk") == {"discussion-12.html", "discussion-23.html"} and not (out / "talk/rule4_decisions.csv").exists()
        old = [s["id"] for s in lab.numbered(candidates) if lab.is_for(3, s, rated)]
        # A discussion page of labellers 1 and 2 that holds a pair of labellers 2 and 3 is refused.
        shutil.copytree(out / "received", out / "received-wrong")
        (out / "wrong.txt").write_bytes(lab.encode({
            "listing": lab.listing_hash(candidates + extra), "labeller": 12, "kind": "discussion", "finished": True, "missed": [],
            "declaration": {}, "answers": {old[0]: {"decision": "yes", "reason": "made up"}}}))
        wrong = ["--received", out / "received-wrong"]
        cls.start("exp2_labelling", "receive", *wrong, "--file", out / "wrong.txt", "--labeller", 12, "--kind", "discussion", mode=None)
        cls.start("exp2_labelling", "combine", *wrong, "--out", out / "wrong", mode=None, stops="other people decide")
        for who, ids, outcome in ((23, old, "no"), (12, [f"E2-{len(candidates) + 1:03d}"], "unresolved")):
            talk = out / f"discussion-{who}.txt"
            talk.write_bytes(lab.encode({"listing": lab.listing_hash(candidates + extra), "labeller": who, "kind": "discussion",
                                         "finished": True, "missed": [], "declaration": {},
                                         "answers": {i: {"decision": outcome, "reason": "made up"} for i in ids}}))
            hand_in(talk, who, "discussion")
            combine("talk-2" if who == 23 else "done")
        assert shown("talk-2") == {"discussion-12.html"}  # the other one is settled
        public = (out / "done/first-answers.json").read_text() + (out / "done/rule4_decisions.csv").read_text()
        assert "Made-up person" not in public and "relationship" not in public
        shutil.copy(out / "done/rule4_decisions.csv", cls.data)
        shutil.copy(out / "done/first-answers.json", cls.data / "labelling_counts.json")

    @classmethod
    def run_2(cls, pilot=None):
        core = (pilot or cls.pilot).parent / "evaluation/weights-only/weightsonly.json"
        return cls.start("exp2", "run", "--core59", core, pilot=pilot)

    @classmethod
    def steps(cls):
        show, image = cls.outputs, ["--image", os.environ.get("EXP2_IMAGE") or "made-up@sha256:0"]
        cls.policies()
        cls.start("exp2_listing", "collect", stops="could not be read completely")
        show["listing"] = cls.start("exp2_listing", "collect")
        cls.start("exp2_listing", "collect", stops="read once")
        show["select"] = cls.start("exp2_listing", "select")
        show["files"] = cls.start("exp2_collect", "files")
        cls.start("exp2_collect", "snapshot", stops="temporary errors")  # the busy server, for a whole run
        show["snapshot"] = cls.start("exp2_collect", "snapshot")
        work, parts = cls.root / "work", []
        work.mkdir()
        for part in range(2):
            parts.append(cls.root / f"traces-{part}.jsonl")
            arguments = ["exp2_collect", "trace-each", "--models", work, "--out", parts[-1], "--part", part, "--parts", 2, *image]
            job = cls.try_start(*arguments)
            runs = 1
            while "still open" in job:  # a busy server or a damaged download: the same command again, an hour later
                show["busy"] = job
                job, runs = cls.try_start(*arguments), runs + 1
            assert parts[-1].exists() and runs <= 5, job
        cls.left_behind = list(work.iterdir())
        cls.start("exp2_collect", "merge", "--inputs", *parts, "--out", cls.data / "traces.jsonl")
        show["before labels"] = cls.start("exp2", "prepare")
        cls.start("exp2", "run", "--core59", cls.core59, stops="Rule 4 has not been decided")
        cls.label()
        show["prepare"] = cls.start("exp2", "prepare")
        cls.start("exp2", "run", "--core59", cls.core59, stops="did not match any file")  # nothing is committed yet
        cls.commit()
        show["run"] = cls.run_2()
        cls.clean = cls.root / "clean"
        subprocess.run(["git", "clone", "-q", str(cls.repository), str(cls.clean)], check=True)
        cls.run_2(cls.clean / "pilot")
        show["check"] = cls.start("check_exp2", "--pilot", cls.pilot, "--core59", cls.core59, mode=None)
        cls.start("exp2_report", "--pilot", cls.pilot, "--core59", cls.core59, "--repeat", cls.clean / "pilot", "--out", cls.root / "report", mode=None)
        keep = os.environ.get("EXP2_KEEP")  # a folder to look at the made-up report and pages
        if keep:
            shutil.copytree(cls.root / "report", Path(keep) / "report")
            shutil.copytree(cls.root / "labels", Path(keep) / "labels")

    @classmethod
    def try_start(cls, *arguments):
        try:
            return cls.start(*arguments)
        except AssertionError as error:
            if "still open" not in str(error):
                raise
            return str(error)

    # ---- What must have come out ----

    def rows(self, name, folder="data/exp2"):
        with open(self.pilot / folder / name, newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def test_every_fault_ends_where_it_should(self):
        first = LISTED[0]
        reasons = {r["repository"]: r["problem"] for r in self.rows("untraceable.csv")}
        self.assertEqual({r.split("/")[0] for r in reasons}, {"mismatch", "broken", "large"})
        gone = {r["repository"] for r in self.rows("exclusions.csv") if "recorded with the listing" in r["reason"]}
        self.assertEqual(gone, {f"deleted/{first}-deleted", f"changed/{first}-changed"})
        self.assertIn("recorded SHA-256", reasons[f"mismatch/{first}-mismatch"])
        self.assertIn("larger than", reasons[f"large/{first}-large"])
        self.assertIn("1 files are still open", self.outputs["busy"])
        log = {r["repository"]: r["result"] for r in self.rows("selection_log.csv")}
        self.assertEqual(log[f"faults/{first}-gated"], "needs an account or accepted terms")
        used = {r["repository"] for r in self.rows("groups.csv")}
        self.assertFalse(gone & used)
        for name in ("breaks", "busy"):
            self.assertIn(f"{name}/{first}-{name}", used)
        self.assertEqual({r for r in used if r.startswith("set")}, {"set1/m1", "set2/m2"})
        self.assertEqual(self.left_behind, [])  # no model file stays on the machine
        card = json.loads((self.data / "hf_snapshot/hf_metadata.json").read_text())["repositories"]
        self.assertEqual(next(r for r in card if r["repository"].startswith("busy/"))["card_status"], "ok")
        summary = (self.pilot / "results/exp2/summary.md").read_text()
        self.assertRegex(summary, r"model card could not be read: \w+pub8/\S+-8a\. They stay in")
        for words in ("set0/m0, set3/m3", f"recorded revision: changed/{first}-changed, deleted/{first}-deleted",
                      f"large/{first}-large/{FILE[first]} (larger than", "Official repositories left out"):
            self.assertIn(words, summary)

    def test_links_come_from_the_two_people_only(self):
        first = LISTED[0]
        decided = self.rows("rule4_decisions.csv")
        self.assertIn("decision_labeller_1", decided[0])
        self.assertEqual([r["final_decision"] for r in decided if r["decision_labeller_1"] != r["decision_labeller_2"]], ["no", "unresolved"])
        group = {r["repository"]: r["group"] for r in self.rows("groups.csv") if r["test_case"] == first}
        p = f"{first[:3]}pub"
        self.assertEqual(group[f"{p}1/{first}-1a"], group[f"{p}2/{first}-2a"])
        self.assertNotEqual(group[f"{p}2/{first}-2a"], group[f"{p}4/{first}-4a"])
        self.assertIn("exploratory", json.loads((self.pilot / "results/exp2/decision.json").read_text()))

    def test_decision_and_second_calculation(self):
        decision = json.loads((self.pilot / "results/exp2/decision.json").read_text())
        self.assertEqual((decision["label"], decision["test_data"]), ("static analysis helps", False))
        self.assertIn(" 0 differences", self.outputs["check"])
        self.assertNotIn("not checked", self.outputs["check"])
        qualifying = set(LISTED)
        self.assertEqual(set(decision["qualifying"]), qualifying)
        # By hand, fastai or yolov5: 10 groups, 7 covered by P4, 2 more by P6.
        row = next(r for r in self.rows("library_results.csv", "results/exp2")
                   if (r["test_case"], r["analysis"]) == ("yolov5", "main"))
        self.assertEqual((row["publisher_groups"], row["coverage_p4"], row["rescue"]), ("10", "0.700000", "0.200000"))

    def test_both_runs_give_the_same_files(self):
        first, second = ({p.name: p.read_bytes() for p in (base / "results/exp2").iterdir()} for base in (self.pilot, self.clean / "pilot"))
        self.assertEqual(first, second)

    def test_report(self):
        names = {p.name for p in (self.root / "report").iterdir()}
        report = ["--pilot", self.pilot, "--core59", self.core59, "--out", self.root / "again"]
        good = ["--repeat", self.clean / "pilot"]
        self.start("exp2_report", *report, "--repeat", self.pilot, mode=None, stops="second run is missing")
        self.start("exp2_report", *report, *good, "--test-data", mode=None, stops="real results")
        for file, change, words in (("results/exp2/library_results.csv", b"\n", "changed after the run"),
                                    ("results/exp2/decision.json", None, "made-up data")):
            path = self.pilot / file
            body = path.read_bytes()
            path.write_bytes(body + change if change else body.replace(b'"test_data": false', b'"test_data": true'))
            try:
                self.start("exp2_report", *report, *good, mode=None, stops=words)
            finally:
                path.write_bytes(body)
        text = (self.root / "report/RESULTS-SECTION.md").read_text() + (self.root / "report/TABLES.md").read_text()
        self.assertIn("**Static analysis helps.**", text)
        self.assertRegex(text, r"broke off and were not used: 1\. Failed attempts for single repositories and files, all repeated: [1-9]")
        self.assertNotIn("nan", text.lower().split())
        self.assertLessEqual({"RESULTS-SECTION.md", "TABLES.md", "figure-1-coverage.svg", "figure-2-rescue.svg"}, names)


class RegisteredLibraries(Chain, unittest.TestCase):
    def test_a_pair_that_ai_rated_is_decided_by_people_and_not_by_the_author(self):
        counts = json.loads((self.data / "labelling_counts.json").read_text())
        rows = self.rows("rule4_decisions.csv")
        third = [rows[int(i[3:]) - 1] for i in counts["decided_by_labeller_3_instead_of_1"]]
        self.assertEqual({(r["repository_a"], r["repository_b"], r["final_decision"]) for r in third}, {(*self.rated, "no")})
        self.assertFalse(json.loads((self.pilot / "results/exp2/decision.json").read_text())["exploratory"])

    def test_a_repository_of_two_libraries(self):
        entry = [r for r in json.loads((self.data / "repositories.json").read_text())["repositories"] if r["repository"] == "both/flair-pyannote"]
        self.assertEqual([e["chosen_for"] for e in entry], [["flair", "pyannote"]])


if __name__ == "__main__":
    unittest.main()
