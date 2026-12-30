"""Tests for Experiment 2 on made-up data with known answers.

    python3 -m unittest test_exp2

Nothing here reads real traces, models or library source, or uses the network.
PickleBall's generator is replaced by a small fake script.
"""

import contextlib
import csv
import hashlib
import io
import json
import pickle
import subprocess
import tempfile
import unittest
import zipfile
from collections import OrderedDict
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from unittest import mock

import exp1
import exp2
import exp2_feasibility as feasibility
import exp2_policies as gen
import exp2_settings as rules
import exp2_trace as tracer
import repro
from repro import Stop

HERE = Path(__file__).resolve().parent


def quiet(function, *arguments):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        function(*arguments)
    return out.getvalue()


def made_up_pickle(calls=(), names=()):
    """Protocol 2 pickle that calls each name in `calls` and only imports `names`."""
    body = b"\x80\x02]"
    for full in names:
        module, name = full.rsplit(".", 1)
        body += f"c{module}\n{name}\n".encode() + b"a"
    for full in calls:
        module, name = full.rsplit(".", 1)
        body += f"c{module}\n{name}\n".encode() + b")Ra"
    return body + b"."


# ---- Tracer --------------------------------------------------------------------


class Recorder(pickle._Unpickler):
    """Independent check: Python's own unpickler, recording what it fetches and calls."""

    def __init__(self, data):
        super().__init__(io.BytesIO(data))
        self.names, self.calls = set(), set()

    def find_class(self, module, name):
        self.names.add(f"{module}.{name}")
        recorder, full = self, f"{module}.{name}"

        class Fake:
            def __new__(cls, *a, **k):
                return object.__new__(cls)

            def __setstate__(self, state):
                pass

            def __setitem__(self, key, value):
                pass

            def append(self, value):
                pass

            def extend(self, value):
                pass

            def add(self, value):
                pass

        Fake.full = full
        recorder.fake = Fake
        return Fake

    dispatch = dict(pickle._Unpickler.dispatch)

    def load_reduce(self):
        self.calls.add(self.stack[-2].full)
        pickle._Unpickler.load_reduce(self)

    dispatch[pickle.REDUCE[0]] = load_reduce


class Tracing(unittest.TestCase):
    def trace(self, data):
        t = tracer.trace_bytes(data)
        return t.globals, t.invocations, t.problems

    def test_known_contents(self):
        data = made_up_pickle(["lib.make", "__builtin__.set"], ["lib.sub.Class"])
        self.assertEqual(self.trace(data), (
            {"lib.make", "__builtin__.set", "lib.sub.Class"}, {"lib.make", "__builtin__.set"}, []))

    def test_agrees_with_pythons_own_unpickler(self):
        import collections, datetime, decimal, fractions, pathlib, uuid
        shared = datetime.date(2020, 1, 2)
        objects = [
            OrderedDict(a=[1, (2, 3)], b={"x": shared, "y": shared}), {1, 2}, frozenset({"a"}), bytearray(b"xy"),
            collections.defaultdict(list, {"k": [shared]}), decimal.Decimal("1.5"), fractions.Fraction(1, 3),
            pathlib.PurePosixPath("a/b"), uuid.UUID(int=5), complex(1, 2), collections.Counter("aab"),
            [OrderedDict, datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc)], b"raw", 1.5, None, 10**30,
        ]
        for value, protocol in product(objects, range(6)):
            data = pickle.dumps(value, protocol)
            recorder = Recorder(data)
            recorder.load()
            names, calls, problems = self.trace(data)
            self.assertEqual((names, calls, problems), (recorder.names, recorder.calls, []), (value, protocol))

    def test_nothing_is_executed(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "ran"
            data = f"cos\nsystem\n(S'touch {target}'\ntR.".encode()
            self.assertEqual(self.trace(data), ({"os.system"}, {"os.system"}, []))
            self.assertFalse(target.exists())
            pickle.loads(data)  # the control: this harmless command really would have run
            self.assertTrue(target.exists())

    def test_new_object_is_not_an_invocation(self):
        self.assertEqual(self.trace(b"\x80\x02clib\nC\n)\x81}b."), ({"lib.C"}, set(), []))

    def test_built_object_keeps_its_name_in_memory(self):
        # memoized global, fetched again and called
        self.assertEqual(self.trace(b"\x80\x02]q\x00clib\nf\nq\x01ah\x01)Ra.")[1], {"lib.f"})

    def test_old_instance_opcodes(self):
        self.assertEqual(self.trace(b"(ilib\nC\n.")[:2], ({"lib.C"}, {"lib.C"}))
        t = tracer.trace_bytes(b"(clib\nD\no.")
        self.assertEqual((t.globals, t.invocations, t.refused_opcodes), ({"lib.D"}, {"lib.D"}, {"OBJ"}))

    def test_what_cannot_be_named_is_incomplete(self):
        for data, words in (
            (b"clib\nf\n)R)R.", "not a named import"), (b"\x80\x02\x82\x01.", "extension"), (b"\x80\x02]", "readable"),
            (b"", "readable"), (b"\x80\x04N\x8c\x01a\x93.", "computed"), (b"N.N.", "after the end"), (b"0.", "stack"),
            (b"PK\x03\x04junk", "zip"),
        ):
            problems = self.trace(data)[2]
            self.assertTrue(problems and words in problems[0], (data, problems))

    def test_archives(self):
        def archive(files):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as z:
                for name, body in files.items():
                    z.writestr(name, body)
            return buffer.getvalue()

        body = made_up_pickle(["lib.make"])
        self.assertEqual(self.trace(archive({"m/data.pkl": body, "m/data/0": b"\0"})), ({"lib.make"}, {"lib.make"}, []))
        self.assertIn("TorchScript", self.trace(archive({"m/data.pkl": body, "m/constants.pkl": b"N."}))[2][0])
        self.assertIn("0 main", self.trace(archive({"m/x": b""}))[2][0])

    def test_older_torch_form(self):
        parts = [pickle.dumps(v, 2) for v in (tracer.TORCH_LEGACY_MAGIC, 1001, {"little_endian": True})]
        data = b"".join(parts) + made_up_pickle(["lib.make"]) + pickle.dumps(["0"], 2) + b"\0raw tensor bytes"
        self.assertEqual(self.trace(data), ({"lib.make"}, {"lib.make"}, []))
        self.assertTrue(self.trace(b"".join(parts))[2])

    def test_command(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "a/b").mkdir(parents=True)
            (root / "a/b/x.pt").write_bytes(made_up_pickle(["lib.make"]))
            wanted = [{"repository": "a/b", "revision": "r", "file": f} for f in ("x.pt", "gone.pt")]
            (root / "list.json").write_text(json.dumps(wanted))
            command = ["--test-data", "--files", str(root / "list.json"), "--root", folder, "--out", str(root / "t.jsonl")]
            quiet(tracer.main, command)
            rows = [json.loads(line) for line in (root / "t.jsonl").read_text().splitlines()]
            self.assertEqual([r["complete"] for r in rows], [True, False])
            with self.assertRaises(SystemExit):
                quiet(tracer.main, command)  # never overwritten
            (root / "list.json").write_text(json.dumps([{**wanted[0], "repository": "../x"}]))
            with self.assertRaises(SystemExit):
                quiet(tracer.main, command[:-1] + [str(root / "u.jsonl")])


# ---- Policy generation ------------------------------------------------------------

FAKE_GENERATOR = '''
import json, pathlib, re, sys
text = open(sys.argv[1]).read()
folder = re.search(r'policies_dir = "(.*?)"', text).group(1)
cache = re.search(r'cache_dir = "(.*?)"', text).group(1)
library = sys.argv[3]
plan = json.load(open("plan.json"))[library]
state = pathlib.Path("/".join(["libraries", "state-" + folder.strip("/") + "-" + library]))
done = int(state.read_text()) if state.exists() else 0
while True:
    done += 1
    state.write_text(str(done))
    if done > plan["failures"]:
        break
    print("Joern exit (1): made-up crash")
    if plan.get("crash"):
        sys.exit(3)
    if not plan.get("graph"):
        sys.exit(0)
    print("retrying...")
if plan.get("touch"):
    pathlib.Path(plan["touch"]).write_text("changed")
cached = [json.loads(p.read_text()) for p in sorted(pathlib.Path(cache).iterdir())]
names = sorted({n for c in cached for lists in c.values() for n in lists["globals"]} | set(plan["finds"]))
body = json.dumps({plan["model_class"]: {"globals": names, "reduces": names}})
pathlib.Path(folder, library + ".json").write_text(body[:10] if plan.get("cut") else body)
'''
CORE = ["torch.A", "builtins.set", "__builtin__.set"]
CLASS = {**{n: f"{n}/model.py:<module>.Model" for n in gen.LIBRARIES},
         **{n: entry["model_class"] for n, entry in rules.NEW_ENTRIES.items()}}


class FakeRepository:
    """A Git repository with the parts of PickleBall that the generation script touches."""

    def __init__(self, root, plan):
        self.root, self.original, self.copy = root, root / "original", root / "copy"
        plan = {n: {"failures": 0, "finds": [f"{n}.model.Static{i}" for i in range(3)], "model_class": CLASS[n], **plan.get(n, {})}
                for n in dict.fromkeys([*gen.LIBRARIES, *plan])}  # plan may name libraries without a manifest entry
        for base in (self.original, self.copy):
            evaluation = base / "evaluation"
            (evaluation / "cache").mkdir(parents=True)
            (evaluation / "policies").mkdir()
            (base / "analyze").mkdir()
            (base / "analyze/analyze.sc").write_text("// made up\n")
            (evaluation / "policies/flair.json").write_text("{}")
            (evaluation / "generate-policies.py").write_text(FAKE_GENERATOR)
            (evaluation / "plan.json").write_text(json.dumps(plan))
            cached = {gen.P1_KEY: {"globals": ["torch.A", "torch/B", "torch.f", "__builtin__.set"], "reduces": ["torch.f"]}}
            for name in gen.TRIMMED:
                (evaluation / "cache" / name).write_text(json.dumps(cached))
            for name in gen.COPIED:
                (evaluation / "cache" / name).write_text(json.dumps({name: {"globals": [name], "reduces": []}}))
            lines = ['title = "made up"', "[system]", "mem = 32    # a comment", 'libraries_dir = "libraries/"',
                     'cache_dir = "cache/"', 'policies_dir = "policies/"',
                     f'analyzer_path = "{self.copy / "analyze/analyze.sc"}" # note', "[libraries]"]
            for name in plan:
                if name in gen.LIBRARIES:
                    lines += [f"[libraries.{name}]", f'library_path = "{name}-source"', f'model_class = "{CLASS[name]}"',
                              f"use_cpg = {'true' if plan[name].get('graph') else 'false'}"]
                    package = evaluation / f"libraries/{name}-source/{name}"
                else:
                    entry = rules.NEW_ENTRIES[name]
                    package = evaluation / "libraries" / entry["library_path"] / entry["model_class"].split("/")[0]
                package.mkdir(parents=True)
                (package / "model.py").write_text(
                    "class Model:\n    class Inner: pass\n    def f(self):\n        class Local: pass\n"
                    "if True:\n    class Conditional: pass\n")
                (package / "__init__.py").write_text("class Top: pass\n")
                (package.parent / "outside.py").write_text("class Outside: pass\n")
            (evaluation / "manifest.toml").write_text("\n".join(lines) + "\n")
            (base / ".gitignore").write_text("evaluation/libraries/\n")
            git = ["git", "-C", str(base), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                   "-c", "commit.gpgsign=false"]
            for command in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "made up"]):
                subprocess.run(git + command, check=True, capture_output=True)
        self.commit = gen.git(self.copy, "rev-parse", "HEAD")
        self.core = root / "p1_core.json"
        self.core.write_text(json.dumps({gen.P1_KEY: {"globals": CORE, "reduces": CORE}}))
        self.core59 = root / "weightsonly.json"
        self.core59.write_text(json.dumps({gen.P1_KEY: {"globals": ["torch.A"], "reduces": ["torch.A"]}}))

    def run(self, *arguments):
        # Without its own pilot folder, a test would read the settings of the real study beside this file.
        own = () if "--pilot" in arguments else ("--pilot", str(self.copy.parent / "no-settings"))
        return quiet(gen.main, [arguments[0], "--test-data", "--copy", str(self.copy), *arguments[1:], *own])

    def generate(self, policy, *more):
        core = self.core59 if policy == "p5_59" else self.core
        return self.run("generate", "--policy", policy, "--original", str(self.original), "--commit", self.commit,
                        "--core", str(core), *more)

    def record(self, policy):
        name = policy.replace("_", "-")
        return json.loads((self.copy / f"evaluation/logs-{name}/generation.json").read_text())

    def all_policies(self, pilot):
        self.run("p5-cache", "--policy", "p5", "--core", str(self.core))
        self.run("p5-cache", "--policy", "p5_59", "--core", str(self.core59))
        with mock.patch.object(gen, "resolves_to_class", lambda name: name == "torch.B"):
            self.run("trim-cache", "--core", str(self.core))
        for policy in gen.POLICIES:
            self.generate(policy)
            self.run("collect", "--policy", policy, "--pilot", str(pilot))
        self.run("c1-classes", "--pilot", str(pilot))


class Generation(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_all_policies(self):
        repository, pilot = FakeRepository(self.root, {}), self.root / "pilot"
        original = gen.hashes(repository.original)
        repository.all_policies(pilot)
        self.assertEqual(gen.hashes(repository.original), original)
        self.assertEqual(gen.git(repository.copy, "status", "--porcelain", "--untracked-files=no"), "")
        lists = {p: gen.read_policy((pilot / f"policies/{p}/flair.json").read_bytes())["globals"] for p in gen.POLICIES}
        found, extra = {f"flair.model.Static{i}" for i in range(3)}, {"builtin.json", "collections.json"}
        self.assertEqual(lists["p2"], found | extra | {"torch.A", "torch/B", "torch.f", "__builtin__.set"})
        self.assertEqual(lists["p3"], found | extra | {"torch.A", "torch/B", "__builtin__.set"})  # function dropped
        self.assertEqual(lists["p5"], found | set(CORE))
        self.assertEqual(lists["p5_59"], found | {"torch.A"})
        classes = json.loads((pilot / "policies/c1/flair.json").read_text())["classes"]
        self.assertEqual(classes, ["flair.Top", "flair.model.Conditional", "flair.model.Model", "flair.model.Model.Inner"])
        record = repository.record("p2")
        self.assertEqual((record["status"], record["cache"], record["repository_commit"]),
                         ("TEST, made-up data", "cache", repository.commit))
        with self.assertRaises(Stop):  # neither generated nor collected twice
            repository.generate("p2")
        with self.assertRaises(Stop):
            repository.run("collect", "--policy", "p2", "--pilot", str(pilot))

    def outcome(self, plan):
        repository = FakeRepository(self.root / str(len(list(self.root.iterdir()))), {"flair": plan})
        repository.generate("p2", "--libraries", "flair")
        r = repository.record("p2")["libraries"]["flair"]
        return r["status"], r["attempts"], r["retries"], len(r["runs"])

    def test_five_attempts_at_most(self):
        """With the graph option off the script gives up after each failure; with it on
        it repeats by itself and has to be stopped."""
        cases = {
            (0, False): ("generated", 1, 0, 1), (4, False): ("generated", 5, 4, 5), (5, False): ("missing", 5, 4, 5),
            (0, True): ("generated", 1, 0, 1), (4, True): ("generated", 5, 4, 1), (99, True): ("missing", 5, 4, 1),
        }
        for (failures, graph), expected in cases.items():
            with self.subTest(failures=failures, graph=graph):
                self.assertEqual(self.outcome({"failures": failures, "graph": graph}), expected)

    def test_other_failures(self):
        self.assertEqual(self.outcome({"failures": 1, "crash": True}), ("generated", 2, 1, 2))
        self.assertEqual(self.outcome({"cut": True}), ("missing", 5, 4, 5))  # an unreadable policy file
        self.assertEqual(self.outcome({"model_class": "another.py:<module>.Class"}), ("missing", 5, 4, 5))  # wrong key

    def candidate(self, root):
        """A candidate run on made-up repositories, with the made-up script accepted as the real one."""
        repository, pilot = FakeRepository(root, {}), root / "pilot"
        for name in ("analyze/joern.diff", "Dockerfile.generate", "pickleball-generate.py"):
            for base in (repository.original, repository.copy):
                (base / name).write_text("def shared(): pass\nif __name__ == '__main__': pass\n")
        # The fork differs from Columbia's copy only outside the generator's inputs.
        with open(repository.original / "pickleball-generate.py", "a") as handle:
            handle.write("# one more line in the part that is not imported\n")
        for base in (repository.original, repository.copy):
            # The two manifests name different folders in this fake; real ones are identical.
            (base / "evaluation/manifest.toml").write_text((repository.copy / "evaluation/manifest.toml").read_text())
            subprocess.run(["git", "-C", str(base), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                            "commit.gpgsign=false", "commit", "-qam", "x", "--allow-empty"], check=True)
            subprocess.run(["git", "-C", str(base), "add", "analyze/joern.diff", "Dockerfile.generate",
                            "pickleball-generate.py"], check=True)
            subprocess.run(["git", "-C", str(base), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                            "commit.gpgsign=false", "commit", "-qm", "y"], check=True)
        commit = gen.git(repository.copy, "rev-parse", "HEAD")
        record = gen.generate("p2", repository.copy, repository.original, commit, ["flair"], gen.CANDIDATE)
        return repository, pilot, commit, record

    def test_candidate_policies_need_confirmation(self):
        repository, pilot, commit, record = self.candidate(self.root)
        self.assertEqual(record["status"], gen.CANDIDATE)
        self.assertEqual(set(record["same_in_both_commits"]) >= set(gen.GENERATOR_INPUTS), True)
        gen.collect("p2", repository.copy, pilot)
        self.assertFalse((pilot / "policies").exists())
        with self.assertRaises(Stop):  # a real coverage run refuses candidates
            exp2.load_generated(pilot / "policies-candidate/p2", True)
        with self.assertRaisesRegex(Stop, "another commit"):
            gen.confirm("p2", pilot, "0" * 40)
        gen.confirm("p2", pilot, commit)
        loaded, final = exp2.load_generated(pilot / "policies/p2", True)
        self.assertEqual(final["status"], "final")
        self.assertEqual((pilot / "policies/p2/flair.json").read_bytes(),
                         (pilot / "policies-candidate/p2/flair.json").read_bytes())
        with self.assertRaisesRegex(Stop, "already exists"):
            gen.confirm("p2", pilot, commit)

    def test_candidate_run_needs_identical_inputs(self):
        repository, _, commit, _ = self.candidate(self.root)
        gen.same_inputs(repository.copy, repository.original)
        (repository.original / "evaluation/cache/builtin.json").write_text("{}")
        subprocess.run(["git", "-C", str(repository.original), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                        "-c", "commit.gpgsign=false", "commit", "-qam", "z"], check=True)
        with self.assertRaisesRegex(Stop, "differs between the two commits"):
            gen.same_inputs(repository.copy, repository.original)

    def test_the_analyzer_log_is_kept(self):
        repository = FakeRepository(self.root, {})
        temporary = self.root / "tmp"
        temporary.mkdir()
        (temporary / "flair.log").write_text("from an earlier run")
        with mock.patch.object(gen, "GENERATOR_TMP", temporary):
            real = gen.run_once
            def run(*a):
                self.assertFalse((temporary / "flair.log").exists())  # an old log is never taken for a new one
                (temporary / "flair.log").write_text("from this run")
                return real(*a)
            with mock.patch.object(gen, "run_once", run):
                repository.generate("p2", "--libraries", "flair")
        run = repository.record("p2")["libraries"]["flair"]["runs"][0]
        self.assertEqual((repository.copy / "evaluation/logs-p2" / run["analyzer_log"]).read_text(), "from this run")
        repository.run("collect", "--policy", "p2", "--pilot", str(self.root / "pilot"))
        self.assertTrue((self.root / "pilot/policies/p2/logs" / run["analyzer_log"]).exists())

    def test_a_missing_policy_is_recorded_not_dropped(self):
        repository = FakeRepository(self.root, {"flair": {"failures": 99}})
        repository.generate("p2")
        repository.run("collect", "--policy", "p2", "--pilot", str(self.root / "pilot"))
        loaded, _ = exp2.load_generated(self.root / "pilot/policies/p2", False)
        self.assertIsNone(loaded["flair"])
        self.assertIsNotNone(loaded["yolov5"])

    def test_overwriting_anything_stops(self):
        for target in ("policies/flair.json", "cache/builtin.json", "../../original/evaluation/policies/flair.json"):
            root = self.root / hashlib.sha256(target.encode()).hexdigest()[:8]
            repository = FakeRepository(root, {"flair": {"touch": target}})
            with self.assertRaisesRegex(Stop, "outside its own folder"):
                repository.generate("p2")

    def test_the_copy_is_checked(self):
        repository = FakeRepository(self.root, {})
        with self.assertRaisesRegex(Stop, "separate"):
            gen.check_copy(repository.copy, repository.copy, repository.commit)
        with self.assertRaisesRegex(Stop, "commit"):
            gen.check_copy(repository.copy, repository.original, "0" * 40)
        (repository.copy / "analyze/analyze.sc").write_text("// changed\n")
        with self.assertRaisesRegex(Stop, "tracked"):
            repository.generate("p2")

    def test_real_script_is_refused_with_test_data(self):
        repository = FakeRepository(self.root, {})
        with mock.patch.object(gen, "REAL_GENERATOR_SHA256", gen.sha256(FAKE_GENERATOR.encode())):
            with self.assertRaisesRegex(Stop, "real PickleBall"):
                repository.generate("p2")

    def test_p5_cache_check(self):
        repository = FakeRepository(self.root, {})
        folder = repository.copy / "evaluation/cache-p5"
        repository.run("p5-cache", "--policy", "p5", "--core", str(repository.core))
        good = (folder / "p1.json").read_text()
        for bad in (good.replace("torch.A", "torch.Z"), good.replace(gen.P1_KEY, "torch.nn.Module"), "[]"):
            (folder / "p1.json").write_text(bad)
            with self.assertRaises(Stop):
                repository.generate("p5")
        (folder / "p1.json").write_text(good)
        (folder / "notes.txt").write_text("")
        with self.assertRaisesRegex(Stop, "exactly one file"):
            repository.generate("p5")

    def test_changed_after_generation(self):
        repository = FakeRepository(self.root, {})
        repository.generate("p2")
        path = repository.copy / "evaluation/policies-p2/flair.json"
        path.write_text(path.read_text().replace("torch.A", "torch.X"))
        with self.assertRaisesRegex(Stop, "changed after"):
            repository.run("collect", "--policy", "p2", "--pilot", str(self.root / "pilot"))

    def test_manifest_changes_only_the_named_settings(self):
        text = '[system]\ncache_dir = "cache/" # c\npolicies_dir = "policies/"\n[libraries.x]\ncache_dir = "own/"\n'
        self.assertEqual(gen.copied_manifest(text, "new/"), text.replace('"policies/"', '"new/"'))
        self.assertEqual(gen.copied_manifest(text, "new/", "c5/"),
                         text.replace('"policies/"', '"new/"').replace('"cache/"', '"c5/"'))
        for bad in ("[system]\n", text + "a = [1, 2]\n"):
            with self.assertRaises(Stop):
                gen.copied_manifest(bad, "new/")

    def test_resolving_classes(self):
        for name, answer in (("builtins.set", True), ("collections.OrderedDict", True), ("os.path.join", False),
                             ("no_such_module.X", False), ("builtins.missing", False), ("collections", False)):
            self.assertEqual(gen.resolves_to_class(name), answer, name)


# ---- Decision rules -----------------------------------------------------------------


def facts(groups=60, repositories=None, p4=F(1), rescue=F(0), rescued=0, uncovered=0):
    return {"groups": groups, "repositories": repositories or max(groups, 10), "p4": p4, "rescue": rescue,
            "rescued_groups": rescued, "uncovered_groups": uncovered}


HELPED = dict(groups=20, p4=F(1, 2), rescue=F(1, 10), rescued=2)


class Decision(unittest.TestCase):
    def label(self, *libraries, complete=True):
        return exp2.decide({f"l{i}": f for i, f in enumerate(libraries)}, complete)["label"]

    def test_every_outcome(self):
        flat, helped = facts(), facts(**HELPED)
        self.assertEqual(self.label(helped, helped, flat), exp2.HELPS)
        self.assertEqual(self.label(flat, flat, flat), exp2.LITTLE)
        self.assertEqual(self.label(flat, flat, facts(groups=59)), exp2.NO_BENEFIT)
        self.assertEqual(self.label(helped, flat, flat), exp2.INCONCLUSIVE)
        self.assertEqual(self.label(helped, helped), exp2.NO_DECISION)  # T4 comes first
        self.assertEqual(self.label(), exp2.NO_DECISION)

    def test_borders(self):
        flat, tiny = facts(), F(1, 10**6)
        for change, expected in (
            ({}, exp2.HELPS), ({"rescue": F(1, 10) - tiny}, exp2.INCONCLUSIVE), ({"rescued": 1}, exp2.INCONCLUSIVE),
        ):
            self.assertEqual(self.label(facts(**{**HELPED, **change}), facts(**HELPED), flat), expected)
        for change, expected in (
            ({"rescue": F(2, 100), "p4": F(95, 100)}, exp2.LITTLE), ({"rescue": F(2, 100) + tiny}, exp2.INCONCLUSIVE),
            ({"p4": F(95, 100) - tiny}, exp2.INCONCLUSIVE), ({"groups": 59}, exp2.NO_BENEFIT),
        ):
            self.assertEqual(self.label(facts(**change), flat, flat), expected)
        for change, expected in (
            (dict(groups=5, repositories=10), exp2.NO_BENEFIT), (dict(groups=4, repositories=10), exp2.NO_DECISION),
            (dict(groups=5, repositories=9), exp2.NO_DECISION),
        ):
            self.assertEqual(self.label(facts(**change), flat, flat), expected)

    def test_libraries_below_the_minimum_do_not_count(self):
        small = facts(**{**HELPED, "groups": 4})
        self.assertEqual(self.label(facts(), facts(), facts(), small, small), exp2.LITTLE)

    def test_settings_never_count(self):
        with self.assertRaises(Stop):
            exp2.decide({exp1.SETTINGS_CASE: facts()})

    def test_incomplete_traces_give_no_decision(self):
        self.assertEqual(self.label(facts(), facts(), facts(), complete=False), exp2.NO_DECISION)

    def test_missing_static_policy(self):
        """A label is given only if no possible rescue rate changes it."""
        unknown = dict(rescue=None, rescued=None)
        helped, flat = facts(**HELPED), facts()
        self.assertEqual(self.label(helped, helped, facts(**unknown)), exp2.HELPS)
        # P4 covers everything, so rescue must be 0
        self.assertEqual(self.label(flat, flat, facts(**unknown)), exp2.LITTLE)
        # could reach 10 points in 2 groups: helps or inconclusive, so undecided
        open_ = facts(p4=F(8, 10), uncovered=12, **unknown)
        result = exp2.decide({"a": helped, "b": flat, "c": open_})
        self.assertEqual((result["label"], result["possible"]), (exp2.NO_DECISION, [exp2.INCONCLUSIVE, exp2.HELPS]))
        # only one uncovered group: it can never help, and P4 is too low for T6
        self.assertEqual(self.label(helped, flat, facts(p4=F(8, 10), uncovered=1, **unknown)), exp2.INCONCLUSIVE)

    def test_missing_policy_agrees_with_trying_every_value(self):
        for p4_hundredths, uncovered in product(range(0, 101, 5), range(0, 4)):
            p4 = F(p4_hundredths, 100)
            seen = set()
            for step, rescued in product(range(0, 101), range(0, uncovered + 1)):
                rescue = F(step, 100) * (1 - p4)
                if (rescue == 0) == (rescued == 0):
                    seen |= exp2.possible_outcomes(facts(p4=p4, rescue=rescue, rescued=rescued))
            if uncovered == 0 and p4 != 1 or p4 == 1 and uncovered:
                continue  # impossible combinations
            allowed = exp2.possible_outcomes(facts(p4=p4, rescue=None, rescued=None, uncovered=uncovered))
            self.assertEqual(seen, allowed, (p4, uncovered))

    def test_upper_limits_in_section_8(self):
        for events, total, shown in ((0, 6, 39), (0, 60, 4.9), (1, 60, 7.7), (0, 149, 2.0)):
            self.assertAlmostEqual(exp2.upper_limit(events, total) * 100, shown, delta=0.4 if shown == 39 else 0.05)
        self.assertEqual(exp2.upper_limit(3, 3), 1.0)

    def test_values_appear_in_the_preregistration(self):
        path = HERE / "preregistration.md"
        if not path.exists():
            self.skipTest("preregistration not beside the tests")
        text = path.read_text(encoding="utf-8")
        for words in (
            "At least 3 model libraries with 5 or more publisher groups and 10 or more repositories",
            "Rescue of at least 10 points in 2 or more model libraries, with rescues in 2 or more publisher groups in each",
            "Rescue of 2 points or less, and Cov(P4) of at least 95%, in every qualifying model library, each with at"
            " least 60 publisher groups", "explains 80% or more of missing permissions",
            "A policy that fails after 5 attempts is reported as missing, not dropped",
            "torch/nn.py:<module>.Module", *(f"{x[0].upper()}{x[1:]}" for x in (exp2.HELPS, exp2.LITTLE)),
            exp2.NO_BENEFIT, "The minimum is not lowered",
        ):
            self.assertIn(words, text)
        self.assertEqual((exp2.GATE_LIBRARIES, exp2.HELPS_RESCUE, exp2.HELPS_LIBRARIES, exp2.HELPS_GROUPS,
                          exp2.LITTLE_RESCUE, exp2.LITTLE_P4_COVERAGE, exp2.LITTLE_GROUPS, exp2.NARROW_SHARE,
                          gen.ATTEMPT_LIMIT, exp1.MIN_GROUPS, exp1.MIN_REPOSITORIES),
                         (3, F(1, 10), 2, 2, F(1, 50), F(19, 20), 60, F(4, 5), 5, 5, 10))


class TooNarrow(unittest.TestCase):
    def verdict(self, rows, qualifying=("a",)):
        """rows: (case, policies, repository, kind, name, cause)"""
        missing = {"P4": {}, "P6": {}}
        labels = {}
        for case, policies, repository, kind, name, cause in rows:
            labels[case, repository, kind, name] = (cause,) * 3
            for p in policies:
                missing[p].setdefault(case, {})[repository, kind, name] = ["f"]
        return exp2.too_narrow(missing, labels, list(qualifying))[0]

    def test_readings(self):
        mismatch, library = "name mismatch", "library class"
        both = ("P4", "P6")
        four = [("a", both, f"p/{i}", "global", "x", mismatch) for i in range(4)]
        self.assertEqual(self.verdict(four + [("a", both, "p/9", "global", "x", library)]), "met under every reading")
        self.assertEqual(self.verdict(four[:3] + [("a", both, "p/9", "global", "x", library)]),
                         "not met under any reading")
        self.assertIn("depends", self.verdict(four + [("a", ("P4",), f"q/{i}", "global", "x", library) for i in range(2)]))
        self.assertIn("not applicable", self.verdict([]))
        # libraries that do not qualify are left out
        self.assertEqual(self.verdict(four + [("b", both, "q/1", "global", "x", library)] * 3), "met under every reading")


# ---- Coverage ----------------------------------------------------------------------------


def repo(*letters, kind="invocation"):
    """One file that needs the core and calls lib.<letter>."""
    names = [f"lib.{x}" for x in letters]
    return {"best.pt": exp2.pairs(["torch.A", *names], names if kind == "invocation" else [])}


class Coverage(unittest.TestCase):
    core = exp2.pairs(["torch.A"], ["torch.A"])

    # By hand. P4 under publisher hold-out: A needs x (also in B): covered. B: b1 needs x: covered,
    # b2 needs y, only in b2: not covered. C needs s, only in C: not covered. D needs nothing: covered.
    # Cov(P4) = (1 + 1/2 + 0 + 1) / 4 = 5/8. P5 knows s: C is rescued, so Cov(P6) = 7/8.
    # Cov(P5) = (0 + 0 + 1 + 1) / 4 = 1/2. C1 knows y: b2 rescued, Cov = (1 + 1 + 0 + 1) / 4 = 3/4.
    repositories = {"pA/a1": repo("x"), "pB/b1": repo("x"), "pB/b2": repo("y"), "pC/c1": repo("s"), "pD/d1": repo()}
    static = {"P2": None, "P3": exp2.pairs(["torch.A"], []), "P5": exp2.pairs(["lib.s"], ["lib.s"]), "C1": ["lib.y"]}

    def analyse(self, repositories=None, static=None, minimum=1, links=()):
        repositories = repositories or self.repositories
        groups = exp1.build_groups(repositories, links)
        return exp2.analyse(repositories, groups, links, self.core, static or self.static, minimum)

    def test_by_hand(self):
        r = self.analyse()
        self.assertEqual(r["coverage"], {"P1": F(1, 4), "P3": F(1, 4), "P4": F(5, 8), "P5": F(1, 2), "P6": F(7, 8),
                                         "C1": F(3, 4)})
        self.assertEqual(r["metrics"], {"headroom": F(3, 8), "rescue": F(1, 4), "learned_only": F(3, 8),
                                        "c1_rescue": F(1, 8)})
        self.assertEqual(r["rescue"], {"repositories": ["pC/c1"], "groups": ["pc"]})
        self.assertEqual(r["uncovered_groups"], 2)
        cost = {fold: e["P6"]["cost"] for fold, e in r["splits"][exp1.PRIMARY].items()}
        self.assertEqual(cost["pc"], {"global": 1, "invocation": 1})
        self.assertEqual(cost["pa"], {"global": 0, "invocation": 0})  # P4 already learned it from C

    def test_an_invocation_is_a_permission_of_its_own(self):
        """Allowing the name but not the call is not enough."""
        static = {**self.static, "P5": exp2.pairs(["lib.s"], [])}
        self.assertEqual(self.analyse(static=static)["metrics"]["rescue"], 0)
        wanted = exp2.missing_pairs(self.analyse(static=static), "P6")
        self.assertIn(("pC/c1", "invocation", "lib.s"), wanted)
        self.assertNotIn(("pC/c1", "global", "lib.s"), wanted)

    def test_learning_keeps_the_two_lists_apart(self):
        only_import = {"pA/a": repo("x", kind="global"), "pB/b": repo("x")}
        r = self.analyse(only_import)
        self.assertEqual(r["per_group"]["P4"], {"pa": 1, "pb": 0})

    def test_missing_policies_are_not_replaced(self):
        r = self.analyse(static={"P5": None})
        self.assertEqual(r["available"], ["P1", "P4"])
        self.assertNotIn("rescue", r["metrics"])
        self.assertIsNone(exp2.library_facts(r)["rescue"])

    def test_two_sources_changes_only_learning(self):
        r = self.analyse(minimum=2)
        self.assertEqual((r["coverage"]["P4"], r["coverage"]["P6"], r["coverage"]["P5"]), (F(1, 4), F(1, 2), F(1, 2)))

    def test_links_move_copies_together(self):
        r = self.analyse(links=[("u", "pA/a1", "pB/b1", "1", "hash")])
        self.assertEqual(r["per_group"]["P4"]["pa+pb"], 0)  # x is no longer in training

    def test_static_only_adds(self):
        """Rescue is never negative and P6 contains P4 and P5, on many small random cases."""
        import random
        generator = random.Random(1)
        for _ in range(60):
            letters = "uvwxyz"
            repositories = {f"p{generator.randrange(5)}/r{i}": repo(*generator.sample(letters, generator.randrange(4)))
                            for i in range(8)}
            chosen = [f"lib.{x}" for x in generator.sample(letters, 2)]
            r = self.analyse(repositories, {"P5": exp2.pairs(chosen, chosen)})
            if r["coverage"]:
                self.assertGreaterEqual(r["metrics"]["rescue"], 0)
                self.assertGreaterEqual(r["metrics"]["learned_only"], 0)
                self.assertLessEqual(r["metrics"]["rescue"], r["metrics"]["headroom"])

    def test_counts_merge_builtin_spellings(self):
        policy = exp2.pairs(["__builtin__.set", "builtins.set", "a.b"], ["builtins.set"])
        self.assertEqual((exp2.kind_count(policy, "global"), len(exp2.merged(policy))), (3, 3))

    def test_intervals_only_from_20_groups(self):
        for groups in (19, 20):
            repositories = {f"p{i}/r": repo("x" if i % 2 else "s") for i in range(groups)}
            r = self.analyse(repositories)
            self.assertEqual("rescue" in r["intervals"], groups == 20)


class Selection(unittest.TestCase):
    def listing(self, *files, tags=("ultralytics",), name="p/r"):
        return [{"repository": name, "revision": "1", "tags": list(tags), "files": list(files)}]

    def trace(self, file, names=("lib.x",), complete=True, revision="1", name="p/r"):
        return {"repository": name, "file": file, "revision": revision, "sha256": "0", "globals": list(names),
                "invocations": [], "complete": complete, "problems": [] if complete else ["made up"]}

    def test_files(self):
        listing = self.listing("a/best.pt", "b/best.pt", "optimizer.pt", "training_args.bin", "README.md")
        traces = [self.trace("a/best.pt"), self.trace("b/best.pt", ["lib.y"]), self.trace("training_args.bin")]
        selected, exclusions, incomplete = exp2.select(listing, traces)
        self.assertEqual(set(selected["ultralytics"]["p/r"]), {"a/best.pt", "b/best.pt"})  # same name, both kept
        self.assertEqual(set(selected[exp1.SETTINGS_CASE]["p/r"]), {"training_args.bin"})
        self.assertEqual([e[2] for e in exclusions], ["optimizer.pt", "training_args.bin"])
        self.assertEqual(incomplete, [])

    def test_gaps_in_traces_are_reported(self):
        listing = self.listing("a.pt", "b.pt", "c.pt")
        traces = [self.trace("a.pt"), self.trace("b.pt", complete=False)]
        selected, exclusions, incomplete = exp2.select(listing, traces)
        self.assertEqual([i[2:] for i in incomplete], [("b.pt", "made up"), ("c.pt", "never traced")])
        self.assertIn(("p/r", "ultralytics", "c.pt", "empty import list"), exclusions)

    def test_stops(self):
        listing = self.listing("a.pt")
        for bad_listing, traces in (
            (listing, [self.trace("a.pt"), self.trace("a.pt")]), (listing + listing, []),
            (listing, [self.trace("a.pt", revision="2")]), (listing, [self.trace("z.pt")]),
        ):
            with self.assertRaises(Stop):
                exp2.select(bad_listing, traces)

    def test_unknown_libraries_are_not_added(self):
        """Round 8 defines membership for five test cases only."""
        selected, exclusions, _ = exp2.select(self.listing("model.pkl", tags=["fastai"]), [])
        self.assertFalse(any(selected.values()))
        self.assertEqual(exclusions[0][3], "matches no test case")


class Feasibility(unittest.TestCase):
    def test_chances_agree_with_listing_every_outcome(self):
        """Three libraries of 5 groups, compared with the real decision function."""
        rescue, other, size = 0.3, 0.1, 5
        found = feasibility.decision_chances((size,) * 3, rescue, other)
        expected = dict.fromkeys(found, 0.0)
        single = {}
        for groups in product("rmc", repeat=size):  # rescued, missed, covered
            chance = 1.0
            for g in groups:
                chance *= {"r": rescue, "m": other, "c": 1 - rescue - other}[g]
            key = groups.count("r"), groups.count("m")
            single[key] = single.get(key, 0) + chance
        for combination in product(single, repeat=3):
            chance, libraries = 1.0, {}
            for i, (r, m) in enumerate(combination):
                chance *= single[r, m]
                libraries[str(i)] = facts(groups=size, p4=F(size - r - m, size), rescue=F(r, size), rescued=r)
            expected[exp2.decide(libraries)["label"]] += chance
        for name in expected:
            self.assertAlmostEqual(expected[name], found[name])
        self.assertAlmostEqual(sum(found.values()), 1)

    def test_one_small_library_rules_out_adds_little(self):
        self.assertEqual(feasibility.decision_chances((60, 60, 60, 5), 0.0, 0.0)[exp2.LITTLE], 0)
        self.assertEqual(feasibility.decision_chances((60, 60, 60), 0.0, 0.0)[exp2.LITTLE], 1)

    def test_expected_counts_match_the_preregistration(self):
        path = HERE / "preregistration.md"
        if not path.exists():
            self.skipTest("preregistration not beside the tests")
        text = path.read_text(encoding="utf-8")
        shown = {"flair": "Flair", "pyannote": "PyAnnote", "yolov5": "YOLOv5", "ultralytics": "Ultralytics"}
        for name, (repositories, groups) in feasibility.EXPECTED.items():
            self.assertIn(f"| {shown[name]} | {repositories} | {groups}", text)

    def test_a_shared_official_file_name_merges_publishers(self):
        """Link rule 2 as it stands: 40 of 60 publishers that keep an official weight file
        under its own name become one group, whatever their own model is."""
        repositories = {f"p{i}/own{i}": {"best.pt": set(), **({"yolov8n.pt": set()} if i < 40 else {})} for i in range(60)}
        links = exp1.automatic_links("ultralytics", repositories, {})
        self.assertEqual(len(set(exp1.build_groups(repositories, links).values())), 21)


# ---- The whole pipeline, from made-up pickles and a fake analyzer to the summary ----------------

TAGS = {"flair": ["flair"], "ultralytics": ["ultralytics"], "yolov5": ["yolov5"], "pyannote": ["pyannote"]}
FILE = {"flair": "pytorch_model.bin", "pyannote": "pytorch_model.bin", "ultralytics": "best.pt", "yolov5": "best.pt"}


class Pipeline(unittest.TestCase):
    """Three libraries of 10 publishers with one repository each. In every library 7 need
    only a shared learned name, `static` each need their own name that only the analyzer finds, and the
    others need a name nobody else has. By hand: Cov(P4) = 7/10, rescue = static/10."""

    def build(self, static, cases=("flair", "ultralytics", "yolov5"), plan=None, broken=None, publishers=10, card=None):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.pilot, self.repository = root / "pilot", FakeRepository(root / "repo", plan or {})
        self.repository.all_policies(self.pilot)
        data = self.pilot / "data/exp2"
        (data / "hf_snapshot/cards").mkdir(parents=True)
        (self.pilot / "policies/p1_core.json").write_bytes(self.repository.core.read_bytes())
        listing, wanted = [], []
        for case in cases:
            library = exp2.STATIC_NAME[case]
            for i in range(publishers):
                name = f"{case[:2]}pub{i}/{case}-{i:02}"
                call = f"{library}.shared" if i < publishers - 3 else (
                    f"{library}.model.Static{i - publishers + 3}" if i < publishers - 3 + static[case] else f"{library}.only{i}")
                path = root / "models" / name / FILE[case]
                path.parent.mkdir(parents=True)
                path.write_bytes(made_up_pickle(["torch.A", "__builtin__.set", call], ["torch.A"] * len(wanted)) if name != broken else b"broken")
                listing.append({"repository": name, "revision": "r1", "tags": TAGS[case], "files": [FILE[case], "README.md"]})
                wanted.append({"repository": name, "revision": "r1", "file": FILE[case]})
        text = json.dumps({"status": "TEST", "repositories": listing}).encode()
        (data / "repositories.json").write_bytes(text)
        records = []
        for r in listing:
            entry = {"repository": r["repository"], "status": "ok", "base_model": None, "card": None,
                     "files": [{"path": f, "size": 1, "sha256": None} for f in r["files"]]}
            if card and r["repository"] == card[0]:
                (data / "hf_snapshot/cards/c.md").write_text(card[1])
                entry["card"] = {"file": "c.md", "sha256": exp1.sha256(card[1].encode())}
            records.append(entry)
        (data / "hf_snapshot/hf_metadata.json").write_text(
            json.dumps({"trace_sha256": exp1.sha256(text), "repositories": records}))
        (root / "files.json").write_text(json.dumps(wanted))
        quiet(tracer.main, ["--test-data", "--files", str(root / "files.json"), "--root", str(root / "models"),
                            "--out", str(data / "traces.jsonl")])
        (self.pilot / "data/traces.jsonl").write_text(json.dumps({"repository": listing[0]["repository"]}) + "\n")
        return quiet(exp2.main, ["prepare", "--test-data", "--pilot", str(self.pilot)])

    def run_it(self):
        quiet(exp2.main, ["run", "--test-data", "--pilot", str(self.pilot), "--core59", str(self.repository.core59)])
        self.summary = (self.pilot / "results/exp2/summary.md").read_text()
        return json.loads((self.pilot / "results/exp2/decision.json").read_text())

    def rows(self, name):
        with open(self.pilot / "results/exp2" / name, newline="") as handle:
            return list(csv.DictReader(handle))

    def label_causes(self, cause):
        rows = {(r["test_case"], r["repository"], r["list"], r["permission"])
                for r in self.rows("missing_permissions.csv") if r["policy"] == "P4"}
        (self.pilot / "data/exp2/cause_labels.csv").write_bytes(
            exp1.csv_bytes(exp2.LABEL_KEY + exp1.LABELS, [(*r, *[cause(r)] * 3) for r in sorted(rows)]))

    def test_helps(self):
        shown = self.build({"flair": 2, "ultralytics": 3, "yolov5": 0})
        self.assertIn("Data gate: 3 of 3 qualifying model libraries, passed", shown)
        decision = self.run_it()
        self.assertEqual((decision["label"], decision["too_narrow"]), (exp2.HELPS, "not labelled yet"))
        main = {r["test_case"]: r for r in self.rows("library_results.csv") if r["analysis"] == exp1.MAIN}
        for case, rescue in (("flair", 0.2), ("ultralytics", 0.3), ("yolov5", 0)):
            self.assertAlmostEqual(float(main[case]["coverage_p4"]), 0.7)
            self.assertAlmostEqual(float(main[case]["rescue"]), rescue)
            self.assertEqual(int(main[case]["rescued_groups"]), round(rescue * 10))

    def test_ten_points_in_one_group_do_not_help(self):
        self.build({"flair": 1, "ultralytics": 1, "yolov5": 0})
        decision = self.run_it()
        main = {r["test_case"]: r for r in self.rows("library_results.csv") if r["analysis"] == exp1.MAIN}
        self.assertEqual((main["flair"]["rescue"], main["flair"]["rescued_groups"]), ("0.100000", "1"))
        self.assertEqual(decision["label"], exp2.INCONCLUSIVE)

    def test_two_runs_give_the_same_bytes(self):
        self.build({"flair": 1, "ultralytics": 0, "yolov5": 0})
        folder = self.pilot / "results/exp2"
        self.run_it()
        first = {p.name: p.read_bytes() for p in folder.iterdir()}
        self.run_it()
        self.assertEqual(first, {p.name: p.read_bytes() for p in folder.iterdir()})
        manifest = json.loads((self.pilot / "manifest.json").read_text())["experiments"]["exp2"]
        self.assertEqual(manifest["outputs"]["results/exp2/summary.md"], exp1.sha256(first["summary.md"]))
        self.assertIn("policies/p5/flair.json", manifest["policies"])
        self.assertEqual(repro.verify(self.pilot, "exp2")[0], [])
        self.assertIn("TEST OUTPUT from made-up data", self.summary)
        self.assertIn("| flair | in Experiment 1 | 1 | 1 |", self.summary)
        self.assertIn("| flair | new | 9 | 9 |", self.summary)

    def test_gate_not_passed(self):
        self.assertIn("NOT passed", self.build({"flair": 0, "ultralytics": 0}, cases=("flair", "ultralytics")))
        decision = self.run_it()
        self.assertEqual((decision["gate"], decision["label"]), (False, exp2.NO_DECISION))
        self.assertIn("not reported", decision["too_narrow"])

    def test_labels_and_too_narrow(self):
        self.build({"flair": 0, "ultralytics": 0, "yolov5": 0})
        self.run_it()
        self.label_causes(lambda r: "library class")
        self.assertEqual(self.run_it()["too_narrow"], "met under every reading")
        self.label_causes(lambda r: "library class" if r[0] == "flair" else "name mismatch")
        self.assertIn("depends", self.run_it()["too_narrow"])
        path = self.pilot / "data/exp2/cause_labels.csv"
        path.write_text("\n".join(path.read_text().splitlines()[:-1]) + "\n")
        with self.assertRaisesRegex(Stop, "does not match"):
            self.run_it()

    def test_incomplete_trace_blocks_the_decision(self):
        self.build({"flair": 0, "ultralytics": 0, "yolov5": 0}, broken="flpub0/flair-00", publishers=12)
        decision = self.run_it()
        self.assertEqual((decision["gate"], decision["complete_traces"], decision["label"]), (True, False, exp2.NO_DECISION))
        self.assertIn("preliminary", decision["reason"])

    def test_missing_policy_reaches_the_report(self):
        self.build({"flair": 1, "ultralytics": 0, "yolov5": 0}, plan={"flair": {"failures": 10**6}})
        decision = self.run_it()
        self.assertEqual(decision["label"], exp2.INCONCLUSIVE)  # no other library can help
        self.assertIn("policy missing", self.summary)
        cost = {(r["policy"], r["library"]): r for r in self.rows("analysis_cost.csv")}
        self.assertEqual((cost["p5", "flair"]["status"], cost["p5", "flair"]["attempts"]), ("missing", "5"))

    def test_changed_inputs_stop(self):
        self.build({"flair": 0, "ultralytics": 0, "yolov5": 0})
        for name in ("policies/p5/flair.json", "data/exp2/groups.csv", "data/exp2/traces.jsonl", "data/exp2/repositories.json"):
            path = self.pilot / name
            good = path.read_bytes()
            path.write_bytes(good.replace(b"flair", b"flare", 1).replace(b"torch.A", b"torch.Q", 1) + b" ")
            with self.assertRaises((Stop, ValueError), msg=name):
                self.run_it()
            path.write_bytes(good)
        self.run_it()

    def test_never_generated_is_not_missing(self):
        self.build({"flair": 0, "ultralytics": 0, "yolov5": 0})
        path = self.pilot / "policies/p5/generation.json"
        record = json.loads(path.read_text())
        del record["libraries"]["flair"]
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(Stop, "never generated"):
            self.run_it()

    def test_test_data_cannot_be_an_approved_run(self):
        self.build({"flair": 0, "ultralytics": 0, "yolov5": 0})
        with self.assertRaisesRegex(Stop, "test data"):
            quiet(exp2.main, ["run", "--approved-run", "--pilot", str(self.pilot), "--core59", str(self.repository.core59)])

    def test_rule_4_waits_for_the_labellers(self):
        shown = self.build({"flair": 0, "ultralytics": 0, "yolov5": 0},
                           card=("flpub0/flair-00", "This model fine-tunes flair-01."))
        self.assertIn("Decide the 1 statements", shown)
        with self.assertRaisesRegex(Stop, "not been decided"):
            self.run_it()
        row = ("flair", "flpub0/flair-00", "flpub1/flair-01", "card", "This model fine-tunes flair-01.")
        path = self.pilot / "data/exp2/rule4_decisions.csv"
        path.write_bytes(exp1.csv_bytes(exp1.DECISION_HEADER, [(*row, "yes", "yes", "yes", "")]))
        self.assertIn("flair: 10 repositories, 9 publisher groups", quiet(
            exp2.main, ["prepare", "--test-data", "--pilot", str(self.pilot)]))
        path.write_bytes(exp1.csv_bytes(exp1.DECISION_HEADER, [(*row, "yes", "no", "unresolved", "talked")]))
        quiet(exp2.main, ["prepare", "--test-data", "--pilot", str(self.pilot)])
        self.assertIn(exp1.PAIRS_LINKED, self.run_it()["sensitivity_checks"])


if __name__ == "__main__":
    unittest.main()
