#!/usr/bin/env python3
"""Fetch the Experiment 2 model cards that the repository leaves out (Data Note 1 in amendments.md).

  exp2_cards.py check     say how many cards are here and are the recorded ones (no network)
  exp2_cards.py fetch     download the missing ones from Hugging Face, without an account

Every card has its revision and SHA-256 in data/exp2/hf_snapshot/hf_metadata.json. A card is stored
only if its SHA-256 is the recorded one. The cards are read as text, never run."""
import argparse
import json
import sys
import time
import urllib.parse
from pathlib import Path

import collect_hf_metadata as hub
from repro import Stop, sha256


def wanted(folder):
    records = json.loads((folder / "hf_metadata.json").read_text(encoding="utf-8"))["repositories"]
    return [r for r in records if r.get("card")]


def state(folder, record):
    path = folder / "cards" / record["card"]["file"]
    if not path.exists():
        return "missing"
    return "ok" if sha256(path.read_bytes()) == record["card"]["sha256"] else "different"


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "fetch"))
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args(arguments)
    folder = args.pilot / "data/exp2/hf_snapshot"
    records, problems = wanted(folder), []
    if args.command == "fetch":
        (folder / "cards").mkdir(exist_ok=True)
        for record in records:
            if state(folder, record) != "missing":
                continue
            name = urllib.parse.quote(record.get("current_name") or record["repository"], safe="/")
            time.sleep(hub.PAUSE_SECONDS)
            body, problem = hub.fetch(f"https://{hub.HOST}/{name}/raw/{record['revision']}/README.md")
            if body is None:
                problems.append(f"{record['repository']}: {problem}")
            elif sha256(body) != record["card"]["sha256"]:
                problems.append(f"{record['repository']}: not the recorded text, not stored")
            else:
                (folder / "cards" / record["card"]["file"]).write_bytes(body)
    found = [state(folder, r) for r in records]
    print(f"{found.count('ok')} of {len(records)} cards are the recorded ones, {found.count('missing')} missing, {found.count('different')} different")
    for line in problems:
        print(line)
    if found.count("ok") != len(records):
        raise Stop("The link rules need every card")


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
