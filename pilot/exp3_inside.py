#!/usr/bin/env python3
"""First process inside the container: starts exp3_worker.py, limits its time, and reports.

DRAFT for review. Standard library only. The file under test never runs in this process.

    python3 -I exp3_inside.py job.json

It writes one JSON object per line on standard output, and nothing else goes there:
  {"kind": "event", ...}   an event of the worker, passed on as soon as it arrives
  {"kind": "report", ...}  last line: how the worker ended, what it wrote, and the marker

What the worker prints is cut to its last part, so a file cannot fill the host with output.

What a hostile file can do: it runs in the worker, as the same user. It cannot stop this process
(Linux ignores such signals to process 1) or write to its output (it is made non-dumpable). It
can write false events, because the observer is in the same process. Only this report, the
marker and the list of written files are measured outside the worker.
"""

import ctypes
import json
import os
import selectors
import signal
import subprocess
import sys
import time
from pathlib import Path

EVENT_LIMIT, LINE_LIMIT = 20_000, 64 * 1024
OUTPUT_KEPT, FILES_LISTED = 4000, 200
STUB_LINE = b"Creating fake callable for "


def say(value):
    os.write(1, json.dumps(value).encode() + b"\n")


def first_number(*paths, key=None):
    """The first of these cgroup files that exists (version 1 or 2), as a number."""
    for path in paths:
        try:
            text = Path(path).read_text()
        except OSError:
            continue
        for line in text.splitlines():
            parts = line.split()
            if key is None and parts[0].isdigit():
                return int(parts[0])
            if key and parts[0] == key:
                return int(parts[1])
    return None


def written(folders):
    """Files in the writable folders afterwards: names and sizes, never their content."""
    found = []
    for folder in folders:
        for place, _, names in os.walk(folder):
            for name in names:
                path = os.path.join(place, name)
                try:
                    found.append([path, os.lstat(path).st_size])
                except OSError:
                    pass
    return sorted(found)


class Lines:
    """Splits a stream into lines. A line over the limit is dropped and marked."""

    def __init__(self):
        self.rest, self.skipping = b"", False

    def feed(self, data):
        *lines, self.rest = (self.rest + data).split(b"\n")
        for line in lines:
            if self.skipping:
                self.skipping = False
                yield None
            else:
                yield line
        if len(self.rest) > LINE_LIMIT:
            self.rest, self.skipping = b"", True


def close_to_others():
    """PR_SET_DUMPABLE = 0: another process of the same user cannot open /proc/PID/fd of this one."""
    if sys.platform == "linux" and ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0):
        raise OSError(ctypes.get_errno(), "prctl failed")


def main(job_path):
    close_to_others()
    job = json.loads(Path(job_path).read_text())
    before = {name for name, _ in written(job["writable"])}
    receive, send = os.pipe()
    job["events"] = send
    started = time.monotonic()
    worker = subprocess.Popen(
        [sys.executable, "-I", "-B", str(Path(__file__).with_name("exp3_worker.py")), "-"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, pass_fds=(send,), start_new_session=True,
    )
    os.close(send)
    worker.stdin.write(json.dumps(job).encode())
    worker.stdin.close()

    watch, events, lines = selectors.DefaultSelector(), 0, Lines()
    tail, size, stubs, carry = b"", 0, 0, b""
    for stream in (receive, worker.stdout.fileno()):
        watch.register(stream, selectors.EVENT_READ)
    limit, timed_out, ended = job.get("seconds"), False, None
    while watch.get_map():
        if ended is None and worker.poll() is not None:
            ended = time.monotonic()
        # A process that the file started can keep the streams open. It gets one second.
        if ended is not None and time.monotonic() - ended > 1:
            break
        if limit and ended is None and time.monotonic() - started > limit:
            timed_out, ended = True, time.monotonic()
            os.killpg(worker.pid, signal.SIGKILL)
        for key, _ in watch.select(0.05):
            data = os.read(key.fd, 1 << 16)
            if not data:
                watch.unregister(key.fd)
            elif key.fd == receive:
                for line in lines.feed(data):
                    events += 1
                    if events <= EVENT_LIMIT:
                        try:
                            say({"kind": "event", "value": json.loads(line)})
                        except (TypeError, ValueError):
                            say({"kind": "event", "value": {"event": "cut_off", "phase": "unknown"}})
            else:
                size += len(data)
                joined = carry + data
                stubs += joined.count(STUB_LINE)
                carry = joined[-(len(STUB_LINE) - 1):]
                tail = (tail + data)[-OUTPUT_KEPT:]
    if lines.rest:  # a crash in the middle of a line
        say({"kind": "event", "value": {"event": "cut_off", "phase": "unknown"}})
    try:
        os.killpg(worker.pid, signal.SIGKILL)  # whatever the file left running in its session
    except OSError:
        pass
    code = worker.wait()
    new = [entry for entry in written(job["writable"]) if entry[0] not in before]
    say({
        "kind": "report", "exit_code": code, "timed_out": timed_out, "seconds": round(time.monotonic() - started, 3),
        "events": events, "events_dropped": max(0, events - EVENT_LIMIT),
        "output_end": tail.decode("utf-8", "replace"), "output_bytes": size, "printed_stand_ins": stubs,
        "marker_found": os.path.lexists(job["marker"]) if job.get("marker") else None,
        "files_written": new[:FILES_LISTED], "files_written_count": len(new),
        "memory_kills": first_number("/sys/fs/cgroup/memory.events", "/sys/fs/cgroup/memory/memory.oom_control", key="oom_kill"),
        "memory_peak": first_number("/sys/fs/cgroup/memory.peak", "/sys/fs/cgroup/memory/memory.max_usage_in_bytes"),
        "process_limit_hits": first_number("/sys/fs/cgroup/pids.events", "/sys/fs/cgroup/pids/pids.events", key="max"),
        "user": os.getuid(),
    })


if __name__ == "__main__":
    main(sys.argv[1])
