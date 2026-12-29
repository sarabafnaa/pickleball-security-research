"""Tests for the shared reproducibility tools, on made-up files in temporary folders.

    python3 -m unittest -v test_repro
"""

import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import repro

ENVIRONMENT = {"python": "3.x"}


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.pilot = self.root / "one" / "pilot"
        self.build(self.pilot)

    def build(self, pilot):
        repro.write_outputs(pilot, {"data/in.csv": b"input", "policies/p.json": b"policy", "results/exp1/r.csv": b"result"})
        (pilot.parent / "surveys").mkdir()
        (pilot.parent / "surveys/trace.csv").write_bytes(b"trace")

    def record(self, pilot=None, experiment="exp1", **changes):
        pilot = pilot or self.pilot
        values = dict(
            test_data=True, commit=None, environment=ENVIRONMENT, policies=[pilot / "policies/p.json"],
            inputs=[pilot / "data/in.csv", pilot.parent / "surveys/trace.csv"], outputs=[pilot / "results/exp1/r.csv"])
        return repro.update_manifest(pilot, experiment, **{**values, **changes})

    def second_run(self):
        pilot = self.root / "two" / "pilot"
        shutil.copytree(self.pilot.parent, pilot.parent)
        return pilot


class Writing(Folder):
    def test_hash_of_a_file_and_of_its_content(self):
        content = b"x" * (3 << 20)
        repro.write_file(self.root / "big", content)
        self.assertEqual(repro.sha256_file(self.root / "big"), hashlib.sha256(content).hexdigest())
        self.assertEqual(repro.sha256(b""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")

    def test_fixed_formats(self):
        self.assertEqual(repro.csv_bytes(("a", "b"), [(1, "x,y"), ("é", "")]), 'a,b\n1,"x,y"\né,\n'.encode())
        self.assertEqual(repro.json_bytes({"b": 1, "a": 2}), b'{\n  "a": 2,\n  "b": 1\n}\n')

    def test_a_stopped_write_leaves_the_old_file(self):
        path = self.pilot / "data/in.csv"
        with mock.patch.object(repro.os, "replace", side_effect=OSError("stopped")):
            with self.assertRaises(OSError):
                repro.write_file(path, b"new")
        self.assertEqual(path.read_bytes(), b"input")

    def test_outputs_stay_inside_the_pilot_folder(self):
        for name in ("../x", "/x", "a/../../x", "a\\x", "C:/x", ""):
            with self.assertRaisesRegex(repro.Stop, "not a path inside"):
                repro.write_outputs(self.pilot, {"good.csv": b"", name: b""})
        self.assertFalse((self.pilot / "good.csv").exists())


class Environment(Folder):
    def test_python_and_packages(self):
        plain = repro.environment()
        self.assertEqual(plain["packages"], "standard library only")
        self.assertTrue(all(plain[k] for k in ("python", "python_implementation", "operating_system", "processor")))
        with mock.patch.object(repro.importlib.metadata, "version", return_value="2.5.0"):
            self.assertEqual(repro.environment(["torch"])["packages"], {"torch": "2.5.0"})
        with self.assertRaisesRegex(repro.Stop, "not installed"):
            repro.environment(["no-such-package-here"])

    def test_container_record(self):
        lock = self.root / "requirements.lock"
        lock.write_bytes(b"torch==2.5.0\n")
        digest = "sha256:" + "a" * 64
        found = repro.container_record("made-up", digest, lock, {"network": "none"})
        self.assertEqual(found["lockfile_sha256"], hashlib.sha256(b"torch==2.5.0\n").hexdigest())
        self.assertEqual(found["image_digest"], digest)
        self.assertNotEqual(found["configuration_sha256"],
                            repro.container_record("made-up", digest, lock, {"network": "host"})["configuration_sha256"])
        for wrong in ("latest", "sha256:abc", "a" * 64):
            with self.assertRaisesRegex(repro.Stop, "digest"):
                repro.container_record("made-up", wrong, lock, {})


class Manifest(Folder):
    def test_known_entry(self):
        entry = self.record(extra={"command": "x"})["experiments"]["exp1"]
        digest = {name: hashlib.sha256(name.encode()).hexdigest() for name in ("input", "trace", "policy", "result")}
        self.assertEqual(entry["inputs"], {"data/in.csv": digest["input"], "../surveys/trace.csv": digest["trace"]})
        self.assertEqual(entry["policies"], {"policies/p.json": digest["policy"]})
        self.assertEqual(entry["outputs"], {"results/exp1/r.csv": digest["result"]})
        self.assertEqual((entry["environment"], entry["extra"]), (ENVIRONMENT, {"command": "x"}))

    def test_experiments_do_not_overwrite_each_other(self):
        self.record()
        self.record(experiment="exp2", outputs=[])
        self.record(inputs=[])
        found = repro.read_manifest(self.pilot)["experiments"]
        self.assertEqual(sorted(found), ["exp1", "exp2"])
        self.assertEqual((found["exp1"]["inputs"], len(found["exp2"]["inputs"])), ({}, 2))

    def test_refusals(self):
        self.record()
        before = (self.pilot / "manifest.json").read_bytes()
        with self.assertRaisesRegex(repro.Stop, "mix made-up"):
            self.record(experiment="exp2", test_data=False, commit="c")
        with self.assertRaisesRegex(repro.Stop, "needs the commit"):
            self.record(test_data=False)
        with self.assertRaisesRegex(repro.Stop, "Unknown experiment"):
            self.record(experiment="exp4")
        self.assertEqual((self.pilot / "manifest.json").read_bytes(), before)
        for bad in ("{", "[]", '{"inputs": {}}', '{"format": 2, "experiments": {}}'):
            (self.pilot / "manifest.json").write_text(bad)
            with self.assertRaisesRegex(repro.Stop, "not a manifest"):
                self.record()

    def test_two_outside_files_with_one_name(self):
        with tempfile.TemporaryDirectory() as other:
            paths = [Path(other, folder, "same.csv") for folder in "ab"]
            for path in paths:
                repro.write_file(path, path.parent.name.encode())
            with self.assertRaisesRegex(repro.Stop, "Two different files"):
                self.record(inputs=paths)

    def test_verify(self):
        with tempfile.TemporaryDirectory() as other:
            outside = Path(other, "far.csv")
            outside.write_bytes(b"far")
            self.record(inputs=[self.pilot.parent / "surveys/trace.csv", outside])
        self.assertEqual(repro.verify(self.pilot), ([], ["exp1 inputs: far.csv"]))
        (self.pilot.parent / "surveys/trace.csv").write_bytes(b"other")
        (self.pilot / "results/exp1/r.csv").unlink()
        self.assertEqual(repro.verify(self.pilot, "exp1")[0], [
            "exp1 inputs: ../surveys/trace.csv changed after the run", "exp1 outputs: results/exp1/r.csv is missing"])
        with self.assertRaisesRegex(repro.Stop, "no recorded run of exp2"):
            repro.verify(self.pilot, "exp2")


class TwoRuns(Folder):
    def test_equal_runs(self):
        self.record()
        second = self.second_run()
        self.record(second, environment={"python": "3.y"})
        self.assertEqual(repro.compare(self.pilot, second), ([], ["exp1: the environments differ"]))

    def test_every_kind_of_difference(self):
        self.record(test_data=False, commit="c1")
        for file, part in (("data/in.csv", "inputs"), ("policies/p.json", "policies"), ("results/exp1/r.csv", "outputs")):
            second = self.second_run()
            (second / file).write_bytes(b"changed")
            self.record(second, test_data=False, commit="c1")
            self.assertEqual(repro.compare(self.pilot, second)[0], [f"exp1 {part}: {file} differs"])
            shutil.rmtree(second.parent)
        second = self.second_run()
        self.record(second, test_data=False, commit="c2")
        self.assertEqual(repro.compare(self.pilot, second)[0], ["exp1: the runs were made from different commits"])
        self.record(second, test_data=True)
        self.assertIn("exp1: one run used made-up data", repro.compare(self.pilot, second)[0])

    def test_a_file_changed_after_the_run_is_found(self):
        self.record()
        second = self.second_run()
        (second / "results/exp1/r.csv").write_bytes(b"changed later")
        problems, _ = repro.compare(self.pilot, second)
        self.assertEqual(len(problems), 1)
        self.assertIn("changed after the run", problems[0])

    def test_nothing_to_compare(self):
        self.record(outputs=[])
        with self.assertRaisesRegex(repro.Stop, "two different folders"):
            repro.compare(self.pilot, self.pilot)
        second = self.second_run()
        self.assertEqual(repro.compare(self.pilot, second)[0], ["exp1: no outputs are recorded"])
        self.record(second, experiment="exp2")
        self.assertIn("exp2 was run in only one of the two folders", repro.compare(self.pilot, second)[0])

    def test_command_line(self):
        self.record()
        second = self.second_run()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            repro.main(["verify", str(self.pilot)])
            repro.main(["compare", str(self.pilot), str(second), "--experiment", "exp1"])
        self.assertIn("matches the manifest", output.getvalue())
        self.assertIn("gave the same outputs", output.getvalue())
        (second / "results/exp1/r.csv").write_bytes(b"other")
        with contextlib.redirect_stdout(output), self.assertRaisesRegex(repro.Stop, "1 problems"):
            repro.main(["verify", str(second)])


class Commit(Folder):
    def git(self, *arguments):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t",
                        "-c", "commit.gpgsign=false", *arguments], check=True, capture_output=True)

    def test_only_committed_files_pass(self):
        path = self.pilot / "data/in.csv"
        with self.assertRaisesRegex(repro.Stop, "failed"):
            repro.check_committed(self.pilot, [path])
        self.git("init")
        self.git("add", ".")
        with self.assertRaisesRegex(repro.Stop, "Commit all"):
            repro.check_committed(self.pilot, [path])
        self.git("commit", "-m", "made up")
        self.assertRegex(repro.check_committed(self.pilot, [path]), "^[0-9a-f]{40}$")
        path.write_bytes(b"edited")
        with self.assertRaisesRegex(repro.Stop, "Commit all"):
            repro.check_committed(self.pilot, [path])
        (self.pilot / "new").write_bytes(b"")
        with self.assertRaisesRegex(repro.Stop, "failed"):
            repro.check_committed(self.pilot, [self.pilot / "new"])


if __name__ == "__main__":
    unittest.main()
