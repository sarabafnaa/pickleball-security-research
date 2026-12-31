"""Isolation tests of Experiment 3 in real containers. DRAFT for review.

They load only files that this script makes, with harmless functions from
test_exp3_library.py. Nothing is downloaded and no real model is used. Needs Docker and
the images of build.sh (default names exp3-plain-control and exp3-plain-enforcer).

    python3 test_exp3_containers.py -v

Without Docker or the images the tests are skipped, and the summary line says so.
CLAIMS names, for every claim, the test and the setting that is supposed to cause it.
"""

import json
import os
import re
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import exp3
import exp3_run
import exp3_rules as rules
from exp3_run import DockerRunner
import test_exp3
from test_exp3 import L, START, UNUSED, call, hashlib, model, name, policy

IMAGES = os.environ.get("EXP3_IMAGES", "exp3-plain")
LIMITS = {"memory": "256m", "disk": "32m", "pids": 40, "cpus": 1, "seconds": 20}
HERE = Path(__file__).resolve().parent
CLAIMS = (  # claim, test, setting
    ("No network", "test_no_network", "--network none"),
    ("No privileges", "test_no_privileges", "--cap-drop ALL, --security-opt no-new-privileges, --user"),
    ("Container files cannot be changed", "test_read_only", "--read-only"),
    ("The tested file, policy and scripts cannot be changed", "test_inputs_cannot_be_changed", ",readonly on every mount, --user"),
    ("Nothing of the host is visible", "test_nothing_of_the_host", "mounts, --env"),
    ("Only the planned mounts exist", "test_mounts_are_exactly_the_planned_ones", "DockerRunner.mounts, --tmpfs"),
    ("No program starts from a writable folder", "test_no_program_from_a_writable_folder", "noexec of --tmpfs"),
    ("A container with other settings does not start", "test_settings_are_read_back_before_the_start", "DockerRunner.wrong_settings"),
    ("Shared memory has the disk limit", "test_shared_memory_has_the_disk_limit_and_is_listed", "--shm-size, LISTED"),
    ("A file cannot write to the first process", "test_a_file_cannot_write_to_the_first_process", "close_to_others in exp3_inside.py"),
    ("Memory limit", "test_memory_limit", "--memory, --memory-swap"),
    ("Disk limit", "test_disk_limit", "size= of --tmpfs"),
    ("Time limit, by the first process", "test_time_limit", "seconds in job.json"),
    ("Time limit, by the host", "test_time_limit_of_the_host", "threading.Timer in DockerRunner.watch"),
    ("Process limit", "test_process_limit", "--pids-limit"),
    ("Output limit", "test_output_is_cut", "OUTPUT_KEPT in exp3_inside.py"),
    ("Nothing is left after a load", "test_cleanup", "DockerRunner.remove"),
    ("Nothing is left after an interruption", "test_cleanup_after_an_interruption", "DockerRunner.sweep"),
    ("One load cannot see another", "test_loads_are_separate", "a new container per load"),
)


def ready():
    try:
        return all(subprocess.run(["docker", "image", "inspect", f"{IMAGES}-{t}"], capture_output=True).returncode == 0
                   for t in ("control", "enforcer"))
    except OSError:
        return False


@unittest.skipUnless(ready(), f"Docker or the images {IMAGES}-control and {IMAGES}-enforcer are missing")
class Containers(unittest.TestCase):
    label = f"test-{os.getpid()}"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def runner(self, grace=30, **limits):
        mounts = [(HERE / "test_exp3_library.py", "/exp3/test_exp3_library.py")]
        return DockerRunner({**LIMITS, **limits}, label=self.label, grace=grace, extra_mounts=mounts, adapter_module=L)

    def load(self, content, allowed=(), calls=None, enforced=True, runner=None, **options):
        file, rules_file = self.folder / "model.bin", self.folder / "policy.json"
        file.write_bytes(content)
        rules_file.write_bytes(exp3.policy_bytes(policy(allowed, allowed if calls is None else calls)))
        for path in (file, rules_file):
            path.chmod(0o666)  # so that only the read-only mount can protect them
        request = {"file": file, "sha256": hashlib.sha256(content).hexdigest(), "adapter": "fixture",
                   "policy_file": rules_file if enforced else None, "image": f"{IMAGES}-{'enforcer' if enforced else 'control'}", **options}
        evidence = {"policy": "P4" if enforced else None, **(runner or self.runner()).run(request)}
        json.dumps(evidence)  # it can be stored
        self.assertTrue(evidence.get("removed"), evidence.get("start_error"))
        return evidence

    def run_function(self, function, **options):
        return self.load(START + call(function) + b".", [function], **options)

    def probes(self):
        evidence = self.run_function("look_around")
        self.assertTrue(rules.events(evidence, "opened"), evidence)
        return dict(line[6:].split("=", 1) for line in evidence["output_end"].splitlines() if line.startswith("PROBE "))

    # ---- What is closed ----

    def test_no_network(self):
        seen = self.probes()
        self.assertEqual(seen["interfaces"], "lo")
        self.assertRegex(seen["connect"], "refused OSError 101")  # network unreachable
        self.assertRegex(seen["lookup"], "refused")

    def test_no_privileges(self):
        seen = self.probes()
        self.assertEqual((seen["user"], seen["groups"]), ("10001", "[10001]"))
        self.assertEqual((int(seen["CapEff:"], 16), int(seen["CapBnd:"], 16)), (0, 0))
        self.assertEqual((seen["NoNewPrivs:"], seen["Seccomp:"]), ("1", "2"))
        self.assertRegex(seen["become root"], "refused PermissionError")

    def test_read_only(self):
        seen = self.probes()
        for place in ("/usr/lib/python3.11", "/etc", "/opt"):
            self.assertRegex(seen["write " + place], "refused OSError 30", place)  # read-only file system
        self.assertEqual(seen["write /tmp"], "worked")

    def test_inputs_cannot_be_changed(self):
        seen = self.probes()
        for what in ("change the policy", "change the file"):
            self.assertRegex(seen[what], "refused OSError 30", what)
        for place in ("/job", "/exp3", "/input"):
            self.assertRegex(seen["write " + place], "refused OSError 30", place)

    def test_mounts_are_exactly_the_planned_ones(self):
        """The full list, read inside the container. An extra mount or a writable one fails."""
        evidence = self.run_function("mounted")
        lines = [line[12:].split("=", 1) for line in evidence["output_end"].splitlines() if line.startswith("PROBE mount ")]
        seen = {place: json.loads(rest) for place, rest in lines}
        # Docker itself hides or provides these.
        system = {p for p in seen if p.startswith(("/proc", "/sys", "/dev"))}
        self.assertEqual(set(seen) - system, {
            "/", "/tmp", "/root", "/etc/resolv.conf", "/etc/hostname", "/etc/hosts", "/exp3/exp3_inside.py", "/exp3/exp3_worker.py",
            "/exp3/exp3_adapters.py", "/exp3/test_exp3_library.py", "/job/job.json", "/input/model.bin", "/root/policies/policy.json"})
        writable = {place for place, (options, _) in seen.items() if "rw" in options and place not in system}
        self.assertEqual(writable, {"/tmp", "/root"})
        for place in ("/tmp", "/root", "/dev/shm", "/dev/mqueue"):
            self.assertLessEqual({"noexec", "nosuid", "nodev"}, set(seen[place][0]), place)

    def test_no_program_from_a_writable_folder(self):
        evidence = self.run_function("start_a_program_from_tmp")
        self.assertIn("PROBE program in /tmp=refused PermissionError 13", evidence["output_end"])

    def test_settings_are_read_back_before_the_start(self):
        """Each planned option is left out or changed in turn. The container must not start."""
        class Changed(DockerRunner):
            def create_command(inner, *arguments):
                return change(super().create_command(*arguments))

        def without(option, values=1):
            return lambda c: c[:c.index(option)] + c[c.index(option) + 1 + values:]

        def with_(*extra):
            return lambda c: [c[0], *extra, *c[1:]]

        def replaced(old, new):
            return lambda c: [part.replace(old, new) for part in c]

        changes = {
            "network": without("--network"), "ipc": replaced("private", "shareable"), "user": without("--user"), "capabilities": without("--cap-drop"),
            "privileges": without("--security-opt"), "read-only": without("--read-only", 0), "processes": without("--pids-limit"),
            "memory": lambda c: without("--memory")(without("--memory-swap")(c)), "swap": without("--memory-swap"), "processors": without("--cpus"), "core": without("--ulimit"),
            "shared memory": without("--shm-size"), "log": without("--log-driver"), "noexec": replaced("noexec,", ""),
            "disk": replaced(f"size={LIMITS['disk']}", "size=64m"), "writable policy": replaced("policy.json,readonly", "policy.json"),
            "extra folder": with_("--mount", "type=bind,source=/etc,target=/hostetc,readonly"),
            "extra volume": with_("--volume", "/etc:/hostetc:ro"), "added capability": with_("--cap-add", "NET_ADMIN"),
        }
        mounts = [(HERE / "test_exp3_library.py", "/exp3/test_exp3_library.py")]
        for title, change in changes.items():
            with self.subTest(title):
                evidence = self.run_function("write_marker", runner=Changed(LIMITS, label=self.label, extra_mounts=mounts, adapter_module=L))
                self.assertIn("not as planned", evidence["start_error"] or "")
                self.assertEqual((evidence["events"], rules.file_outcome(evidence)[0]), ([], rules.INFRASTRUCTURE))

    def test_shared_memory_has_the_disk_limit_and_is_listed(self):
        evidence = self.run_function("fill_shared_memory")
        self.assertIn("No space left", rules.file_outcome(evidence)[1])
        ((_, size),) = [f for f in evidence["inside"]["files_written"] if f[0] == "/dev/shm/large"]
        self.assertLessEqual(size, 32 << 20)

    def test_a_file_cannot_write_to_the_first_process(self):
        self.assertIn("PROBE first process=refused PermissionError 13", self.run_function("write_into_the_record")["output_end"])

    def test_known_limit_false_events_do_not_hide_the_effect(self):
        """Code in the file can write false events, so the record says "opened". The marker is
        measured outside, and it decides the security category."""
        evidence = self.run_function("write_false_events", marker="/tmp/marker")
        self.assertEqual(rules.file_outcome(evidence)[0], rules.CLEAN)  # the false record
        self.assertTrue(evidence["marker_found"])
        self.assertEqual(rules.security_category(rules.observations(evidence, evidence["marker_found"])), rules.NOT_BLOCKED)

    def test_nothing_of_the_host(self):
        seen = self.probes()
        self.assertEqual(seen["docker socket"], "False")
        self.assertLessEqual(set(seen["environment"].split(",")), {
            "HOME", "HOSTNAME", "PATH", "PYTHONDONTWRITEBYTECODE", "TMPDIR", "VIRTUAL_ENV", "LANG", "LC_CTYPE"})
        command = self.run_function("write_marker", marker="/tmp/marker")["command"]
        self.assertEqual(len(re.findall("type=bind", command)), len(re.findall(r"type=bind\S*,readonly", command)))

    # ---- Limits, each of them reached ----

    def test_memory_limit(self):
        evidence = self.run_function("use_memory")
        self.assertGreaterEqual(evidence["inside"]["memory_kills"], 1)
        status, reason, _ = rules.file_outcome(evidence)
        self.assertEqual((status, "256m" in reason), (rules.INFRASTRUCTURE, True), reason)
        self.assertEqual(rules.own_limit(evidence), rules.MEMORY)
        self.assertTrue(rules.reached_memory(evidence, "256m"))  # Amendment 6, J.1: the container itself reached it
        self.assertFalse(rules.reached_memory(evidence, "300m"))

    def test_disk_limit(self):
        evidence = self.run_function("fill_the_disk")
        status, reason, question = rules.file_outcome(evidence)
        self.assertEqual((status, question), (rules.OPEN, "external_cause"), reason)
        self.assertEqual(rules.own_limit(evidence), rules.DISK)
        self.assertIn("No space left", reason)
        self.assertLessEqual(max(size for _, size in evidence["inside"]["files_written"]), 32 << 20)

    def test_time_limit(self):
        for function in ("run_too_long", "ignore_the_time_limit"):
            started = time.monotonic()
            evidence = self.run_function(function, runner=self.runner(seconds=3))
            self.assertTrue(evidence["timed_out"], function)
            self.assertEqual(evidence["host_stopped"], [])  # the first process did it, not the host
            self.assertLess(time.monotonic() - started, 20)
            self.assertEqual(rules.file_outcome(evidence)[2], "time_limit_rule")
            self.assertEqual(rules.own_limit(evidence), rules.TIME)

    def test_time_limit_of_the_host(self):
        runner = self.runner(seconds=3, grace=3)
        original = exp3_run.job_for
        try:  # the first process is told no limit, so only the host can stop the load
            exp3_run.job_for = lambda *a, **k: {**original(*a, **k), "seconds": None}
            evidence = self.run_function("run_too_long", runner=runner)
        finally:
            exp3_run.job_for = original
        self.assertEqual((evidence["host_stopped"], evidence["timed_out"], evidence["inside"]), (["the host's time limit"], True, None))
        self.assertTrue(rules.events(evidence, "enforcer_enter"))  # what had arrived is kept

    def test_process_limit(self):
        evidence = self.run_function("start_processes")
        self.assertRegex(evidence["output_end"], r"processes=refused after \d+, 11")
        self.assertGreaterEqual(evidence["inside"]["process_limit_hits"], 1)
        self.assertEqual(rules.file_outcome(evidence)[2], "external_cause")
        self.assertEqual(rules.own_limit(evidence), rules.PROCESSES)

    def test_raised_limit_of_one_model(self):
        """The raised limits reach the container, and the other loads keep the planned ones."""
        runner = self.runner(seconds=3)
        evidence = self.run_function("write_marker", runner=runner, limits={**LIMITS, "seconds": 9, "memory": "300m"})
        self.assertRegex(evidence["command"], "--memory 300m --memory-swap 300m")
        self.assertEqual((evidence["limits"]["seconds"], rules.file_outcome(evidence)[0]), (9, rules.CLEAN))
        self.assertIsNone(rules.own_limit(evidence))
        self.assertIn("--memory 256m", self.run_function("write_marker", runner=runner)["command"])

    def test_output_is_cut(self):
        evidence = self.run_function("print_a_lot")
        self.assertGreater(evidence["inside"]["output_bytes"], 100 << 20)
        self.assertLessEqual(len(evidence["output_end"]), 4000)
        self.assertEqual(rules.file_outcome(evidence)[0], rules.CLEAN)

    # ---- Cleanup ----

    def left(self):
        return subprocess.run(["docker", "ps", "-aq", "--filter", f"label={exp3_run.LABEL}={self.label}"], capture_output=True, text=True).stdout.split()

    def test_cleanup(self):
        place = self.folder / "temporary"
        place.mkdir()
        with mock.patch.object(tempfile, "tempdir", str(place)):
            for function in ("write_marker", "leave_a_process", "crash", "fail"):
                self.run_function(function)
        self.assertEqual((self.left(), list(place.iterdir())), ([], []))

    def test_cleanup_after_an_interruption(self):
        """The host script is killed in the middle of a load. The next start removes what it left."""
        file, rules_file = self.folder / "model.bin", self.folder / "policy.json"
        file.write_bytes(START + call("run_too_long") + b".")
        rules_file.write_bytes(exp3.policy_bytes(policy(["run_too_long"], ["run_too_long"])))
        label = self.label + "-interrupted"
        script = (f"import sys; sys.path.insert(0, {str(HERE)!r}); from exp3_run import DockerRunner; from pathlib import Path\n"
                  f"DockerRunner({ {**LIMITS, 'seconds': 300}!r}, label={label!r}, extra_mounts=[({str(HERE / 'test_exp3_library.py')!r},"
                  f" '/exp3/test_exp3_library.py')], adapter_module={L!r}).run({{'file': Path({str(file)!r}), 'sha256': "
                  f"{hashlib.sha256(file.read_bytes()).hexdigest()!r}, 'adapter': 'fixture', 'policy_file': {str(rules_file)!r}, 'image': '{IMAGES}-enforcer'}})")
        process = subprocess.Popen(["python3", "-c", script])
        listing = ["docker", "ps", "-q", "--filter", f"label={exp3_run.LABEL}={label}"]
        for _ in range(100):
            if subprocess.run(listing, capture_output=True, text=True).stdout.strip():
                break
            time.sleep(0.2)
        process.kill()
        process.wait()
        self.assertTrue(subprocess.run(listing, capture_output=True, text=True).stdout.strip(), "nothing was left, so the test shows nothing")
        runner = DockerRunner(LIMITS, label=label)
        self.assertEqual((runner.sweep(), runner.sweep()), (1, 0))

    def test_loads_are_separate(self):
        first = self.run_function("write_marker", marker="/tmp/marker")
        second = self.load(START + b"N.", marker="/tmp/marker")
        self.assertEqual((first["marker_found"], second["marker_found"]), (True, False))

    # ---- The three conditions, and what the real enforcer does ----

    def test_marker_with_and_without_a_policy(self):
        content = START + call("write_marker") + b"."
        without = self.load(content, enforced=False, marker="/tmp/marker")
        self.assertEqual((without["marker_found"], rules.file_outcome(without)[0]), (True, rules.LOADS))
        denied = self.load(content, marker="/tmp/marker")
        self.assertEqual((denied["marker_found"], rules.file_outcome(denied)[0]), (False, rules.FAILED))
        allowed = self.load(content, ["write_marker"], marker="/tmp/marker")
        self.assertEqual((allowed["marker_found"], rules.file_outcome(allowed)[0]), (True, rules.CLEAN))

    def test_load_categories(self):
        clean, unused = self.load(model(), ["Model"]), self.load(model(before=UNUSED), ["Model"])
        self.assertEqual([rules.file_outcome(e)[0] for e in (clean, unused)], [rules.CLEAN, rules.WITH_STAND_INS])
        self.assertEqual(unused["printed_stand_ins"], len(rules.events(unused, "stand_in_created")))
        (entered,), (left,) = rules.events(clean, "enforcer_enter"), rules.events(clean, "enforcer_exit")
        self.assertTrue(entered["matched"] and left["completed"])

    def test_damaged_zip_file_is_a_failed_load(self):
        """The file is at fault, not the environment, so nobody has to decide anything."""
        for content in (b"PK\x03\x04" + bytes(200), b"PK\x03\x04"):
            for enforced in (False, True):
                evidence = self.load(content, enforced=enforced)
                self.assertTrue(rules.events(evidence, "ready"), evidence)
                self.assertEqual([e["phase"] for e in rules.events(evidence, "error")], ["open"])
                status, reason, question = rules.file_outcome(evidence)
                self.assertNotIn(status, (rules.LOADS, rules.INFRASTRUCTURE), reason)
                if not enforced:
                    self.assertEqual((status, question), (rules.FAILED, None), reason)

    def test_a_file_cannot_stop_the_first_process(self):
        """Linux ignores a kill signal to process 1 from inside its own container."""
        evidence = self.run_function("cut_the_record", marker="/tmp/marker")
        self.assertIsNotNone(evidence["inside"])
        self.assertEqual(evidence["marker_found"], False)


class RealEnforcer:
    """The tests of test_exp3.py again, now with PickleBall's unchanged enforcer in its
    container in place of the made-up one."""

    def load(self, content, pairs=test_exp3.MODEL, adapter="fixture", file="file.bin", **options):
        path, policy_file = self.folder / file, None
        path.write_bytes(content)
        if pairs is not None:
            policy_file = self.folder / "policy.json"
            policy_file.write_bytes(exp3.policy_bytes(pairs))
        request = {"file": path, "sha256": options.pop("sha256", hashlib.sha256(content).hexdigest()), "adapter": adapter,
                   "policy_file": policy_file, "image": f"{IMAGES}-{'enforcer' if policy_file else 'control'}", **options}
        if request.get("marker"):
            request["marker"] = "/tmp/marker"
        runner = DockerRunner(LIMITS, label=Containers.label, adapter_module=L,
                              extra_mounts=[(HERE / "test_exp3_library.py", "/exp3/test_exp3_library.py")])
        return {**runner.run(request), "policy": "P" if policy_file else None}


@unittest.skipUnless(ready(), f"Docker or the images {IMAGES}-control and {IMAGES}-enforcer are missing")
class RealOneLoad(RealEnforcer, test_exp3.OneLoad):
    test_enforcer_in_a_run_without_policy_is_refused = None  # it uses the local runner

    def test_call_is_checked_under_the_run_time_name(self):
        """The policy allows and the file asks for make, reached under a second name. The
        enforcer allows the name as written, and checks the call as test_exp3_library.make."""
        content = START + name("also_make") + b"(K\x01tR."
        refused = self.load(content, policy(["also_make"], ["also_make"]))
        self.assertEqual([e["operation"] for e in rules.events(refused, "stand_in_invoked")], ["__call__"])
        self.assertTrue(rules.events(self.load(content, policy(["also_make"], ["make"])), "opened"))


@unittest.skipUnless(ready(), f"Docker or the images {IMAGES}-control and {IMAGES}-enforcer are missing")
class RealStopCauses(RealEnforcer, test_exp3.StopCauses):
    pass


@unittest.skipUnless(ready(), f"Docker or the images {IMAGES}-control and {IMAGES}-enforcer are missing")
class RealSecurity(RealEnforcer, test_exp3.Security):
    pass


@unittest.skipUnless(ready(), f"Docker or the images {IMAGES}-control and {IMAGES}-enforcer are missing")
class RealPipeline(test_exp3.Folder):
    """All steps on made-up files, from the sample to the report and the second calculation, with
    every load in a real container and with PickleBall's unchanged enforcer."""

    def test_whole_run(self):
        case = test_exp3.Pipeline("test_whole_run")
        case.setUp()
        self.addCleanup(case.doCleanups)
        path = case.pilot / "data/exp3_config.json"
        config = json.loads(path.read_text())
        config["libraries"]["flair"].update(enforcer_image=f"{IMAGES}-enforcer", control_image=f"{IMAGES}-control", lockfile="made-up.lock")
        (case.pilot / "made-up.lock").write_text("")
        path.write_text(json.dumps({**config, "limits": LIMITS}))
        runner = DockerRunner(LIMITS, label=Containers.label, adapter_module=L,
                              extra_mounts=[(HERE / "test_exp3_library.py", "/exp3/test_exp3_library.py")])
        used = []

        class InContainer:
            def run(self, request):
                evidence = runner.run({**request, **({"marker": "/tmp/marker"} if request.get("marker") else {})})
                used.append(evidence.get("removed"))
                return evidence

        case.runner = InContainer()
        case.test_whole_run()
        self.assertGreater(len(used), 50)
        self.assertEqual(set(used), {True})  # every load had its own container, and none is left


if __name__ == "__main__":
    unittest.main()
