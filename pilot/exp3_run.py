"""Runs one file load in isolation and returns its evidence.

DockerRunner is the only runner for real files. LocalRunner starts plain processes
without isolation, so it exists for the made-up files of the tests only.

Each load gets a new container: no network, no privileges, an ordinary user, a read-only
file system, and nothing of the host is writable. The only writable places are small folders
in memory (/tmp, /root and /dev/shm, plus the kernel's message queues), which disappear with
the container. Before a container starts, its settings are read back from Docker and compared
with the plan. exp3_inside.py runs in it first
and starts the load as a second process.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
POLICY_IN_CONTAINER = "/root/policies/policy.json"
# Forces weights_only=True in every torch.load. Present in PyTorch 2.5.0 and 2.6.0.
NATIVE_ENVIRONMENT = {"TORCH_FORCE_WEIGHTS_ONLY_LOAD": "1"}
USER = "10001:10001"
WRITABLE = ("/tmp", "/root")  # /root because the enforcer writes /root/.loader_used
LISTED = (*WRITABLE, "/dev/shm", "/dev/mqueue")  # where files are listed after a load
UNITS = {"k": 1 << 10, "m": 1 << 20, "g": 1 << 30}
LIMITS = {
    "memory": r"[1-9]\d*[kmg]", "disk": r"[1-9]\d*[kmg]", "pids": r"[1-9]\d*",
    "cpus": r"[1-9]\d*(\.\d+)?|0\.\d*[1-9]\d*", "seconds": r"[1-9]\d*",
}
TMPFS = "rw,nosuid,nodev,noexec,mode=1777,size="
GRACE = 30  # seconds that the host waits longer than the time limit, before it stops the container
OUTPUT_LIMIT = 64 * 1024 * 1024
LABEL = "pickleball-exp3"
FOREIGN = "NOT USED: something else than exp3_inside.py wrote to the record. "
PASSED_ON = ("exit_code", "timed_out", "output_end", "printed_stand_ins", "marker_found")


def job_for(request, file, limits, extra=None):
    return {
        "file": file, "sha256": request["sha256"], "adapter": request["adapter"],
        "adapter_module": "exp3_adapters", "enforcer_module": "pickle",
        "enforcer": request["policy_file"] is not None, "native": request.get("native", False),
        "timing": request.get("timing", False), "packages": request.get("packages", []),
        "marker": request.get("marker"), "seconds": int(limits["seconds"]) if limits.get("seconds") else None,
        "writable": list(LISTED), **(extra or {}),
    }


def read_stream(stream, stop):
    """Collect the lines of exp3_inside.py: (events, report or None, other lines). stop()
    is called if there is far more output than that script can write. The report comes
    once and no other record follows it. Otherwise something else wrote to the record, and it is
    not used. A later line that is not JSON does not change that: it is only kept in the output."""
    events, report, others, size, reports = [], None, [], 0, 0
    for line in stream:
        size += len(line)
        if size > OUTPUT_LIMIT:
            stop("more output than allowed")
            break
        try:
            entry = json.loads(line)
            if reports:
                reports += 1  # a line after the report
            elif entry["kind"] == "event":
                events.append(entry["value"])
            elif entry["kind"] == "report":
                report, reports = entry, 1
        except (ValueError, KeyError, TypeError):
            others.append(line[:500].decode("utf-8", "replace"))
    if reports > 1:
        return [], None, FOREIGN + "".join(others)[-3000:]
    return events, report, "".join(others)[-4000:]


def evidence_from(events, report, others, limits):
    found = {name: report[name] if report else None for name in PASSED_ON}
    inside = {k: v for k, v in (report or {}).items() if k not in (*PASSED_ON, "kind")}
    return {"container": {}, "start_error": None, "limits": limits, "events": events, "inside": inside or None,
            **found, "output_end": found["output_end"] or others, "timed_out": bool(found["timed_out"])}


def raises(old, new):
    """True if new is a full set of limits in which nothing is lower than in old."""
    size = lambda name, value: int(value[:-1]) * UNITS[value[-1]] if name in ("memory", "disk") else float(value)
    return set(new) == set(old) and all(re.fullmatch(LIMITS[n], str(new[n])) and size(n, new[n]) >= size(n, old[n]) for n in LIMITS)


class LocalRunner:
    """No isolation. Only for files that the tests make themselves."""

    def __init__(self, adapter_module, enforcer_module, plain_module="pickle", extra_path=(), limits=None):
        self.adapter, self.enforcer, self.plain = adapter_module, enforcer_module, plain_module
        self.extra_path, self.limits = [str(p) for p in extra_path], limits or {}

    def run(self, request):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            work = folder / "work"
            (folder / "policies").mkdir()
            work.mkdir()
            enforced = request["policy_file"] is not None
            if enforced:
                shutil.copy(request["policy_file"], folder / "policies/policy.json")
            marker = work / "marker"
            limits = request.get("limits") or self.limits
            job = job_for(request, str(request["file"]), limits, {
                "adapter_module": self.adapter, "extra_path": self.extra_path, "writable": [str(work)],
                "enforcer_module": self.enforcer if enforced else self.plain,
                "marker": str(marker) if request.get("marker") else None,
            })
            (folder / "job.json").write_text(json.dumps(job))
            environment = {
                "PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1",
                "EXP3_TEST_POLICIES": str(folder / "policies"), "EXP3_TEST_MARKER": str(marker),
            }
            done = subprocess.run([sys.executable, "-I", "-B", str(HERE / "exp3_inside.py"), str(folder / "job.json")],
                                  capture_output=True, cwd=work, env=environment)
            found = evidence_from(*read_stream(done.stdout.splitlines(True), lambda why: None), limits)
            return {"runner": "local test process, NOT isolated", "command": "exp3_inside.py job.json", **found,
                    "output_end": found["output_end"] or done.stderr.decode("utf-8", "replace")[-4000:]}


class DockerRunner:
    def __init__(self, limits, inputs=None, label="load", grace=GRACE, extra_mounts=(), adapter_module="exp3_adapters"):
        """extra_mounts and adapter_module are for the harmless test files only."""
        missing = set(LIMITS) - set(limits)
        if missing:
            raise ValueError(f"resource limits not set: {', '.join(sorted(missing))}")
        for name, form in LIMITS.items():
            if not re.fullmatch(form, str(limits[name])):
                raise ValueError(f"the limit {name} cannot be {limits[name]!r}")
        self.limits, self.inputs, self.label, self.grace = limits, inputs, label, grace
        self.extra_mounts, self.adapter_module = list(extra_mounts), adapter_module

    def docker(self, *arguments, seconds=300):
        try:
            return subprocess.run(["docker", *arguments], capture_output=True, text=True, errors="replace", timeout=seconds)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(arguments, 124, "", f"docker {arguments[0]} did not answer in {seconds} s")

    def sweep(self):
        """Remove containers that an interrupted run left behind. Returns how many."""
        found = self.docker("ps", "--all", "--quiet", "--filter", f"label={LABEL}={self.label}").stdout.split()
        for name in found:
            self.docker("rm", "--force", "--volumes", name)
        return len(found)

    def mounts(self, request, job_file):
        """Every file and folder of the host that the container sees, all read-only."""
        mounts = [(HERE / name, f"/exp3/{name}") for name in ("exp3_inside.py", "exp3_worker.py", "exp3_adapters.py")]
        mounts += [(job_file, "/job/job.json"), (request["file"], "/input/" + Path(request["file"]).name), *self.extra_mounts]
        if self.inputs:
            mounts.append((self.inputs, "/exp3/inputs"))
        if request["policy_file"] is not None:
            mounts.append((request["policy_file"], POLICY_IN_CONTAINER))
        return [(str(Path(source).resolve()), str(target)) for source, target in mounts]

    def wrong_settings(self, name, mounts):
        """What Docker reports about the created container, against the plan. Empty if equal."""
        seen = self.docker("inspect", name, "--format", '{"host":{{json .HostConfig}},"config":{{json .Config}}}')
        if seen.returncode:
            return ["docker inspect failed: " + seen.stderr.strip()[-500:]]
        seen = json.loads(seen.stdout)
        host, size = seen["host"], lambda text: int(text[:-1]) * UNITS[text[-1]]
        memory, disk = size(self.limits["memory"]), size(self.limits["disk"])
        planned = {
            "NetworkMode": "none", "IpcMode": "private", "PidMode": "", "Privileged": False, "ReadonlyRootfs": True, "CapAdd": None,
            "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges"], "Devices": [], "Binds": None, "VolumesFrom": None,
            "Memory": memory, "MemorySwap": memory, "NanoCpus": round(float(self.limits["cpus"]) * 1e9),
            "PidsLimit": int(self.limits["pids"]), "ShmSize": disk, "Ulimits": [{"Name": "core", "Hard": 0, "Soft": 0}],
            "LogConfig": {"Type": "none", "Config": {}},
            "Tmpfs": {folder: TMPFS + self.limits["disk"] for folder in WRITABLE},
        }
        wrong = [f"{key} is {host.get(key)!r}, planned {value!r}" for key, value in planned.items() if (host.get(key) or None) != (value or None)]
        found = sorted((m["Type"], m["Source"], m["Target"], m.get("ReadOnly", False)) for m in host.get("Mounts") or [])
        if found != sorted(("bind", source, target, True) for source, target in mounts):
            wrong.append(f"the mounts are {found}")
        if seen["config"]["User"] != USER:
            wrong.append(f"the user is {seen['config']['User']!r}")
        return wrong

    def create_command(self, request, job_file, image):
        limits = self.limits
        command = [
            "create", "--pull", "never", "--network", "none", "--ipc", "private", "--user", USER,
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
            "--pids-limit", str(limits["pids"]), "--memory", str(limits["memory"]),
            "--memory-swap", str(limits["memory"]), "--cpus", str(limits["cpus"]), "--ulimit", "core=0",
            "--shm-size", str(limits["disk"]), "--log-driver", "none", "--label", f"{LABEL}={self.label}",
            "--workdir", "/tmp", "--env", "HOME=/root", "--env", "TMPDIR=/tmp", "--env", "PYTHONDONTWRITEBYTECODE=1",
        ]
        for folder in WRITABLE:
            command += ["--tmpfs", f"{folder}:{TMPFS}{limits['disk']}"]
        if request.get("native"):
            for name, value in NATIVE_ENVIRONMENT.items():
                command += ["--env", f"{name}={value}"]
        for source, target in self.mounts(request, job_file):
            if "," in source or "," in target:
                raise ValueError(f"a comma in a path cannot be mounted safely: {source}")
            command += ["--mount", f"type=bind,source={source},target={target},readonly"]
        return command + ["--entrypoint", "python3", image, "-I", "-B", "/exp3/exp3_inside.py", "/job/job.json"]

    def watch(self, name):
        """Start the container and collect its record. The host stops it if it runs too long."""
        reasons = []

        def stop(why):
            reasons.append(why)
            self.docker("kill", name)

        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(["docker", "start", "--attach", name], stdout=subprocess.PIPE, stderr=errors)
            timer = threading.Timer(int(self.limits["seconds"]) + self.grace, stop, ["the host's time limit"])
            timer.start()
            try:
                found = read_stream(process.stdout, stop)
                process.stdout.close()
                process.wait(timeout=120)
            finally:
                timer.cancel()
                if process.poll() is None:
                    process.kill()
            errors.seek(0)
            return found, reasons, errors.read(4000).decode("utf-8", "replace")

    def run(self, request):
        """request["limits"], if given, holds the raised limits of this one model."""
        if request.get("limits"):
            other = type(self)(request["limits"], self.inputs, self.label, self.grace, self.extra_mounts, self.adapter_module)
            return other.run({**request, "limits": None})
        with tempfile.TemporaryDirectory() as folder:
            job_file = Path(folder) / "job.json"
            extra = {"adapter_module": self.adapter_module}
            job_file.write_text(json.dumps(job_for(request, "/input/" + Path(request["file"]).name, self.limits, extra)))
            job_file.chmod(0o644)
            evidence = {"runner": "docker", "command": None, **evidence_from([], None, "", self.limits)}
            if self.inputs:  # section 8: the same inference check for every policy
                evidence["inference_inputs"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(self.inputs).iterdir()) if p.is_file()}
            image = self.docker("image", "inspect", request["image"], "--format", '{"id":{{json .Id}},"digests":{{json .RepoDigests}}}')
            if image.returncode:
                return {**evidence, "start_error": "the image is not on this machine: " + image.stderr.strip()[-2000:]}
            evidence["image"] = json.loads(image.stdout)
            # The exact image that was inspected, so a name that moves in between has no effect.
            command = self.create_command(request, job_file, evidence["image"]["id"])
            evidence["command"] = "docker " + " ".join(command)
            made = self.docker(*command)
            if made.returncode:
                return {**evidence, "start_error": made.stderr.strip()[-2000:] or "docker create failed"}
            name = made.stdout.strip().splitlines()[-1]
            try:
                wrong = self.wrong_settings(name, self.mounts(request, job_file))
                if wrong:
                    evidence["start_error"] = "not started, the container is not as planned: " + "; ".join(wrong)
                    return evidence
                found, reasons, errors = self.watch(name)
                evidence.update(evidence_from(*found, self.limits))
                evidence["host_stopped"] = reasons
                evidence["timed_out"] = evidence["timed_out"] or "the host's time limit" in reasons
                state = self.docker("inspect", name, "--format", "{{json .State}}")
                if state.returncode:
                    evidence["start_error"] = "docker inspect failed: " + state.stderr.strip()[-2000:]
                    return evidence
                state = json.loads(state.stdout)
                evidence["container"] = {k: state.get(k) for k in ("Status", "OOMKilled", "ExitCode", "Error", "StartedAt", "FinishedAt")}
                if state.get("Error"):
                    evidence["start_error"] = state["Error"]
                elif evidence["inside"] is None and not evidence["events"]:
                    evidence["output_end"] = evidence["output_end"] or errors
            finally:
                evidence["removed"] = self.remove(name)
            return evidence

    def remove(self, name):
        """True only if Docker confirms that the container is gone."""
        for _ in range(3):
            self.docker("rm", "--force", "--volumes", name)
            left = self.docker("ps", "--all", "--quiet", "--no-trunc", "--filter", f"id={name}")
            if left.returncode == 0 and not left.stdout.strip():
                return True
            time.sleep(1)
        return False
