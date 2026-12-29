#!/usr/bin/env python3
"""Check and combine the two AI passes by the rule in PLAN.md. Written before any output was read.

    check  FILE [--round2]     is one output complete and well formed?
    merge                      merge valid missed statements into round2/statements.json
    final  OUT                 write the ratings table and rule4_decisions.csv into folder OUT
"""

import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import finalise_labels as f  # noqa: E402

exp1, flat, KEY = f.exp1, f.flat, f.KEY
AI = ("rating_ai_1", "rating_ai_2")
load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))  # noqa: E731


def problems(output, statements):
    ids = [s["statement_id"] for s in statements]
    got = [r.get("statement_id") for r in output.get("ratings", [])]
    found = [] if sorted(got) == sorted(ids) else [f"ratings do not match the statements: {sorted(set(ids) ^ set(got))}"]
    for r in output.get("ratings", []):
        if r.get("answer") not in ("yes", "no") or r.get("confidence") not in ("high", "medium", "low") \
                or not isinstance(r.get("wording_unclear"), bool) or not flat(r.get("reason")):
            found.append(f"{r.get('statement_id')}: a field is missing or not allowed")
    return found


def quote_missing(output, statements):
    """Yes answers whose words are not in the card, name or field. Reported, never changed."""
    _, snapshot = exp1.load_snapshot(f.REAL_PILOT / "data/hf_snapshot")
    given, out = {s["statement_id"]: s for s in statements}, []
    for r in output["ratings"]:
        s = given[r["statement_id"]]
        record, words = snapshot[s["repository_a"]], flat(r["deciding_words"])
        text = " ".join([flat(record.get("card_text")), s["repository_a"], *exp1.base_models(record)])
        if r["answer"] == "yes" and (not words or words not in text):
            out.append(r["statement_id"])
    return out


def merge():
    listed = load(HERE / "input/statements.json")
    case_of = {r["repository"]: r["test_case"] for r in load(HERE / "input/repositories.json")}
    _, snapshot = exp1.load_snapshot(f.REAL_PILOT / "data/hf_snapshot")
    valid, refused = set(), []
    for name in "AB":
        for m in load(HERE / f"round1/{name}.json").get("missed", []):
            key = case, a, b, source, words = tuple(flat(m.get(k)) for k in KEY)
            record = snapshot.get(a, {})
            inside = {"card": words in flat(record.get("card_text")), "name": words in a, "base_model": words in exp1.base_models(record)}
            ok = a != b and case_of.get(a) == case == case_of.get(b) and words and inside.get(source)
            valid.add(key) if ok else refused.append({"pass": name, **m})
    kept = []
    same = lambda x, y: x[:4] == y[:4] and x[4] in y[4]  # noqa: E731  # already part of a longer or listed statement
    old = [tuple(flat(s[k]) for k in KEY) for s in listed]
    for k in sorted(valid):
        if not any(same(k, o) for o in old) and not any(k != v and same(k, v) for v in valid):
            kept.append(k)
    (HERE / "round2").mkdir(exist_ok=True)
    rows = [{"statement_id": f"R4-{len(listed) + n:03}", **dict(zip(KEY, k)), "card_file": f"cards/{k[1].replace('/', '__')}.md"} for n, k in enumerate(kept, 1)]
    (HERE / "round2/statements.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    (HERE / "round2/refused.json").write_text(json.dumps(refused, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(kept)} new statements, {len(refused)} refused, {len(valid) - len(kept)} already listed")


def combine(statements, a, b):
    rows = []
    for s in statements:
        x, y = a[s["statement_id"]], b[s["statement_id"]]
        unclear = [n for n, r in (("1", x), ("2", y)) if r["wording_unclear"]]
        if x["answer"] != y["answer"]:
            final, why = "unresolved", "The two passes differ"
        elif unclear:
            final, why = "unresolved", f"Wording of the rule unclear for pass {' and '.join(unclear)}"
        else:
            final, why = x["answer"], ""
        rows.append({**s, AI[0]: x["answer"], AI[1]: y["answer"], "final_decision": final, "resolution": why})
    pair = lambda r: frozenset((r["repository_a"], r["repository_b"]))  # noqa: E731
    supported = {pair(r) for r in rows if r["final_decision"] == "yes" and r["source"] != "base_model"}
    for r in rows:
        if r["source"] == "base_model" and r["final_decision"] == "yes" and pair(r) not in supported:
            r["final_decision"], r["resolution"] = "unresolved", "base_model alone cannot link"
    return rows


def final(out):
    statements, ratings = load(HERE / "input/statements.json"), {"A": {}, "B": {}}
    extra = HERE / "round2/statements.json"
    more = load(extra) if extra.exists() else []
    for name in "AB":
        for folder, items in (("round1", statements), ("round2", more)):
            if items:
                output = load(HERE / f"{folder}/{name}.json")
                if problems(output, items):
                    raise f.Stop(f"{folder}/{name}.json: {problems(output, items)}")
                ratings[name].update({r["statement_id"]: r for r in output["ratings"]})
    rows = combine(statements + more, ratings["A"], ratings["B"])
    out.mkdir(parents=True, exist_ok=True)
    f.write_csv(out / "rule4_decisions.csv", KEY + AI + ("final_decision", "resolution"), rows)
    table = [{**r, **{f"{k}_{n}": ratings[p][r["statement_id"]][k] for n, p in (("1", "A"), ("2", "B"))
                      for k in ("deciding_words", "reason", "confidence", "wording_unclear")}} for r in rows]
    f.write_csv(out / "ai-ratings-table.csv", tuple(k for k in table[0] if k != "card_file"), table)
    return rows


if __name__ == "__main__":
    if sys.argv[1] == "check":
        source = "round2" if "--round2" in sys.argv else "input"
        items, output = load(HERE / source / "statements.json"), load(sys.argv[2])
        found = problems(output, items)
        print("; ".join(found) or f"complete: {len(items)} ratings, {len(output.get('missed', []))} missed statements proposed")
        if not found:
            print("yes answers without exact words in the source:", quote_missing(output, items) or "none")
    elif sys.argv[1] == "merge":
        merge()
    else:
        final(Path(sys.argv[2]))
        print("written")
