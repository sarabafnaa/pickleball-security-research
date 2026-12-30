#!/usr/bin/env python3
"""Experiment 2 tracer: imports, builtins and invocations of a pickle, without running it.

Needs Python 3.9 or later and nothing else. It walks the pickle opcodes with
Python's own pickletools and keeps a symbolic stack. No class is imported and no
function is called, so nothing in the file can run. It never uses the network.

What counts, following PickleBall's enforcer (enforce/enforce.py):
  global      a name fetched by GLOBAL, STACK_GLOBAL or INST. Builtins are included.
  invocation  the callable of a REDUCE, or the class of an INST or OBJ. NEWOBJ and
              BUILD are not invocations, because the enforcer does not check them.

A trace is complete only if every import and every invoked callable could be named.
Anything else is marked incomplete with its reason, and is never guessed.

Files written by joblib.dump (SetFit's model_head.pkl) hold raw array bytes between the
opcodes. Their length is worked out from the recorded shape and type, and they are skipped.

  python3 exp2_trace.py (--test-data | --approved-run) --files list.json --root DIR --out traces.jsonl

list.json holds [{"repository": ..., "revision": ..., "file": path in the repository}].
Files are read from DIR/<repository>/<file>.
"""

import argparse
import hashlib
import io
import json
import pickletools
import platform
import re
import sys
import zipfile
from pathlib import Path

TORCH_LEGACY_MAGIC = 0x1950A86A20F9469CFC6C
PICKLE_LIMIT = 2 * 1024 ** 3  # against archives that unpack to an enormous size
MARK, OTHER = ("mark",), ("other",)
# These change or wrap the object below their arguments; the object itself stays.
KEEPS_OBJECT = {"BUILD", "APPEND", "APPENDS", "SETITEM", "SETITEMS", "ADDITEMS", "READONLY_BUFFER"}
STORES = {"PUT", "BINPUT", "LONG_BINPUT"}
FETCHES = {"GET", "BINGET", "LONG_BINGET"}
EXTENSIONS = {"EXT1", "EXT2", "EXT4"}
TEXT = {"UNICODE", "BINUNICODE", "SHORT_BINUNICODE", "BINUNICODE8", "STRING", "BINSTRING", "SHORT_BINSTRING"}
# The enforcer stops with its own error on these, whatever the policy allows.
ENFORCER_REFUSES = {"INST", "OBJ"} | EXTENSIONS
JOBLIB_ARRAY = "joblib.numpy_pickle.NumpyArrayWrapper"


class Incomplete(Exception):
    """The trace cannot be completed. Names found so far are kept for the log."""


class Trace:
    def __init__(self):
        self.globals, self.invocations = set(), set()
        self.refused_opcodes, self.problems = set(), []


def pop_to_mark(stack):
    items = []
    while True:
        if not stack:
            raise Incomplete("no mark on the stack")
        item = stack.pop()
        if item == MARK:
            return items[::-1]
        items.append(item)


def skip_joblib_array(state, stream, trace):
    """Move past the data that joblib writes after an array's description, as
    NumpyArrayWrapper.read_array in joblib does. An array of objects is a pickle of its own."""
    shape, dtype = state.get("shape", OTHER), state.get("dtype", OTHER)
    form = re.fullmatch(r"[<>|=]?([A-Za-z])(\d+)", dtype[1]) if dtype[0] == "dtype" else None
    if not form or shape[0] != "tuple" or any(n[0] != "number" or n[1] < 0 for n in shape[1]):
        raise Incomplete("joblib array with a shape or type that cannot be read")
    kind, size = form.group(1), int(form.group(2))
    if kind == "O":
        trace_pickle(stream, trace)
        return
    if kind not in "biufcSU":
        raise Incomplete(f"joblib array of type {dtype[1]}, which this tracer does not read")
    length = size * (4 if kind == "U" else 1)
    for _, n in shape[1]:
        length *= n
    if "numpy_array_alignment_bytes" in state and state["numpy_array_alignment_bytes"] != OTHER:  # joblib 1.2 or later
        padding = stream.read(1)
        length += padding[0] if padding else 1
    if len(stream.read(length)) != length:
        raise Incomplete("joblib array that ends too early")


def trace_pickle(stream, trace):
    """Trace one pickle and leave the stream after it. Returns the final stack item."""
    stack, memo = [], {}

    def invoke(target, opcode):
        if target[0] == "global":
            trace.invocations.add(target[1])
        else:
            trace.problems.append(f"{opcode} calls something that is not a named import")

    def fetch(module, name):
        full = f"{module}.{name}"
        trace.globals.add(full)
        return ("global", full)

    try:
        for opcode, argument, _ in pickletools.genops(stream):
            name = opcode.name
            if name in ENFORCER_REFUSES:
                trace.refused_opcodes.add(name)
            if name == "MARK":
                stack.append(MARK)
            elif name in TEXT:
                stack.append(("text", argument))
            elif name in ("INT", "LONG", "LONG1", "LONG4", "BININT", "BININT1", "BININT2"):
                stack.append(("number", argument))
            elif name in STORES:
                memo[argument] = stack[-1]
            elif name == "MEMOIZE":
                memo[len(memo)] = stack[-1]
            elif name in FETCHES:
                stack.append(memo[argument])
            elif name == "DUP":
                stack.append(stack[-1])
            elif name == "POP":
                stack.pop()
            elif name == "POP_MARK":
                pop_to_mark(stack)
            elif name == "GLOBAL":
                stack.append(fetch(*argument.split(" ", 1)))
            elif name == "STACK_GLOBAL":
                last, module = stack.pop(), stack.pop()
                if last[0] == module[0] == "text":
                    stack.append(fetch(module[1], last[1]))
                else:
                    trace.problems.append("STACK_GLOBAL with a computed name")
                    stack.append(OTHER)
            elif name == "INST":
                pop_to_mark(stack)
                invoke(fetch(*argument.split(" ", 1)), name)
                stack.append(OTHER)
            elif name == "OBJ":
                items = pop_to_mark(stack)
                if not items:
                    raise Incomplete("OBJ without a class")
                invoke(items[0], name)
                stack.append(OTHER)
            elif name == "REDUCE":
                given, target = stack.pop(), stack.pop()
                invoke(target, name)
                is_type = target == ("global", "numpy.dtype") and given[0] == "tuple" and given[1][:1] and given[1][0][0] == "text"
                stack.append(("dtype", given[1][0][1]) if is_type else OTHER)
            # The values below matter only for joblib's array descriptions.
            elif name == "EMPTY_TUPLE":
                stack.append(("tuple", ()))
            elif name == "TUPLE":
                stack.append(("tuple", tuple(pop_to_mark(stack))))
            elif name in ("TUPLE1", "TUPLE2", "TUPLE3"):
                stack.append(("tuple", tuple([stack.pop() for _ in range(int(name[-1]))][::-1])))
            elif name == "EMPTY_DICT":
                stack.append(("dict", {}))
            elif name in ("SETITEM", "SETITEMS"):
                items = pop_to_mark(stack) if name == "SETITEMS" else [stack.pop() for _ in range(2)][::-1]
                if stack[-1][0] == "dict":
                    stack[-1][1].update((k[1], v) for k, v in zip(items[::2], items[1::2]) if k[0] == "text")
            elif name == "NEWOBJ":
                stack.pop()
                stack.append(("array",) if stack.pop() == ("global", JOBLIB_ARRAY) else OTHER)
            elif name == "BUILD":
                state = stack.pop()
                if stack[-1] == ("array",):
                    if state[0] != "dict":
                        raise Incomplete("joblib array without a readable description")
                    skip_joblib_array(state[1], stream, trace)
            elif name in EXTENSIONS:
                trace.problems.append(f"{name} refers to an extension registry, not to a name")
                stack.append(OTHER)
            elif name == "STOP":
                return stack.pop()
            else:
                before = opcode.stack_before
                if pickletools.markobject in before:
                    pop_to_mark(stack)
                    before = before[: before.index(pickletools.markobject)]
                taken = [stack.pop() for _ in before]
                if name in KEEPS_OBJECT:
                    stack.append(taken[-1])
                else:
                    stack += [OTHER] * len(opcode.stack_after)
    except (IndexError, KeyError) as error:
        raise Incomplete(f"invalid stack or memo use ({type(error).__name__})") from error
    except (ValueError, UnicodeDecodeError) as error:
        raise Incomplete(f"not a readable pickle: {error}") from error
    raise Incomplete("pickle without an end")


def trace_bytes(data):
    return trace_stream(io.BytesIO(data))


def trace_stream(source):
    """Trace a file saved by torch.save (zip or older form) or a single plain pickle. Only the
    pickle part is held in memory, so large weight files are no problem."""
    trace = Trace()
    try:
        start = source.read(4)
        source.seek(0)
        if start == b"PK\x03\x04":
            with zipfile.ZipFile(source) as archive:
                names = archive.namelist()
                if any(n.rsplit("/", 1)[-1] == "constants.pkl" for n in names):
                    raise Incomplete("TorchScript archive, which this tracer does not read")
                main = [n for n in names if n.rsplit("/", 1)[-1] == "data.pkl" and n.count("/") <= 1]
                if len(main) != 1:
                    raise Incomplete(f"zip archive with {len(main)} main pickles")
                if archive.getinfo(main[0]).file_size > PICKLE_LIMIT:
                    raise Incomplete("the main pickle unpacks to more than 2 GB")
                body = archive.read(main[0])
            stream = io.BytesIO(body)
            trace_pickle(stream, trace)
        else:
            stream = source
            if trace_pickle(stream, trace) == ("number", TORCH_LEGACY_MAGIC):
                # protocol version, system information, the object, then the storage keys;
                # raw tensor data follows and is not a pickle
                for _ in range(4):
                    trace_pickle(stream, trace)
                stream.seek(0, io.SEEK_END)
        if stream.read(1):
            raise Incomplete("data after the end of the pickle")
    except (Incomplete, zipfile.BadZipFile, NotImplementedError, RuntimeError) as error:
        trace.problems.append(str(error))
    return trace


def record(repository, revision, file, data):
    """data is the content, or the path of the file."""
    if isinstance(data, bytes):
        trace, digest = trace_bytes(data), hashlib.sha256(data).hexdigest()
    else:
        found = hashlib.sha256()
        with open(data, "rb") as handle:
            while block := handle.read(1 << 20):
                found.update(block)
            handle.seek(0)
            trace, digest = trace_stream(handle), found.hexdigest()
    return {
        "repository": repository, "revision": revision, "file": file,
        "sha256": digest,
        "globals": sorted(trace.globals), "invocations": sorted(trace.invocations),
        "complete": not trace.problems, "problems": sorted(set(trace.problems)),
        "opcodes_enforcer_refuses": sorted(trace.refused_opcodes),
    }


def unavailable(item, problem="file not available"):
    return {"repository": item["repository"], "revision": item["revision"], "file": item["file"],
            "sha256": None, "globals": [], "invocations": [], "complete": False,
            "problems": [problem], "opcodes_enforcer_refuses": []}


def write_results(out, records, final):
    text = "".join(json.dumps(r, sort_keys=True) + "\n" for r in records).encode("utf-8")
    out.write_bytes(text)
    out.with_suffix(".provenance.json").write_text(json.dumps({
        "status": "final" if final else "TEST, made-up data",
        "traces_sha256": hashlib.sha256(text).hexdigest(),
        "tracer_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "python": platform.python_version(), "files": len(records),
        "incomplete": sum(not r["complete"] for r in records),
    }, indent=2) + "\n", encoding="utf-8")


def main(arguments=None):
    if arguments is None and len(sys.argv) == 3 and sys.argv[1] == "--one":  # used by exp2_collect.py trace-each
        print(json.dumps(record("", "", "", Path(sys.argv[2])), sort_keys=True))
        return
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test-data", action="store_true")
    mode.add_argument("--approved-run", action="store_true")
    parser.add_argument("--files", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(arguments)
    provenance = args.out.with_suffix(".provenance.json")
    for path in (args.out, provenance):
        if path.exists():
            sys.exit(f"{path} already exists. Traces are never overwritten.")
    root, records = args.root.resolve(), []
    for item in json.loads(args.files.read_text(encoding="utf-8")):
        path = (root / item["repository"] / item["file"]).resolve()
        if root not in path.parents:
            sys.exit(f"{item['file']} is outside {root}")
        if path.is_file():
            records.append(record(item["repository"], item["revision"], item["file"], path))
        else:
            records.append(unavailable(item))
    write_results(args.out, records, args.approved_run)
    print(f"Traced {len(records)} files, {sum(not r['complete'] for r in records)} incomplete")


if __name__ == "__main__":
    main()
