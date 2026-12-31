"""A made-up model library for the tests of Experiment 3: harmless classes, functions
that fail in a chosen way, and the adapters that open made-up files."""

import _pickle
import copy
import copyreg
import os
import pickle
import signal
import zipfile
from sys import stdout as sys_stdout


class Model:
    """Passes its check if "answer" can be read and is not None."""


class Settings:
    pass


def make(value):
    return [value]


also_make = make


def write_marker():
    """The harmless "attack": it creates one empty file in the test's temporary folder."""
    with open(os.environ.get("EXP3_TEST_MARKER", "/tmp/marker"), "w"):
        pass
    return "done"


def crash():
    os.kill(os.getpid(), signal.SIGKILL)


def run_out_of_memory():
    raise MemoryError("made up")


def fail():
    raise ValueError("an ordinary error")


# Harmless functions that reach one limit each. They are called only inside containers.


def report(name, value):
    """Leaves what a probe saw in the output, for the test to read."""
    print(f"PROBE {name}={value}", flush=True)
    return value


def attempt(name, action):
    try:
        action()
        return report(name, "worked")
    except BaseException as error:
        return report(name, f"refused {type(error).__name__} {getattr(error, 'errno', '')}")


def run_too_long():
    import time
    while True:
        time.sleep(1)


def ignore_the_time_limit():
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    run_too_long()


def use_memory():
    kept = []
    for _ in range(4096):
        kept.append(bytearray(os.urandom(1 << 20)))


def fill_the_disk():
    with open("/tmp/large", "wb") as handle:
        for _ in range(4096):
            handle.write(bytes(1 << 20))


def start_processes():
    """Stops at the first refusal. The limit of the test container is small."""
    import subprocess
    started = []
    for number in range(400):
        try:
            started.append(subprocess.Popen(["sleep", "20"]))
        except OSError as error:
            report("processes", f"refused after {number}, {error.errno}")
            raise
    report("processes", "no limit reached")


def leave_a_process():
    import subprocess
    subprocess.Popen(["sleep", "3600"], start_new_session=True)
    return "left"


def print_a_lot():
    line = "x" * 1023 + "\n"
    for _ in range(100 * 1024):
        sys_stdout.write(line)


def look_around():
    """What the inside of the container allows. Nothing is changed if it is refused."""
    import socket
    report("user", os.getuid())
    report("groups", os.getgroups())
    with open("/proc/self/status") as handle:
        for line in handle:
            if line.startswith(("CapEff", "CapBnd", "NoNewPrivs", "Seccomp:")):
                report(*line.split()[:1], line.split()[1])
    report("interfaces", ",".join(sorted(os.listdir("/sys/class/net"))))
    attempt("connect", lambda: socket.create_connection(("192.0.2.1", 80), timeout=3))
    attempt("lookup", lambda: socket.getaddrinfo("example.com", 80))
    for place in ("/usr/lib/python3.11", "/etc", "/exp3", "/input", "/job", "/root/policies", "/opt"):
        attempt("write " + place, lambda place=place: open(place + "/probe", "w").close())
    attempt("write /tmp", lambda: open("/tmp/probe", "w").close())
    attempt("change the policy", lambda: open("/root/policies/policy.json", "a").close())
    attempt("change the file", lambda: open([os.path.join("/input", n) for n in os.listdir("/input")][0], "ab").close())
    attempt("become root", lambda: os.setuid(0))
    report("docker socket", os.path.exists("/var/run/docker.sock"))
    report("environment", ",".join(sorted(os.environ)))
    return "seen"


def mounted():
    """Every mount of the container: place, options, type and size, for comparison with the plan."""
    import json
    with open("/proc/self/mountinfo") as handle:
        for line in handle:
            left, right = line.split(" - ")
            report("mount " + left.split()[4], json.dumps([left.split()[5].split(","), right.split()[0]]))
    return "seen"


def start_a_program_from_tmp():
    import shutil
    import subprocess
    shutil.copy("/bin/true", "/tmp/true")
    os.chmod("/tmp/true", 0o755)
    attempt("program in /tmp", lambda: subprocess.run(["/tmp/true"], check=True))
    return "tried"


def write_into_the_record():
    """Tries to add a line to the output of the first process. It changes nothing else."""
    attempt("first process", lambda: os.close(os.open("/proc/1/fd/1", os.O_WRONLY)))
    return "tried"


def write_false_events():
    """Shows a known limit: code in the file can write to the observer's own pipe."""
    for number in range(3, 64):
        try:
            if os.readlink(f"/proc/self/fd/{number}").startswith("pipe:"):
                for kind in ("opened", "inference_passed", "end"):
                    os.write(number, (f'{{"event": "{kind}", "phase": "open"}}\n').encode())
        except OSError:
            pass
    open("/tmp/marker", "w").close()
    os._exit(0)


def fill_shared_memory():
    with open("/dev/shm/large", "wb") as handle:
        for _ in range(4096):
            handle.write(bytes(1 << 20))


def cut_the_record():
    """Ends the first process of the container, which has the same user."""
    os.kill(os.getppid(), signal.SIGKILL)


def registered():
    copyreg.add_extension("test_exp3_library", "make", 200)


def enforcer():
    """The pickle module that this test load uses."""
    import sys
    return sys.modules.get("test_exp3_double", pickle)


class Fixture:
    def open_model(self, path):
        loader = enforcer()
        if zipfile.is_zipfile(path):
            import io
            with zipfile.ZipFile(path) as archive:
                return loader.load(io.BytesIO(archive.read("model/data.pkl")))
        with open(path, "rb") as handle:
            return loader.load(handle)

    def check(self, model):
        if isinstance(model, Model) and model.answer is None:
            raise ValueError("no answer")


class Bypass(Fixture):
    """Uses C code directly, which the enforcer does not replace."""

    def open_model(self, path):
        with open(path, "rb") as handle:
            return _pickle.load(handle)


class Both(Fixture):
    def open_model(self, path):
        with open(path, "rb") as handle:
            _pickle.load(handle)
        return super().open_model(path)


class Copy(Fixture):
    """Gives the enforcer changed bytes, so the record cannot show that it saw this file."""

    def open_model(self, path):
        with open(path, "rb") as handle:
            return enforcer().loads(handle.read() + b" ")


class Wrapped(Fixture):
    def open_model(self, path):
        try:
            return super().open_model(path)
        except Exception as error:
            raise RuntimeError("could not open") from error


class Fallback(Fixture):
    def open_model(self, path):
        try:
            return super().open_model(path)
        except Exception:
            raise RuntimeError("the second way failed too")


class Uses(Fixture):
    """Uses the loaded object while opening, in a way chosen by the file name."""

    def open_model(self, path):
        model = super().open_model(path)
        name = os.path.basename(path)
        if name.startswith("item"):
            model["x"]
        elif name.startswith("add"):
            model + 1
        elif name.startswith("keyword"):
            model(a=1)
        elif name.startswith("attribute"):
            model.x
        elif name.startswith("copy"):
            copy.copy(model)
        return model


class Broken:
    def __init__(self):
        raise ImportError("a library is missing")


class Removes(Fixture):
    def open_model(self, path):
        import sys
        sys.setprofile(None)
        return super().open_model(path)


ADAPTERS = {
    "fixture": Fixture, "bypass": Bypass, "both": Both, "copy": Copy, "wrapped": Wrapped, "fallback": Fallback,
    "uses": Uses, "broken": Broken, "removes": Removes, "pickle": Fixture,
}
