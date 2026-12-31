"""A stand-in for PickleBall's enforcer, for the tests of Experiment 3 only.

It is NOT the enforcer. It was written from reading enforce.py at commit 40520ea and
copies its behavior where the scripts depend on it: names, printed lines, errors and
which functions raise them. A passing test says that our scripts handle this behavior,
not that the real enforcer shows it. For that, see test_exp3_containers.py, which
uses the real one on made-up files. One difference is known: copy.copy() of a stand-in.
"""

import io
import json
import os
import pickle
import sys
from pathlib import Path

POLICY_PATH = os.environ.get("EXP3_TEST_POLICIES", "/nonexistent")
PLACEHOLDER_FILE_PATH = Path(POLICY_PATH) / ".loader_used"


class StubObject:
    def __new__(cls, *args, **kwargs):
        if not isinstance(cls, type):
            return cls
        return super().__new__(cls)

    def __init__(self, orig_name):
        print(f"Creating fake callable for {orig_name}")
        self.orig_name = orig_name

    def __getattr__(self, attrname):
        raise Exception(f"Tried to access {attrname} attribute of {self.orig_name}")

    def __call__(self, *args):
        raise Exception(f"Tried to call {self.orig_name}")


class _Unpickler(pickle._Unpickler):
    dispatch = dict(pickle._Unpickler.dispatch)

    def __init__(self, file, **options):
        with open(os.path.join(POLICY_PATH, "policy.json"), encoding="utf-8") as handle:
            (policy,) = json.load(handle).values()
        self.allowed_globals, self.allowed_reduces = policy["globals"], policy["reduces"]
        super().__init__(file, **options)

    def load(self):
        PLACEHOLDER_FILE_PATH.touch()
        self._unframer = pickle._Unframer(self._file_read, self._file_readline)
        self.read, self.readinto, self.readline = self._unframer.read, self._unframer.readinto, self._unframer.readline
        self.metastack, self.stack, self.proto = [], [], 0
        self.append = self.stack.append
        try:
            while True:
                key = self.read(1)
                if not key:
                    raise EOFError
                self.dispatch[key[0]](self)
        except pickle._Stop as stop:
            return stop.value

    def push(self, module, name):
        full = f"{module}.{name}"
        self.append(self.find_class(module, name) if full in self.allowed_globals else StubObject(full))

    def load_global(self):
        module = self.readline()[:-1].decode()
        self.push(module, self.readline()[:-1].decode())

    def load_stack_global(self):
        name, module = self.stack.pop(), self.stack.pop()
        self.push(module, name)

    def load_reduce(self):
        args, func = self.stack.pop(), self.stack[-1]
        full = func.__module__ + "." + func.__name__
        if full not in self.allowed_reduces:
            func = StubObject(full)
        self.stack[-1] = func(*args)

    def load_newobj(self):
        args, cls = self.stack.pop(), self.stack.pop()
        self.append(cls.__new__(cls, *args))

    def load_inst(self):
        module, name = self.readline()[:-1].decode(), self.readline()[:-1].decode()
        raise Exception(f"INST opcode not supported! Tried to call with {module}.{name}")

    def load_obj(self):
        raise Exception(f"OBJ opcode not supported! Tried to call with {self.pop_mark()[0]}")

    def get_extension(self, code):
        raise Exception(f"Extensions not supported! Tried to call with code {code}")

    def load_build(self):
        state, inst = self.stack.pop(), self.stack[-1]
        setstate = getattr(inst, "__setstate__", None)
        for name in ("__name__", "__module__"):
            if name in state:
                raise Exception(f"BUILD attempted to set attribute {name} of {inst}")
        if setstate is not None:
            return setstate(state)
        inst.__dict__.update(state)

    def load_stop(self):
        raise pickle._Stop(self.stack.pop())

    for code, function in (
        (pickle.GLOBAL, load_global), (pickle.STACK_GLOBAL, load_stack_global), (pickle.REDUCE, load_reduce),
        (pickle.NEWOBJ, load_newobj), (pickle.INST, load_inst), (pickle.OBJ, load_obj), (pickle.BUILD, load_build),
        (pickle.STOP, load_stop),
    ):
        dispatch[code[0]] = function


Unpickler = _Unpickler


def load(file, **options):
    return _Unpickler(file, **options).load()


def loads(data, **options):
    return _Unpickler(io.BytesIO(data), **options).load()


if __name__ == "__main__":
    sys.exit("For the tests only")
