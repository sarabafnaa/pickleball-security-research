"""Experiment 3 with real PyTorch and model libraries, on model files made here.

The files hold random weights and are written by test_exp3_generate.py inside the image, so
nothing is downloaded. For each file the tracer of Experiment 2 lists what it asks for. P1 and
that list form the policy, as in P4, and PickleBall's unchanged enforcer loads the file under it.

    EXP3_LIBRARY_IMAGES=exp3-yolo-test python3 test_exp3_libraries.py -v
    EXP3_LIBRARY_IMAGES=exp3-flair-test EXP3_EXPECTED_FILES=flair.bin python3 test_exp3_libraries.py -v

A pass says that the scripts and the enforcer work together for these made-up files. It is no
result about any published model. Without the images the tests are skipped.
"""

import hashlib
import io
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

import exp2
import exp2_trace
import exp3
import exp3_rules as rules
from exp3_run import DockerRunner, NATIVE_ENVIRONMENT

HERE = Path(__file__).resolve().parent
IMAGES = os.environ.get("EXP3_LIBRARY_IMAGES", "exp3-yolo-test")
LIMITS = {"memory": "6g", "disk": "1g", "pids": 200, "cpus": 2, "seconds": 240}
ADAPTER = {"ultralytics.pt": "ultralytics", "yolov5.pt": "yolov5", "flair.bin": "flair", "pyannote.bin": "pyannote"}
RUN_TIME_NAMES = {"pyannote.bin": {("invocation", "builtins.getattr")}}
EXPECTED = set(filter(None, os.environ.get("EXP3_EXPECTED_FILES", "ultralytics.pt,yolov5.pt").split(",")))


def ready():
    try:
        return all(subprocess.run(["docker", "image", "inspect", f"{IMAGES}-{t}"], capture_output=True).returncode == 0
                   for t in ("control", "enforcer"))
    except OSError:
        return False


@unittest.skipUnless(ready(), f"Docker or the images {IMAGES}-control and {IMAGES}-enforcer are missing")
class Libraries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.holder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.holder.cleanup)
        cls.folder = Path(cls.holder.name)
        made = subprocess.run([
            "docker", "run", "--rm", "--network", "none", "--cap-drop", "ALL", "--memory", "6g",
            "--mount", f"type=bind,source={HERE / 'test_exp3_generate.py'},target=/exp3/generate.py,readonly",
            f"{IMAGES}-control", "python3", "-B", "/exp3/generate.py"], capture_output=True, check=True)
        cls.files = {}
        with tarfile.open(fileobj=io.BytesIO(made.stdout)) as archive:
            for entry in archive:
                cls.files[entry.name] = archive.extractfile(entry).read()
        cls.inputs = cls.folder / "inputs"
        cls.inputs.mkdir()
        image = HERE.parent / "evaluation/enforcement/test-yolov11/zidane.jpg"
        (cls.inputs / "zidane.jpg").write_bytes(image.read_bytes())
        sound = HERE.parent / "evaluation/enforcement/test-pyannote/test.wav"
        (cls.inputs / "test.wav").write_bytes(sound.read_bytes())
        cls.made_note = made.stderr.decode("utf-8", "replace")

    def wanted(self, name):
        """P1 and what the file asks for, as P4 is built, plus run-time names that P1 lacks."""
        return self.covered(name) | RUN_TIME_NAMES.get(name, set())

    def covered(self, name):
        """P1 and what the file asks for, as P4 is built."""
        return self.asked(name) | exp2.load_policy(HERE / "policies/p1_core.json")

    def asked(self, name):
        trace = exp2_trace.record("made/up", "1" * 40, name, self.files[name])
        self.assertTrue(trace["complete"], trace["problems"])
        return {("global", n) for n in trace["globals"]} | {("invocation", n) for n in trace["invocations"]}

    def load(self, name, pairs, adapter=None, **options):
        path, policy = self.folder / name, None
        path.write_bytes(self.files[name])
        if pairs is not None:
            policy = self.folder / "policy.json"
            policy.write_bytes(exp3.policy_bytes(pairs))
        request = {"file": path, "sha256": hashlib.sha256(self.files[name]).hexdigest(), "policy_file": policy,
                   "adapter": adapter or ADAPTER.get(name, "torch"), "packages": ["torch"],
                   "image": f"{IMAGES}-{'enforcer' if policy else 'control'}", **options}
        evidence = {**DockerRunner(LIMITS, self.inputs, "libraries").run(request), "policy": "P" if policy else None}
        self.assertTrue(evidence["removed"])
        return evidence, rules.file_outcome(evidence)

    def show(self, evidence, found):
        return f"{found}\n{[e for e in evidence['events'] if e['event'] == 'error']}\n{evidence['output_end'][-1500:]}"

    def test_the_expected_files_were_made(self):
        self.assertEqual(EXPECTED - set(self.files), set(), self.made_note[-3000:])

    def test_every_file_loads_without_a_policy(self):
        for name in self.files:
            with self.subTest(name):
                evidence, found = self.load(name, None)
                self.assertEqual(found[0], rules.LOADS, self.show(evidence, found))

    def test_traced_permissions_are_enough_for_a_clean_load(self):
        """What the tracer lists is what the enforcer asks for, in both PyTorch formats."""
        for name in self.files:
            with self.subTest(name):
                evidence, found = self.load(name, self.wanted(name))
                self.assertEqual(found[0], rules.CLEAN, self.show(evidence, found))
                self.assertTrue(any(e["matched"] for e in rules.events(evidence, "enforcer_enter")))

    def test_one_missing_permission_is_seen(self):
        for name in self.files:
            rebuild = ("invocation", "torch._utils._rebuild_tensor_v2")
            with self.subTest(name):
                self.assertIn(rebuild, self.wanted(name))
                evidence, found = self.load(name, self.wanted(name) - {rebuild})
                self.assertEqual(found[0], rules.FAILED, self.show(evidence, found))
                self.assertIn(("torch._utils._rebuild_tensor_v2", "__call__"),
                              {(e["name"], e["operation"]) for e in rules.events(evidence, "stand_in_invoked")})

    def test_a_call_is_checked_under_its_run_time_name(self):
        """PyTorch writes __builtin__.set, and the enforcer checks the call as builtins.set. The
        traced names alone are therefore not enough. P1 holds both spellings, so P1, P4 and P6
        are not affected for this name. Amendment 4, E.3 describes the difference."""
        asked = self.asked("module-zip.bin")
        self.assertIn(("invocation", "__builtin__.set"), asked)
        evidence, found = self.load("module-zip.bin", asked)
        self.assertEqual(found[0], rules.FAILED)
        self.assertIn("Tried to call builtins.set", found[1])
        self.assertEqual(self.load("module-zip.bin", asked | {("invocation", "builtins.set")})[1][0], rules.CLEAN)

    def test_a_covered_file_can_fail_because_of_the_run_time_name(self):
        """Python 3.11.2 writes an Enum member as a call of __builtin__.getattr, and the enforcer
        checks builtins.getattr. P1 has neither, so the file is covered and does not load. The
        registered rule counts this as a disagreement. Nothing is adjusted for it."""
        for name in RUN_TIME_NAMES:
            if name in self.files:
                with self.subTest(name):
                    self.assertIn(("invocation", "__builtin__.getattr"), self.asked(name))
                    evidence, found = self.load(name, self.covered(name))
                    self.assertEqual(found[0], rules.FAILED, self.show(evidence, found))
                    self.assertIn("Tried to call builtins.getattr", found[1])

    def test_pytorch_own_loader_is_never_taken_for_the_enforcer(self):
        """The variable makes torch.load use its own unpickler, also in the enforcer image."""
        evidence, found = self.load("tensors-zip.bin", None, native=True)
        self.assertIn("TORCH_FORCE_WEIGHTS_ONLY_LOAD=1", evidence["command"])
        self.assertEqual(found[0], rules.LOADS)
        self.assertEqual({e["name"] for e in rules.events(evidence, "other_loader")}, {"torch weights_only"})
        evidence, found = self.load("tensors-zip.bin", self.wanted("tensors-zip.bin"), native=True)
        self.assertEqual(found[0], rules.NOT_PROCESSED, self.show(evidence, found))
        self.assertEqual(len(NATIVE_ENVIRONMENT), 1)


if __name__ == "__main__":
    unittest.main()
