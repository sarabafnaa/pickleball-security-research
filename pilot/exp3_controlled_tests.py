#!/usr/bin/env python3
"""Controlled tests of the stand-in object, for point 22. DRAFT for review.

Point 22 is open: which operations on a stand-in count as an invocation is fixed by a
dated amendment, based on tests like these. This script only records. It gives, for each
operation, the enforcer's functions that ran, the error, and whether loading stopped. It
draws no conclusion.

    python3 -I exp3_controlled_tests.py --approved-run --out operations.csv

Run it inside the enforcer image, without network. --approved-run is for the formal tests,
after "controlled enforcer tests" is authorized (section 12). --preliminary is the same run
during preparation; its rows say so and settle nothing. It uses only pickles written here, with harmless names, and no
Experiment 1 result. Run it with every Python version of the loading environments.
"""

import argparse
import copy
import csv
import importlib
import io
import itertools
import json
import operator
import platform
import sys
from pathlib import Path

NAME = b"cpilot_example\nblocked\n"  # never exists, and is in no policy
START, END = b"\x80\x04", b"."
# A harmless function whose name the test policy allows, but not its call: POLICY below.
ALLOWED_NAME = b"cbuiltins\nlen\n"
POLICY = {"exp3": {"globals": ["builtins.len"], "reduces": []}}  # the only policy file of these tests

# Operations that a pickle itself performs on the stand-in while it is read.
IN_PICKLE = {
    "creation only": NAME,
    "REDUCE": NAME + b")R",
    "NEWOBJ": NAME + b")\x81",
    "NEWOBJ_EX": NAME + b")}\x92",
    "BUILD with a dictionary": NAME + b"}X\x01\x00\x00\x00aK\x01sb",
    "BUILD with an empty dictionary": NAME + b"}b",
    "APPEND to a stand-in": NAME + b"K\x01a",
    "APPENDS to a stand-in": NAME + b"(K\x01e",
    "SETITEM on a stand-in": NAME + b"K\x01K\x02s",
    "SETITEMS on a stand-in": NAME + b"(K\x01K\x02u",
    "ADDITEMS to a stand-in": NAME + b"(K\x01\x90",
    "stand-in as a dictionary key": b"}" + NAME + b"K\x01s",
    "stand-in in a set": b"\x8f(" + NAME + b"\x90",
    "stand-in in a list": b"]" + NAME + b"a",
    "INST": b"(ipilot_example\nblocked\n",
    "OBJ": b"(" + NAME + b"o",
    "INST with an allowed name": b"(ibuiltins\nlen\n",
    "OBJ with an allowed name": b"(" + ALLOWED_NAME + b"o",
    "extension code": b"\x82\xc8",
    "REDUCE, name allowed and call not": ALLOWED_NAME + b"(]tR",
}


def use_with(stand_in):
    with stand_in:
        pass


# Operations that library code can perform on it after loading.
AFTERWARDS = {
    "call without arguments": lambda s: s(), "call with an argument": lambda s: s(1), "call with a keyword": lambda s: s(a=1),
    "read an attribute": lambda s: s.missing, "hasattr": lambda s: hasattr(s, "missing"),
    "getattr with a default": lambda s: getattr(s, "missing", None), "set an attribute": lambda s: setattr(s, "a", 1),
    "delete an attribute": lambda s: delattr(s, "a"), "index": lambda s: s[0], "assign an item": lambda s: operator.setitem(s, 0, 1),
    "len": len, "iterate": iter, "contains": lambda s: 1 in s, "add": lambda s: s + 1, "add from the right": lambda s: 1 + s,
    "negate": operator.neg, "compare equal": lambda s: s == 1, "compare order": lambda s: s < 1, "bool": bool, "hash": hash,
    "int": int, "float": float, "str": str, "repr": repr, "format": lambda s: f"{s}", "with": use_with,
    "isinstance": lambda s: isinstance(s, dict), "issubclass": lambda s: issubclass(s, dict), "dir": dir, "copy": copy.copy,
    "deepcopy": copy.deepcopy, "class": lambda s: s.__class__, "__dict__": lambda s: s.__dict__,
}
HEADER = ("run", "python", "enforcer_sha256", "when", "operation", "stand_ins_created", "stand_in_functions_run", "stopped", "error", "message", "last_function")


def observe(enforcer, action):
    """Run action and list the stand-in's own functions that were entered, in order."""
    codes = {id(getattr(f, "__func__", f).__code__): n for n, f in vars(enforcer.StubObject).items()
             if hasattr(getattr(f, "__func__", f), "__code__")}
    entered, created = [], []

    def watch(frame, event, _):
        name = codes.get(id(frame.f_code))
        if event == "call" and name:
            fresh = name == "__init__" or (name == "__new__" and isinstance(frame.f_locals["cls"], type))
            (created if fresh else entered).append(name)

    error, value = None, None
    sys.setprofile(watch)
    try:
        value = action()
    except BaseException as problem:
        error = problem
    finally:
        sys.setprofile(None)
    where = ""
    if error is not None:
        trace = error.__traceback__
        while trace.tb_next:
            trace = trace.tb_next
        where = trace.tb_frame.f_code.co_name
    return value, entered, created.count("__init__"), error, where


def short(names):
    """"a; a; a" as "a (3 times)", for operations that call themselves again and again."""
    return "; ".join(name + (f" ({len(list(same))} times)" if many else "") for name, same, many in (
        (n, g, len(g) > 1) for n, g in ((k, list(g)) for k, g in itertools.groupby(names))))


def run(enforcer, digest, kind):
    rows = []
    _, _, created, error, _ = observe(enforcer, lambda: enforcer.load(io.BytesIO(START + ALLOWED_NAME + END)))
    if error or created:
        sys.exit(f"STOPPED: the policy file must be {json.dumps(POLICY)}")

    def add(when, operation, seen):
        _, entered, created, error, where = seen
        rows.append((kind, platform.python_version(), digest, when, operation, created, short(entered), "yes" if error else "no",
                     type(error).__name__ if error else "", str(error) if error else "", where))

    for operation, body in IN_PICKLE.items():
        add("while the pickle is read", operation, observe(enforcer, lambda: enforcer.load(io.BytesIO(START + body + END))))
    for operation, action in AFTERWARDS.items():
        stand_in = enforcer.load(io.BytesIO(START + NAME + END))
        add("after loading", operation, observe(enforcer, lambda: action(stand_in)))
    return rows


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--print-policy", action="store_true", help="print the policy file of these tests and stop")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--test-data", metavar="MODULE", help="use a made-up enforcer module instead of the real one")
    mode.add_argument("--approved-run", action="store_true")
    mode.add_argument("--preliminary", action="store_true")
    parser.add_argument("--out", help="new CSV file, or - for standard output")
    args = parser.parse_args(arguments)
    if args.print_policy:
        print(json.dumps(POLICY))
        return
    if not args.out or not (args.test_data or args.approved_run or args.preliminary):
        parser.error("choose a kind of run and --out")
    enforcer = importlib.import_module(args.test_data or "pickle")
    if not hasattr(enforcer, "StubObject"):
        sys.exit("STOPPED: this Python does not use PickleBall's enforcer")
    if not args.test_data and not Path("/.dockerenv").exists():
        sys.exit("STOPPED: run the real enforcer only inside its container")
    import hashlib
    rows = run(enforcer, hashlib.sha256(Path(enforcer.__file__).read_bytes()).hexdigest(),
               "test" if args.test_data else "approved" if args.approved_run else "preliminary")
    if args.out == "-":
        csv.writer(sys.stdout, lineterminator="\n").writerows([HEADER, *rows])
        return
    with open(args.out, "x", newline="", encoding="utf-8") as handle:
        csv.writer(handle, lineterminator="\n").writerows([HEADER, *rows])
    print(json.dumps({"operations": len(rows), "test": bool(args.test_data)}))


if __name__ == "__main__":
    main()
