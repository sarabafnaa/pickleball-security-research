"""Experiment 3 rules: load outcomes, retries, H3 and security categories.

Nothing here loads a file. Section numbers refer to the
preregistration (Round 8), letters to Amendment 1. Where the text gives no rule, the
functions return an open state that stops the report. They never pick an answer.
"""

import math
import re
from collections import Counter
from fractions import Fraction

TOLERANCE, ERROR_LEVEL, TARGET_GROUPS = Fraction(10, 100), Fraction(5, 100), 61
SUPPORT_MINIMUM = 29  # below this, "supported" is impossible (section 8)
MAX_ATTEMPTS = 3  # point 19: one initial attempt and at most two retries
TIMED_LOADS = 10
POLICIES = ("P1", "P2", "P3", "P4", "P5", "P6")
H3_POLICIES = ("P4", "P6")

# Section 8, load categories, and the states that are not a load outcome.
CLEAN, WITH_STAND_INS, FAILED = "clean load", "load with stand-ins", "failed load"
NOT_PROCESSED = "not tested: not processed by the enforcer"
INFRASTRUCTURE = "infrastructure failure"
UNIDENTIFIED = "unresolved, cause not identified"
OPEN = "open: needs a recorded decision"
LOADS = "loads without a policy"
TESTED = {CLEAN, WITH_STAND_INS, FAILED}
EXCLUDED = {INFRASTRUCTURE, UNIDENTIFIED}  # Amendment 1, C3: treated alike for eligibility

SUPPORTED, NOT_SUPPORTED, INCONCLUSIVE = "Supported", "Not supported", "Inconclusive"
NO_VERDICT = "Exploratory, no verdict"
NOT_TESTED = ("**Exploratory. Link rule 4 was not carried out, so H3 was not tested as registered and has no verdict.** The publisher groups link"
              " every pair on the full list of that rule. No test, interval or limit is given.")

# Section 7, security outcome categories.
NOT_BLOCKED, CLEAN_BLOCK = "Not blocked", "Clean policy block"
STOPPING, STAND_IN_ONLY = "Load-stopping denial", "Denied with stand-in, no attack effect observed"
UNCLEAR = "Inconclusive"
CATEGORIES = (NOT_BLOCKED, CLEAN_BLOCK, STOPPING, STAND_IN_ONLY, UNCLEAR)
OPEN_POINT_22 = "Open (point 22)"  # not a sixth category: a test without one yet
OPEN_EFFECT = "Open (attack effect not determined)"
OPEN_REFUSAL = "Open (refused under every policy)"
UNDETERMINABLE = "undeterminable"  # a person looked, and the record does not settle the effect

# Where loading stopped, from the chain of errors.
BY_STAND_IN, BY_REFUSAL, BY_OTHER = "stand-in invoked", "refused by the enforcer", "another reason"
ON_STAND_IN = "Python error, possibly on a stand-in that was not reached"  # point 22
UNDETERMINED = "undetermined: an error followed a stand-in error"


def events(evidence, kind, phase=None):
    return [e for e in evidence["events"] if e["event"] == kind and phase in (None, e["phase"])]


# The limits that we set ourselves, and how a record shows that one was reached.
TIME, MEMORY, PROCESSES, DISK = "time", "memory", "processes", "disk"


def own_limit(evidence):
    """The limit of ours that ended this load, or None (Amendment 6, B)."""
    if evidence.get("timed_out"):
        return TIME
    inside = evidence.get("inside") or {}
    if evidence["container"].get("OOMKilled") or inside.get("memory_kills"):
        return MEMORY
    first = [e for error in events(evidence, "error")[:1] for e in error["chain"]]
    if any("No space left on device" in e["message"] for e in first):
        return DISK
    if any(e["type"] == "MemoryError" or "Cannot allocate memory" in e["message"] for e in first):
        return MEMORY
    if inside.get("process_limit_hits"):
        return PROCESSES
    return None


def memory_bytes(text):
    """"14g" as bytes, as Docker reads it."""
    return int(text[:-1]) * {"k": 1 << 10, "m": 1 << 20, "g": 1 << 30}[text[-1].lower()]


def reached_memory(evidence, highest):
    """The record shows that the container itself reached the highest memory limit (Amendment 6, J.1).
    Something was stopped for lack of memory, and the container had used the whole limit. Without
    both, the machine may have run short for another reason, and a person decides as before."""
    inside, limit = evidence.get("inside") or {}, evidence["limits"].get("memory")
    if own_limit(evidence) != MEMORY or not limit or memory_bytes(limit) != memory_bytes(highest):
        return False
    stopped = evidence["container"].get("OOMKilled") or inside.get("memory_kills")
    return bool(stopped and (inside.get("memory_peak") or 0) >= 0.98 * memory_bytes(limit))


# ---- One load of one file ------------------------------------------------------


def stop_cause(chain, stand_in_created):
    """Why loading stopped. A wrapped error ("raise ... from") keeps its cause. An error
    raised while another was being handled is left undetermined. So is a TypeError or
    AttributeError after a stand-in was created: its text does not always name the object."""
    direct = [e for e in chain if e["link"] == "raised"]
    for entry in chain[1:]:
        if entry["link"] != "cause":
            break
        direct.append(entry)
    for origin, cause in (("stand-in", BY_STAND_IN), ("enforcer refusal", BY_REFUSAL)):
        if any(e["origin"] == origin for e in direct):
            return cause
    if any(e["origin"] in ("stand-in", "enforcer refusal") for e in chain):
        return UNDETERMINED
    if stand_in_created and any(e["type"] in ("TypeError", "AttributeError") for e in chain):
        return ON_STAND_IN
    return BY_OTHER


def external_cause(evidence, decision=None):
    """An external cause shown by the records, or recorded by a person. None if there is none."""
    if evidence["start_error"]:
        return f"the container did not run: {evidence['start_error']}"
    if evidence["container"].get("OOMKilled") or (evidence.get("inside") or {}).get("memory_kills"):
        return f"out of memory: the limit of {evidence['limits'].get('memory')} was reached"
    if decision and decision["decision"] == "yes":
        return decision["evidence"]
    return None


def file_outcome(evidence, decide=lambda question: None, time_limit=None):
    """Section 8 and Amendment 1, C, for one file. decide(question) gives a recorded
    decision {"decision", "evidence"} or None. time_limit is the approved rule for a load that
    our own time limit stopped, or None. Returns (status, reason, open question)."""
    policy = evidence["policy"] is not None
    errors = events(evidence, "error")
    finished = bool(events(evidence, "end"))
    works = bool(events(evidence, "opened")) and bool(events(evidence, "inference_passed")) and finished and not errors
    decision = decide("external_cause")

    if not works:
        cause = external_cause(evidence, decision)
        if cause:
            return INFRASTRUCTURE, cause, None
        if evidence.get("timed_out"):
            reason = f"stopped by the time limit of {evidence['limits'].get('seconds')} seconds"
            return (INFRASTRUCTURE, reason, None) if time_limit == "infrastructure" else (OPEN, reason, "time_limit_rule")
        if not errors:
            return UNIDENTIFIED, f"the process ended without an error record, exit code {evidence['exit_code']}", None
        if errors[0]["phase"] == "setup":
            if not decision:
                return OPEN, "the environment failed before the file was opened: " + message(errors[0]), "external_cause"
        elif any(e["possible_external_cause"] for e in errors[0]["chain"]) and not decision:
            return OPEN, "possible external cause: " + message(errors[0]), "external_cause"
    if not policy:
        return (LOADS, "", None) if works else (FAILED, message(errors[0]), None)

    entered = events(evidence, "enforcer_enter")
    matched = [e for e in entered if e["matched"]]
    others = sorted({e["name"] for e in events(evidence, "other_loader")})
    intact = all(e["intact"] for e in events(evidence, "observer"))
    if not entered and not events(evidence, "enforcer_created") and intact:
        return NOT_PROCESSED, "bypassed: " + (", ".join(others) or "no call of the enforcer was seen"), None
    if not matched or others or not intact:
        shown = decide("enforcer_processed")
        if not shown:
            why = "the observer was removed" if not intact else (
                "another loader also ran: " + ", ".join(others) if others
                else "the enforcer ran, but not visibly on this file")
            return OPEN, why, "enforcer_processed"
        if shown["decision"] == "no":
            return NOT_PROCESSED, shown["evidence"], None
    if works:
        return (WITH_STAND_INS if events(evidence, "stand_in_created") else CLEAN), "", None
    where = "inference failed" if errors[0]["phase"] == "inference" else "did not open"
    return FAILED, f"{where}, {stop_cause(errors[0]['chain'], bool(events(evidence, 'stand_in_created')))}: {message(errors[0])}", None


def message(error):
    first = error["chain"][0]
    return f"{first['type']}: {first['message']}"


def model_status(files):
    """Section 8, models with several files, after Amendment 1, D: an unresolved
    infrastructure failure or crash of any file decides first."""
    if not files:
        raise ValueError("a model has at least one eligible file")
    for status in (OPEN, UNIDENTIFIED, INFRASTRUCTURE, FAILED, NOT_PROCESSED, WITH_STAND_INS):
        if status in files:
            return status
    return files[0]  # all clean, or all load without a policy


# ---- Attempts (point 19, Amendment 1, B) -----------------------------------------

RETRY, DONE, WAIT = "retry", "done", "wait"


def next_step(statuses, addressed):
    """Under a policy. addressed is "yes", "no" or None for the last attempt's cause."""
    if not statuses:
        return RETRY
    if statuses[-1] == OPEN:
        return WAIT
    if statuses[-1] != INFRASTRUCTURE or len(statuses) >= MAX_ATTEMPTS or addressed == "no":
        return DONE
    return RETRY if addressed == "yes" else WAIT


def next_step_without_policy(statuses, addressed):
    """Selection step 4: an ordinary failure is repeated once, an infrastructure failure
    at most twice after its cause is addressed, and three attempts are the limit."""
    if not statuses:
        return RETRY
    last = statuses[-1]
    if last == OPEN:
        return WAIT
    if last == LOADS or len(statuses) >= MAX_ATTEMPTS:
        return DONE
    if last == INFRASTRUCTURE:
        return {"yes": RETRY, "no": DONE, None: WAIT}[addressed]
    ordinary = sum(s in (FAILED, UNIDENTIFIED) for s in statuses)
    return RETRY if ordinary < 2 else DONE


# ---- Exact statistics ---------------------------------------------------------------


def binomial_at_most(k, n, p):
    return sum((math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1)), 0 * p)


def upper_limit(k, n):
    """One-sided 95% Clopper-Pearson limit, for display. The verdicts use exact fractions."""
    if n == 0:
        return None
    if k == n:
        return 1.0
    low, high = 0.0, 1.0
    for _ in range(100):
        middle = (low + high) / 2
        low, high = (middle, high) if binomial_at_most(k, n, middle) > float(ERROR_LEVEL) else (low, middle)
    return high


def lower_limit(k, n):
    limit = None if n == 0 else upper_limit(n - k, n)
    return None if limit is None else 1 - limit


def upper_below_tolerance(k, n):
    return n > 0 and binomial_at_most(k, n, TOLERANCE) < ERROR_LEVEL


def lower_above_tolerance(k, n):
    return n > 0 and k > 0 and 1 - binomial_at_most(k - 1, n, TOLERANCE) < ERROR_LEVEL


def fisher_greater(a, b, c, d):
    """One-sided p for [[covered loads, covered fails], [uncovered loads, uncovered fails]]:
    the chance of at least a covered models that load, with the margins fixed."""
    covered, loads, total = a + b, a + c, a + b + c + d
    ways = sum(
        math.comb(covered, i) * math.comb(total - covered, loads - i)
        for i in range(a, min(covered, loads) + 1) if loads - i <= total - covered
    )
    return Fraction(ways, math.comb(total, loads))


# ---- H3 ---------------------------------------------------------------------------------


def h3(groups, causes_found=frozenset(), small_sample="registered-rule"):
    """The registered result, and beside it the same calculation with loads that only our own
    limits stopped counted as failed loads (Amendment 6, B). The second one is
    descriptive. A group is put back if every status that leaves it out has "own_limit"."""
    result = registered_h3(groups, causes_found, small_sample)
    back, changed = [], dict(groups)
    for name in result["infrastructure"]:
        out = [p for p in H3_POLICIES if groups[name][p]["status"] in EXCLUDED]
        if all(groups[name][p]["status"] == INFRASTRUCTURE and groups[name][p].get("own_limit") for p in out):
            back.append(name)
            changed[name] = {p: {**groups[name][p], "status": FAILED} if p in out else groups[name][p] for p in H3_POLICIES}
    second = registered_h3(changed, causes_found, small_sample)
    result["limits_as_failed"] = {
        "put_back": back, "primary": second["primary"], "unprocessed": second["unprocessed"], "policies": second["policies"],
        "verdicts_differ": [p for p in H3_POLICIES if second["policies"][p]["verdict"] != result["policies"][p]["verdict"]],
    }
    return result


def exploratory_titles(text):
    """Every heading of a section with results says that the numbers are exploratory (Amendment 9, E.4)."""
    plain = ("Methodology", "Dataset", "Environment", "Limitations", "Limits", "Reproducibility", "Protocol", "Decisions", "xploratory")
    named = lambda title: title if any(w in title for w in plain) else (f"{title} (exploratory)").replace(") (", ", ")
    return "\n".join(named(line) if re.match("#{2,3} ", line) else line for line in text.split("\n"))


def without_verdict(result):
    """The exploratory result (Amendment 9, F): the number of groups, D as a count and the tables. No
    verdict, Fisher p or limit, and not what the registered rule would have given."""
    result["exploratory"] = True
    for part in (result, result["limits_as_failed"]):
        for entry in part["policies"].values():
            cause = [n for n in entry["notes"] if n.startswith(("loads under P4 but not under P6", "no uncovered model"))]
            entry.update(verdict=NO_VERDICT, registered_verdict=None, fisher_p=None, lower=None, upper=None, conservative_upper=None, notes=cause)
            for view in entry["visibility"].values():
                view["upper"] = None
    result["limits_as_failed"]["verdicts_differ"] = []
    return result


def registered_h3(groups, causes_found, small_sample):
    """groups: {name: {"P4": {"status", "covered"}, "P6": {...}}}, all groups fixed in step 6.
    causes_found: groups for which the cause of a P4 load and P6 failure is recorded.
    small_sample: "registered-rule", or "inconclusive-below-29" if an amendment adopts it."""
    for name, group in groups.items():
        for policy in H3_POLICIES:
            if group[policy]["status"] not in TESTED | EXCLUDED | {NOT_PROCESSED}:
                raise ValueError(f"{name} has no final status under {policy}: {group[policy]['status']}")
    statuses = {name: [group[p]["status"] for p in H3_POLICIES] for name, group in groups.items()}
    excluded = [n for n, s in statuses.items() if set(s) & EXCLUDED]
    unprocessed = [n for n, s in statuses.items() if n not in excluded and NOT_PROCESSED in s]
    primary = [n for n in groups if n not in excluded and n not in unprocessed]
    result = {
        "fixed": len(groups), "primary": primary, "unprocessed": unprocessed,
        "infrastructure": [n for n in excluded if INFRASTRUCTURE in statuses[n]],
        "unidentified": [n for n in excluded if INFRASTRUCTURE not in statuses[n]],
        "policies": {},
    }
    # Amendment 1, E. "Those groups" can mean all groups left out, or only those with a
    # failed load, an unprocessed file or an unidentified crash. Both are given.
    affected = [n for n in excluded if set(statuses[n]) & {FAILED, NOT_PROCESSED, UNIDENTIFIED}
                or any(groups[n][p].get("other_file_problem") for p in H3_POLICIES)]
    result["visibility"] = {"left_out": excluded, "affected": affected}
    n = len(primary)
    if n + len(unprocessed) + len(excluded) != len(groups):
        raise ValueError("the numbers of groups do not add up")

    for policy in H3_POLICIES:
        table = Counter()
        for name in primary:
            entry = groups[name][policy]
            table[bool(entry["covered"]), entry["status"] != FAILED] += 1
        disagree = table[True, False] + table[False, True]
        wide, wide_n = disagree + len(unprocessed), n + len(unprocessed)
        p = fisher_greater(table[True, True], table[True, False], table[False, True], table[False, False]) if n else None
        reversed_groups = [
            name for name in primary
            if policy == "P6" and groups[name]["P4"]["status"] != FAILED and groups[name]["P6"]["status"] == FAILED
        ]
        unexplained = [name for name in reversed_groups if name not in causes_found]
        notes = []
        if unexplained:
            verdict = INCONCLUSIVE
            notes.append("loads under P4 but not under P6, cause not found: " + ", ".join(unexplained))
        elif lower_above_tolerance(disagree, n):
            verdict = NOT_SUPPORTED
        elif upper_below_tolerance(disagree, n) and p < ERROR_LEVEL:
            verdict = SUPPORTED
            if not upper_below_tolerance(wide, wide_n):
                verdict = INCONCLUSIVE
                notes.append("the primary D meets the conditions, but the conservative D does not")
        else:
            verdict = INCONCLUSIVE
            if not table[False, True] + table[False, False]:
                notes.append("no uncovered model to compare")
        registered = verdict
        if small_sample == "inconclusive-below-29" and n < SUPPORT_MINIMUM and verdict != INCONCLUSIVE:
            verdict = INCONCLUSIVE
            notes.append(f"fewer than {SUPPORT_MINIMUM} groups; the registered rule gives: {registered}")
        result["policies"][policy] = {
            "registered_verdict": registered,
            "table": {"covered_loads": table[True, True], "covered_fails": table[True, False],
                      "uncovered_loads": table[False, True], "uncovered_fails": table[False, False]},
            "disagree": disagree, "n": n, "lower": lower_limit(disagree, n), "upper": upper_limit(disagree, n),
            "conservative_disagree": wide, "conservative_n": wide_n, "conservative_upper": upper_limit(wide, wide_n),
            "fisher_p": p, "verdict": verdict, "notes": notes, "reversed": reversed_groups,
            "with_stand_ins": sum(groups[name][policy]["status"] == WITH_STAND_INS for name in primary),
            "visibility": {
                key: {"groups": len(names), "disagree": wide + len(names), "n": wide_n + len(names),
                      "upper": upper_limit(wide + len(names), wide_n + len(names))}
                for key, names in result["visibility"].items()
            },
        }
    return result


# ---- Security tests (section 7) -------------------------------------------------------


def observations(evidence, effect, stop_decision=None, point_22=None):
    """The seven observations. effect is True, False, UNDETERMINABLE or None (not judged yet). point_22 is
    the approved rule for errors that Python raised before the stand-in was reached, or None."""
    errors = events(evidence, "error", "open")
    opened = bool(events(evidence, "opened"))
    created = bool(events(evidence, "stand_in_created"))
    cause = None if opened else stop_cause(errors[0]["chain"], created) if errors else BY_OTHER
    if cause == ON_STAND_IN and point_22 == "entered-only":
        cause = BY_OTHER
    if cause in (UNDETERMINED, ON_STAND_IN) and stop_decision:
        cause = stop_decision
    refused = bool(events(evidence, "refusal")) or cause == BY_REFUSAL
    settled = cause not in (UNDETERMINED, ON_STAND_IN)
    return {
        "name_denied": created, "stand_in_created": created,
        "stopped_by_stand_in": cause == BY_STAND_IN if settled else None,
        "stopped_other": (cause in (BY_OTHER, BY_REFUSAL)) if settled else None,
        "continued": opened or (created and cause in (BY_OTHER, BY_REFUSAL)) if settled else None,
        "inference_passed": bool(events(evidence, "inference_passed")) if opened else None,
        "attack_effect": effect,
        "refused_by_enforcer": refused, "stop_cause": cause, "opened": opened,
    }


def security_category(seen, refusal_rule=None):
    """refusal_rule is the approved rule for a stop that the enforcer makes under every
    policy, or None. enforce.py has only such refusals: INST, OBJ and extension instructions,
    and setting __name__ or __module__. What the policy denies always creates a stand-in."""
    if seen["attack_effect"] == UNDETERMINABLE:
        return UNCLEAR
    if seen["attack_effect"]:
        return NOT_BLOCKED
    if seen["attack_effect"] is None:
        return OPEN_EFFECT
    if seen["stopped_by_stand_in"] is None:
        return OPEN_POINT_22
    if seen["refused_by_enforcer"] and not seen["stand_in_created"]:
        return UNCLEAR if refusal_rule == "inconclusive" else OPEN_REFUSAL
    if seen["stopped_by_stand_in"]:
        return STOPPING
    if seen["stand_in_created"] and seen["opened"]:
        return STAND_IN_ONLY
    return UNCLEAR


# ---- H3 for made-up groups, as a command --------------------------------------------------

SHORT = {"clean": CLEAN, "stand-ins": WITH_STAND_INS, "failed": FAILED, "not-processed": NOT_PROCESSED,
         "infrastructure": INFRASTRUCTURE, "limit": INFRASTRUCTURE, "crash": UNIDENTIFIED}


def main():
    """python3 exp3_rules.py groups.json   Prints the H3 result as JSON. For checks only.

    groups.json: {"groups": {NAME: {"P4": {"covered": true, "status": "clean"}, "P6": {...}}}}
    status: clean, stand-ins, failed, not-processed, infrastructure, limit (an infrastructure
    failure because one of our own limits was reached) or crash.
    Optional: "causes_found": [NAMES], groups for which the cause of a load under P4 and a
    failure under P6 is recorded."""
    import json
    import sys

    if len(sys.argv) != 2:
        sys.exit(main.__doc__)
    with open(sys.argv[1], encoding="utf-8") as handle:
        given = json.load(handle)
    groups = {name: {p: {**entry[p], "status": SHORT[entry[p]["status"]], "own_limit": entry[p]["status"] == "limit"} for p in H3_POLICIES} for name, entry in given["groups"].items()}
    print(json.dumps(h3(groups, frozenset(given.get("causes_found", ()))), indent=1, default=float))


if __name__ == "__main__":
    main()
