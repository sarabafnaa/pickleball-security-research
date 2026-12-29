#!/usr/bin/env python3
"""Export P1, the PyTorch 2.6.0 weights_only allowlist (preregistration, section 6).

Reads no model and no project data. Run it with the Python of a separate
environment that holds PyTorch 2.6.0, and give it the wheel that was installed:

    python export_p1.py --wheel wheels/torch-2.6.0-*.whl --out p1_core.json

The output is marked as a TEST export unless --final is given. Use --final only
for the one recorded export, after approval.
"""

import argparse
import datetime
import hashlib
import json
import platform
import sys
import zipfile
from pathlib import Path

TORCH_VERSION = "2.6.0"
EXPECTED_ENTRIES = 128
# Same key as evaluation/weights-only/weightsonly.json, so P5 can reuse the file.
POLICY_KEY = "torch/nn.py:<module>.Module"
# The allowlist is assembled from these files, so they must match the wheel.
SOURCE_FILES = (
    "torch/__init__.py",
    "torch/_tensor.py",
    "torch/_utils.py",
    "torch/_weights_only_unpickler.py",
    "torch/serialization.py",
    "torch/storage.py",
)


def add_old_builtin_spellings(names):
    """Add __builtin__.X for each builtins.X (Python 2 name, used by old pickles)."""
    prefix = "builtins."
    return sorted(
        set(names) | {"__builtin__." + n[len(prefix):] for n in names if n.startswith(prefix)}
    )


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def sha256_names(names):
    return hashlib.sha256("\n".join(sorted(names)).encode()).hexdigest()


def write_new(path, text):
    """Create missing folders, then write. An existing file is never overwritten."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as handle:
        handle.write(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--wheel", type=Path, required=True, help="the installed PyTorch wheel")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--final", action="store_true", help="mark as the recorded export")
    args = parser.parse_args()
    record_path = args.out.with_suffix(".provenance.json")
    for path in (args.out, record_path):
        if path.exists():
            sys.exit(f"{path} already exists. P1 is exported once and never overwritten.")

    import torch
    from torch._weights_only_unpickler import _get_allowed_globals

    if torch.__version__.split("+")[0] != TORCH_VERSION:
        sys.exit(f"PyTorch {TORCH_VERSION} is required, found {torch.__version__}.")
    installed = Path(torch.__file__).parent.parent
    with zipfile.ZipFile(args.wheel) as wheel:
        for name in SOURCE_FILES:
            if wheel.read(name) != (installed / name).read_bytes():
                sys.exit(f"The installed {name} differs from the one in {args.wheel.name}.")

    allowed = sorted(_get_allowed_globals())
    if len(allowed) != EXPECTED_ENTRIES:
        sys.exit(
            f"Expected {EXPECTED_ENTRIES} entries, found {len(allowed)}. "
            "Stop and record the reason before continuing."
        )
    names = add_old_builtin_spellings(allowed)
    policy = {POLICY_KEY: {"globals": names, "reduces": names}}
    write_new(args.out, json.dumps(policy, indent=2) + "\n")

    record = {
        "status": "final" if args.final else "TEST export, not the recorded P1",
        "policy_sha256": sha256_file(args.out),
        "source": "torch._weights_only_unpickler._get_allowed_globals()",
        "entries_from_pytorch": len(allowed),
        "entries_from_pytorch_sha256": sha256_names(allowed),
        "added_spellings": sorted(set(names) - set(allowed)),
        "entries_total": len(names),
        "torch_version": torch.__version__,
        "wheel": args.wheel.name,
        "wheel_sha256": sha256_file(args.wheel),
        "python": platform.python_version(),
        "operating_system": platform.platform(),
        "processor": platform.machine(),
        "exported_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    }
    write_new(record_path, json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
