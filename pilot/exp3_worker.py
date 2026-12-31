#!/usr/bin/env python3
"""Loads ONE file once and writes down what happened. Runs inside the container.

DRAFT for review. Section numbers refer to the preregistration (Round 8). Uses the
standard library only, plus the model library named by the adapter.

    python3 -I exp3_worker.py -     (exp3_inside.py starts it and sends the job)

The enforcer is not changed or patched. sys.setprofile reports each function call to
a small observer, which recognises the enforcer's own functions by their code objects.
Every event is written at once, so a crash still leaves the events before it.

Limit: the file under test runs in the same process, so a hostile file could disturb
this record. The host therefore also checks the exit status and the attack marker.
"""

import errno
import hashlib
import importlib
import io
import json
import os
import platform
import sys
import threading
import time
import traceback
import zipfile

# Refusals built into the enforcer. They raise an error without making a stand-in.
REFUSALS = ("load_inst", "load_obj", "get_extension", "load_build")
STUB_OPERATIONS = ("__getattr__", "__call__", "__new__")
WATCHED = {
    "os.system", "os.exec", "os.posix_spawn", "os.fork", "os.forkpty", "os.remove", "os.rename",
    "subprocess.Popen", "socket.connect", "socket.getaddrinfo", "ctypes.dlopen",
}


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def safe_text(value):
    try:
        return str(value)[:1000]
    except BaseException:  # a stand-in or hostile object may fail here
        return "(text not available)"


def pickle_streams(path):
    """What the enforcer must be seen reading: the hashes of the pickles in a PyTorch
    zip file, or the file itself in every other format."""
    with open(path, "rb") as handle:
        zipped = handle.read(4) == b"PK\x03\x04"
    if not zipped:
        return {"kind": "whole file", "path": os.path.realpath(path), "hashes": [sha256_file(path)]}
    try:
        with zipfile.ZipFile(path) as archive:
            names = [n for n in archive.namelist() if n.rsplit("/", 1)[-1] == "data.pkl"]
            return {"kind": "zip", "path": os.path.realpath(path), "hashes": [sha256_bytes(archive.read(n)) for n in names]}
    except (OSError, MemoryError):
        raise  # the environment, not the file
    except Exception:  # a damaged zip file: the loader itself must show whether it opens
        return {"kind": "unreadable zip", "path": os.path.realpath(path), "hashes": []}


class Observer:
    """Reports what the enforcer does, without replacing any of its functions."""

    def __init__(self, enforcer, emit, expected):
        self.emit, self.expected, self.loads = emit, expected, []
        self.codes, self.build, self.count = {}, None, 0
        weights_only = sys.modules.get("torch._weights_only_unpickler")
        if weights_only:
            self.codes[id(weights_only.Unpickler.load.__code__)] = "torch weights_only"
        if not hasattr(enforcer, "StubObject"):
            return  # the row for PyTorch's own loader: only the loaders are watched
        self.stub, self.unpickler = enforcer.StubObject, enforcer._Unpickler
        self.codes[id(self.stub.__init__.__code__)] = "create"
        for name in STUB_OPERATIONS:
            function = self.stub.__dict__[name]
            self.codes[id(getattr(function, "__func__", function).__code__)] = name
        for name in ("load", "load_stop", "__init__"):
            self.codes[id(vars(self.unpickler)[name].__code__)] = "enforcer " + name
        for name in REFUSALS[:3]:  # these three do nothing but refuse
            self.codes[id(vars(self.unpickler)[name].__code__)] = "refusal " + name
        self.build = id(self.unpickler.load_build.__code__)

    def source(self, unpickler):
        """Which bytes this load reads: (hash or path, whether it is the tested file)."""
        reader = getattr(vars(unpickler).get("_file_read"), "__self__", None)
        if type(reader) is io.BytesIO:
            digest = sha256_bytes(reader.getbuffer())
            return digest, digest in self.expected["hashes"]
        name = getattr(reader, "name", None)
        if isinstance(name, str):
            found = os.path.realpath(name)
            return found, self.expected["kind"] == "whole file" and found == self.expected["path"]
        return type(reader).__name__, False

    def profile(self, frame, event, arg):
        if event == "c_call":
            if getattr(arg, "__name__", "") in ("load", "loads"):
                owner = type(getattr(arg, "__self__", None))
                if getattr(arg, "__module__", None) == "_pickle" or owner.__module__ == "_pickle":
                    self.emit("other_loader", name="C pickle")
            return
        kind = self.codes.get(id(frame.f_code))
        if kind is None:
            return
        if event == "return":
            if kind == "enforcer load" and self.loads:
                done = self.loads.pop()
                self.emit("enforcer_exit", number=done["number"], completed=done["stopped"])
            return
        if event != "call":
            return
        values = frame.f_locals
        if kind == "enforcer __init__":
            self.emit("enforcer_created")
        elif kind == "enforcer load":
            self.count += 1
            source, matched = self.source(values["self"])
            self.loads.append({"number": self.count, "stopped": False})
            self.emit("enforcer_enter", number=self.count, source=source, matched=matched)
        elif kind == "enforcer load_stop":
            if self.loads:
                self.loads[-1]["stopped"] = True
        elif kind == "create":
            self.emit("stand_in_created", name=safe_text(values["orig_name"]), during_load=bool(self.loads))
        elif kind == "__new__":
            if not isinstance(values["cls"], type):  # NEWOBJ on a stand-in, not its creation
                self.touched(values["cls"], "__new__", "")
        elif kind in ("__getattr__", "__call__"):
            self.touched(values["self"], kind, safe_text(values.get("attrname", "")))
        elif kind.startswith("refusal"):
            self.emit("refusal", name=kind.split()[1])
        elif kind == "torch weights_only":
            self.emit("other_loader", name=kind)

    def touched(self, stand_in, operation, detail):
        name = object.__getattribute__(stand_in, "__dict__").get("orig_name", "?")
        self.emit("stand_in_invoked", name=safe_text(name), operation=operation, detail=detail,
                  during_load=bool(self.loads))

    def start(self):
        self.function = self.profile
        threading.setprofile(self.function)
        sys.setprofile(self.function)

    def stop(self):
        intact = sys.getprofile() is self.function
        sys.setprofile(None)
        threading.setprofile(None)
        return intact


def describe_error(error, observer):
    """The chain of errors. "origin" says where each one was raised."""
    chain, link, seen = [], "raised", set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        origin, function, trace = "other", "", error.__traceback__
        # An error can surface inside the observer itself, for example when a stand-in calls
        # itself without end. It belongs to the last frame before the observer.
        watched = Observer.profile.__code__
        if trace is not None:
            trace = error.__traceback__
            while trace.tb_next is not None and trace.tb_next.tb_frame.f_code is not watched:
                trace = trace.tb_next
            code = trace.tb_frame.f_code
            function = code.co_name
            if observer:
                kind = observer.codes.get(id(code), "")
                if kind in ("__getattr__", "__call__"):
                    origin = "stand-in"
                elif kind.startswith("refusal") or (id(code) == observer.build and type(error) is Exception):
                    origin = "enforcer refusal"
        external = isinstance(error, MemoryError) or (
            isinstance(error, OSError) and error.errno in (errno.ENOSPC, errno.ENOMEM, errno.EMFILE, errno.EIO, errno.EAGAIN)
        ) or (type(error) is RuntimeError and "can't start new thread" in safe_text(error))
        chain.append({
            "type": type(error).__name__, "message": safe_text(error), "function": function,
            "origin": origin, "link": link, "possible_external_cause": external,
        })
        if error.__cause__ is not None:
            error, link = error.__cause__, "cause"
        elif error.__context__ is not None and not error.__suppress_context__:
            error, link = error.__context__, "context"
        else:
            error = None
    return chain


def main(job_path):
    if job_path == "-":
        job = json.load(sys.stdin)
        record = job["events"]  # an open pipe to exp3_inside.py
        os.set_inheritable(record, False)
    else:
        with open(job_path, encoding="utf-8") as handle:
            job = json.load(handle)
        record = os.open(job["events"], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    phase, watching = "setup", [False]

    def emit(kind, **values):
        os.write(record, (json.dumps({"event": kind, "phase": phase, **values}) + "\n").encode())

    sys.path.append(os.path.dirname(os.path.abspath(__file__)))  # last, so it cannot hide a library
    sys.path += job.get("extra_path", [])
    emit("start", python=platform.python_version(), system=platform.platform(), processor=platform.machine())
    observer = None
    try:
        actual = sha256_file(job["file"])
        if actual != job["sha256"]:
            raise ValueError(f"the file has SHA-256 {actual}, expected {job['sha256']}")
        expected = pickle_streams(job["file"])
        enforcer = importlib.import_module(job["enforcer_module"])
        present = hasattr(enforcer, "StubObject")
        if present != job["enforcer"]:
            raise RuntimeError("the enforcer is " + ("present" if present else "absent") + ", against the plan")
        adapter = importlib.import_module(job["adapter_module"]).ADAPTERS[job["adapter"]]()
        versions = {}
        for package in job.get("packages", []):
            versions[package] = importlib.import_module("importlib.metadata").version(package)
        # Written by build.sh: the commit from which the library itself was installed.
        library = "/opt/library-commit.txt"
        commit = open(library, encoding="utf-8").read().strip() if os.path.exists(library) else "none"
        emit("ready", versions=versions, library_commit=commit, expected=expected["kind"], streams=len(expected["hashes"]))
        marker_file = os.path.realpath(str(getattr(enforcer, "PLACEHOLDER_FILE_PATH", "")))

        def audit(event, arguments):
            if not watching[0]:
                return
            if event == "open":
                mode, flags = arguments[1], arguments[2]
                writes = (isinstance(mode, str) and set(mode) & set("wax+")) or (
                    isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
                if not writes or os.path.realpath(safe_text(arguments[0])) == marker_file:
                    return
            elif event not in WATCHED:
                return
            watching[0] = False  # no recursion while the event is written
            emit("activity", name=event, detail=safe_text(arguments))
            watching[0] = True

        if not job["timing"]:
            sys.addaudithook(audit)
        if (present or job.get("native")) and not job["timing"]:
            observer = Observer(enforcer, emit, expected)
    except BaseException as error:
        emit("error", chain=describe_error(error, None), trace=traceback.format_exc()[-4000:])
        emit("end")
        return

    phase = "open"
    try:
        watching[0] = True
        if observer:
            observer.start()
        started = time.perf_counter()
        model = adapter.open_model(job["file"])
        seconds = time.perf_counter() - started
        emit("opened", seconds=seconds)
        if not job["timing"]:
            phase = "inference"
            adapter.check(model)
            emit("inference_passed")
    except BaseException as error:
        intact = observer.stop() if observer else True
        watching[0] = False
        emit("error", chain=describe_error(error, observer), trace=traceback.format_exc()[-4000:])
    else:
        intact = observer.stop() if observer else True
        watching[0] = False
    if observer:
        emit("observer", intact=intact)
    emit("end")


if __name__ == "__main__":
    main(sys.argv[1])
