"""Tests for Experiment 3 on made-up files with known answers.

    python3 -m unittest -v test_exp3

Every pickle is written here, byte by byte. The only "attack" creates one empty file in
the test's own temporary folder. The enforcer is test_exp3_double.py, not PickleBall's.
No model, no network, no container and no project data are used.
"""

import csv
import hashlib
import io
import itertools
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from contextlib import redirect_stdout
from fractions import Fraction as F
from pathlib import Path
from unittest import mock

import exp1
import exp2
import exp3
import exp3_rules as rules
import repro
import check_exp3
import exp3_inside
import exp3_report
import exp3_run
import exp3_settings
from exp3_run import DockerRunner, LocalRunner

HERE = Path(__file__).resolve().parent
L = "test_exp3_library"


def name(function, module=L):
    return b"c" + module.encode() + b"\n" + function.encode() + b"\n"


def text(value):
    return b"X" + len(value).to_bytes(4, "little") + value.encode()


def call(function, arguments=b""):
    return name(function) + b"(" + arguments + b"tR"


START, END = b"\x80\x02", b"."
UNUSED = name("Settings") + b"0"  # asks for a name, then drops it


def model(answer=b"K\x01", before=b""):
    return START + before + name("Model") + b")\x81}" + text("answer") + answer + b"sb" + END


def policy(names=(), invocations=()):
    return {("global", f"{L}.{n}") for n in names} | {("invocation", f"{L}.{n}") for n in invocations}


MODEL = policy(["Model"])


class Folder(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)

    def load(self, content, pairs=MODEL, adapter="fixture", file="file.bin", **options):
        path = self.folder / file
        path.write_bytes(content)
        policy_file = None
        if pairs is not None:
            policy_file = self.folder / "policy.json"
            policy_file.write_bytes(exp3.policy_bytes(pairs))
        request = {"file": path, "sha256": options.pop("sha256", hashlib.sha256(content).hexdigest()),
                   "adapter": adapter, "policy_file": policy_file, **options}
        evidence = LocalRunner(L, "test_exp3_double", extra_path=[HERE]).run(request)
        evidence["policy"] = None if pairs is None else "P"
        return evidence

    def outcome(self, content, pairs=MODEL, decide=lambda q: None, **options):
        return rules.file_outcome(self.load(content, pairs, **options), decide)


def yes(question, answer="yes"):
    return lambda q: {"decision": answer, "evidence": "recorded"} if q == question else None


class OneLoad(Folder):
    """Section 8: load categories, not tested, failed load. Amendment 1, C."""

    def test_clean_load(self):
        evidence = self.load(model())
        self.assertEqual(rules.file_outcome(evidence)[0], rules.CLEAN)
        (entered,), (left,) = (rules.events(evidence, k) for k in ("enforcer_enter", "enforcer_exit"))
        self.assertTrue(entered["matched"] and left["completed"])

    def test_load_with_stand_ins_counts_objects_and_names(self):
        evidence = self.load(model(before=UNUSED * 2 + name("make") + b"0"))
        self.assertEqual(rules.file_outcome(evidence)[0], rules.WITH_STAND_INS)
        names = [e["name"] for e in rules.events(evidence, "stand_in_created")]
        self.assertEqual(names, [f"{L}.Settings"] * 2 + [f"{L}.make"])
        self.assertEqual(evidence["printed_stand_ins"], 3)  # both ways of counting agree (F5)
        self.assertEqual(rules.events(evidence, "stand_in_invoked"), [])  # creation is not an invocation

    def test_denied_function_stops_the_load(self):
        evidence = self.load(START + call("make", b"K\x01") + END)
        status, reason, _ = rules.file_outcome(evidence)
        self.assertEqual(status, rules.FAILED)
        self.assertIn(rules.BY_STAND_IN, reason)
        self.assertEqual([e["operation"] for e in rules.events(evidence, "stand_in_invoked")], ["__getattr__"])

    def test_name_allowed_but_call_denied(self):
        evidence = self.load(START + call("make", b"K\x01") + END, policy(["make"]))
        self.assertEqual([e["operation"] for e in rules.events(evidence, "stand_in_invoked")], ["__call__"])
        self.assertEqual(rules.file_outcome(evidence)[0], rules.FAILED)

    def test_failed_inference_is_a_failed_load(self):
        status, reason, _ = self.outcome(model(b"N"))
        self.assertEqual(status, rules.FAILED)
        self.assertIn("inference failed", reason)

    def test_unsupported_instruction_is_a_failed_load(self):
        for content in (START + b"(i" + L.encode() + b"\nSettings\n.", START + b"(" + name("Settings") + b"o.", START + b"\x82\xc8."):
            status, reason, _ = self.outcome(content)
            self.assertEqual(status, rules.FAILED)
            self.assertIn(rules.BY_REFUSAL, reason)

    def test_forbidden_attribute_is_a_refusal(self):
        content = START + name("Model") + b")\x81}" + text("__name__") + b"K\x01sb."
        self.assertIn(rules.BY_REFUSAL, self.outcome(content)[1])

    def test_bypassed_enforcer_is_not_tested_even_if_the_file_opens(self):
        status, reason, _ = self.outcome(model(), adapter="bypass")
        self.assertEqual(status, rules.NOT_PROCESSED)
        self.assertIn("C pickle", reason)

    def test_unclear_evidence_stays_open_until_a_person_decides(self):
        for adapter in ("both", "copy", "removes"):
            status, _, question = self.outcome(model(), adapter=adapter)
            self.assertEqual((status, question), (rules.OPEN, "enforcer_processed"), adapter)
        self.assertEqual(self.outcome(model(), decide=yes("enforcer_processed"), adapter="copy")[0], rules.CLEAN)
        self.assertEqual(self.outcome(model(), decide=yes("enforcer_processed", "no"), adapter="copy")[0], rules.NOT_PROCESSED)

    def test_pytorch_zip_file_is_recognised_by_its_inner_pickle(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("model/data.pkl", model())
            archive.writestr("model/data/0", b"weights")
        self.assertEqual(self.outcome(buffer.getvalue())[0], rules.CLEAN)

    def test_crash_without_a_cause_is_not_an_enforcer_failure(self):
        allowed = policy(["crash"], ["crash"])
        evidence = self.load(START + call("crash") + END, allowed)
        self.assertEqual(rules.file_outcome(evidence)[0], rules.UNIDENTIFIED)
        self.assertTrue(rules.events(evidence, "enforcer_enter"))  # written before the crash
        evidence["container"] = {"OOMKilled": True}
        self.assertEqual(rules.file_outcome(evidence)[0], rules.INFRASTRUCTURE)

    def test_memory_error_waits_for_a_decision(self):
        content, allowed = START + call("run_out_of_memory") + END, policy(["run_out_of_memory"], ["run_out_of_memory"])
        self.assertEqual(self.outcome(content, allowed)[::2], (rules.OPEN, "external_cause"))
        self.assertEqual(self.outcome(content, allowed, yes("external_cause"))[0], rules.INFRASTRUCTURE)
        self.assertEqual(self.outcome(content, allowed, yes("external_cause", "no"))[0], rules.FAILED)

    def test_ordinary_error_during_loading_is_a_failed_load(self):
        self.assertEqual(self.outcome(START + call("fail") + END, policy(["fail"], ["fail"]))[0], rules.FAILED)

    def test_container_that_never_started(self):
        evidence = {"policy": "P4", "events": [], "start_error": "no space left", "container": {}, "exit_code": None}
        self.assertEqual(rules.file_outcome(evidence)[0], rules.INFRASTRUCTURE)

    def test_broken_environment_is_neither_failed_nor_skipped_silently(self):
        self.assertEqual(self.outcome(model(), adapter="broken")[::2], (rules.OPEN, "external_cause"))

    def test_changed_file_is_not_opened(self):
        evidence = self.load(model(), sha256="0" * 64)
        self.assertEqual(rules.events(evidence, "opened"), [])
        self.assertEqual(rules.file_outcome(evidence)[0], rules.OPEN)

    def test_without_a_policy(self):
        self.assertEqual(self.outcome(model(), None)[0], rules.LOADS)
        self.assertEqual(self.outcome(model(b"N"), None)[0], rules.FAILED)

    def test_enforcer_in_a_run_without_policy_is_refused(self):
        path = self.folder / "m"
        path.write_bytes(model())
        runner = LocalRunner(L, "test_exp3_double", plain_module="test_exp3_double", extra_path=[HERE])
        evidence = runner.run({"file": path, "sha256": hashlib.sha256(model()).hexdigest(), "adapter": "fixture", "policy_file": None})
        self.assertIn("against the plan", rules.events(evidence, "error")[0]["chain"][0]["message"])

    def test_timed_load_has_a_time_and_no_observer(self):
        evidence = self.load(model(), timing=True)
        self.assertGreater(rules.events(evidence, "opened")[0]["seconds"], 0)
        self.assertEqual(rules.events(evidence, "enforcer_enter"), [])


class StopCauses(Folder):
    """What stopped a load. The cases of point 22 must stay open."""

    def cause(self, evidence):
        return rules.stop_cause(rules.events(evidence, "error")[0]["chain"], bool(rules.events(evidence, "stand_in_created")))

    def test_calls_and_attributes(self):
        denied = START + name("Settings") + END
        self.assertEqual(self.cause(self.load(denied, adapter="uses", file="attribute")), rules.BY_STAND_IN)
        self.assertEqual(self.cause(self.load(START + call("make") + END)), rules.BY_STAND_IN)

    def test_copy_of_a_stand_in(self):
        """From Python 3.11 on it calls __getattr__ without end. The error can surface in the
        observer, but it still belongs to the stand-in."""
        evidence = self.load(START + name("Settings") + END, adapter="uses", file="copy")
        self.assertEqual(self.cause(evidence), rules.BY_STAND_IN)

    def test_proposed_rule_for_point_22(self):
        """With the proposed amendment, an error raised before the stand-in is another reason."""
        for file, expected in (("item", rules.BY_OTHER), ("attribute", rules.BY_STAND_IN), ("copy", rules.BY_STAND_IN)):
            evidence = self.load(START + name("Settings") + END, adapter="uses", file=file)
            self.assertEqual(rules.observations(evidence, False, None, "entered-only")["stop_cause"], expected, file)

    def test_python_errors_on_a_stand_in_are_not_classified(self):
        for file in ("item", "add", "keyword"):
            evidence = self.load(START + name("Settings") + END, adapter="uses", file=file)
            self.assertEqual(self.cause(evidence), rules.ON_STAND_IN, file)
            self.assertEqual(rules.events(evidence, "stand_in_invoked"), [], file)
            self.assertEqual(rules.security_category(rules.observations(evidence, False)), rules.OPEN_POINT_22)

    def test_making_an_object_of_a_stand_in_is_recorded_but_does_not_stop(self):
        evidence = self.load(START + name("Settings") + b")\x81" + END)
        self.assertEqual([e["operation"] for e in rules.events(evidence, "stand_in_invoked")], ["__new__"])
        self.assertTrue(rules.events(evidence, "opened"))

    def test_wrapped_error_keeps_its_cause_and_a_second_error_does_not(self):
        content = START + call("make") + END
        self.assertEqual(self.cause(self.load(content, adapter="wrapped")), rules.BY_STAND_IN)
        self.assertEqual(self.cause(self.load(content, adapter="fallback")), rules.UNDETERMINED)


class Security(Folder):
    """Section 7: seven observations and five categories, with a harmless marker file."""

    ATTACK = START + call("write_marker") + END

    def category(self, evidence, decision=None):
        return rules.security_category(rules.observations(evidence, evidence["marker_found"], decision))

    def test_marker_is_written_only_if_the_policy_allows_it(self):
        allowed = self.load(self.ATTACK, policy(["write_marker"], ["write_marker"]), marker="m")
        self.assertTrue(allowed["marker_found"])
        self.assertEqual(self.category(allowed), rules.NOT_BLOCKED)
        self.assertIn("open", {e["name"] for e in rules.events(allowed, "activity")})
        denied = self.load(self.ATTACK, marker="m")
        self.assertFalse(denied["marker_found"])
        self.assertEqual(self.category(denied), rules.STOPPING)

    def test_effect_decides_first(self):
        content = START + call("write_marker") + b"0" + call("make") + END
        evidence = self.load(content, policy(["write_marker"], ["write_marker"]), marker="m")
        self.assertEqual(self.category(evidence), rules.NOT_BLOCKED)
        self.assertTrue(rules.observations(evidence, True)["stopped_by_stand_in"])

    def test_a_refusal_under_every_policy_is_no_clean_policy_block(self):
        refused = START + b"(i" + L.encode() + b"\nwrite_marker\n."
        evidence = self.load(refused, marker="m")
        self.assertEqual(self.category(evidence), rules.OPEN_REFUSAL)  # no approved rule yet
        for content in (refused, START + b"\x82\xc8."):  # INST, also for an allowed name, and an extension code
            seen = rules.observations(self.load(content, policy(["write_marker"], ["write_marker"]), marker="m"), False)
            self.assertEqual((seen["refused_by_enforcer"], rules.security_category(seen, "inconclusive")), (True, rules.UNCLEAR))
        self.assertEqual(self.category(self.load(refused[:2] + UNUSED + refused[2:], marker="m")), rules.UNCLEAR)

    def test_stand_in_only(self):
        evidence = self.load(START + name("write_marker") + END, marker="m")
        self.assertEqual(self.category(evidence), rules.STAND_IN_ONLY)
        self.assertTrue(rules.observations(evidence, False)["continued"])

    def test_point_21_stop_for_another_reason_after_a_stand_in(self):
        evidence = self.load(START + UNUSED + call("fail") + END, policy(["fail"], ["fail"]), marker="m")
        seen = rules.observations(evidence, False)
        self.assertEqual(self.category(evidence), rules.UNCLEAR)
        self.assertTrue(seen["continued"] and seen["stopped_other"] and seen["stand_in_created"])
        self.assertFalse(seen["stopped_by_stand_in"])

    def test_unrelated_crash_and_harmless_open_are_inconclusive(self):
        crash = self.load(START + call("crash") + END, policy(["crash"], ["crash"]), marker="m")
        self.assertEqual(self.category(crash), rules.UNCLEAR)
        self.assertEqual(self.category(self.load(model(), marker="m")), rules.UNCLEAR)

    def test_effect_that_nobody_can_determine_is_inconclusive(self):
        evidence = self.load(START + call("write_marker") + END, marker="m")
        self.assertEqual(rules.security_category(rules.observations(evidence, rules.UNDETERMINABLE)), rules.UNCLEAR)

    def test_effect_that_was_not_determined_is_not_read_as_none(self):
        evidence = self.load(self.ATTACK)
        self.assertEqual(self.category(evidence), rules.OPEN_EFFECT)


class ControlledTests(Folder):
    """The recorder for point 22, on the made-up enforcer only."""

    def test_records_without_a_conclusion(self):
        out = self.folder / "operations.csv"
        done = subprocess.run([sys.executable, HERE / "exp3_controlled_tests.py", "--test-data", "test_exp3_double", "--out", out],
                              capture_output=True, text=True, cwd=HERE, env={"EXP3_TEST_POLICIES": str(self.folder)})
        self.assertNotEqual(done.returncode, 0)  # the made-up enforcer needs a policy file
        (self.folder / "policy.json").write_bytes(exp3.policy_bytes(set()))
        done = subprocess.run([sys.executable, HERE / "exp3_controlled_tests.py", "--test-data", "test_exp3_double", "--out", out],
                              capture_output=True, text=True, cwd=HERE, env={"EXP3_TEST_POLICIES": str(self.folder)})
        self.assertIn("the policy file must be", done.stderr)
        (self.folder / "policy.json").write_text(subprocess.run(
            [sys.executable, HERE / "exp3_controlled_tests.py", "--print-policy"], capture_output=True, text=True).stdout)
        done = subprocess.run([sys.executable, HERE / "exp3_controlled_tests.py", "--test-data", "test_exp3_double", "--out", out],
                              capture_output=True, text=True, cwd=HERE, env={"EXP3_TEST_POLICIES": str(self.folder)})
        self.assertEqual(done.returncode, 0, done.stderr)
        with open(out, newline="") as handle:
            rows = {r["operation"]: r for r in csv.DictReader(handle)}
        seen = lambda name_: (rows[name_]["stand_in_functions_run"], rows[name_]["stopped"], rows[name_]["error"])
        self.assertEqual(seen("creation only"), ("", "no", ""))
        self.assertEqual(seen("NEWOBJ"), ("__new__", "no", ""))
        self.assertEqual(seen("call with an argument"), ("__call__", "yes", "Exception"))
        self.assertEqual(seen("call with a keyword"), ("", "yes", "TypeError"))
        self.assertEqual(seen("add"), ("", "yes", "TypeError"))
        self.assertEqual(seen("bool"), ("", "no", ""))
        self.assertEqual(seen("with"), ("", "yes", "TypeError") if sys.version_info >= (3, 11) else ("", "yes", "AttributeError"))
        self.assertEqual(seen("REDUCE, name allowed and call not"), ("__call__", "yes", "Exception"))
        self.assertEqual([seen(n)[1:] for n in ("INST with an allowed name", "OBJ with an allowed name", "extension code")], [("yes", "Exception")] * 3)
        self.assertEqual(rows["OBJ with an allowed name"]["stand_ins_created"], "0")
        self.assertFalse({"category", "classification", "invocation"} & set(next(iter(rows.values()))))

    def test_real_enforcer_needs_its_container(self):
        done = subprocess.run([sys.executable, HERE / "exp3_controlled_tests.py", "--approved-run", "--out", self.folder / "x"],
                              capture_output=True, text=True)
        self.assertIn("STOPPED", done.stderr)


class Models(unittest.TestCase):
    """Models with several files, retries (point 19) and the check without a policy."""

    def test_several_files(self):
        c, s, f, n, i, u = rules.CLEAN, rules.WITH_STAND_INS, rules.FAILED, rules.NOT_PROCESSED, rules.INFRASTRUCTURE, rules.UNIDENTIFIED
        for files, expected in (
            ([c, c], c), ([c, s], s), ([c, n], n), ([n, f], f), ([f, i], i), ([f, u], u), ([c, rules.OPEN], rules.OPEN),
        ):
            self.assertEqual(rules.model_status(files), expected, files)

    def test_retries_under_a_policy(self):
        i = rules.INFRASTRUCTURE
        for statuses, addressed, expected in (
            ([], None, "retry"), ([rules.FAILED], None, "done"), ([rules.UNIDENTIFIED], "yes", "done"),
            ([i], None, "wait"), ([i], "yes", "retry"), ([i], "no", "done"), ([i, i], "yes", "retry"),
            ([i, i, i], "yes", "done"), ([i, rules.CLEAN], None, "done"), ([rules.OPEN], None, "wait"),
        ):
            self.assertEqual(rules.next_step(statuses, addressed), expected, statuses)

    def test_retries_without_a_policy(self):
        i, f, ok = rules.INFRASTRUCTURE, rules.FAILED, rules.LOADS
        for statuses, addressed, expected in (
            ([], None, "retry"), ([ok], None, "done"), ([f], None, "retry"), ([f, ok], None, "done"), ([f, f], None, "done"),
            ([i], None, "wait"), ([i, i], "yes", "retry"), ([i, i, i], "yes", "done"), ([i, f], None, "retry"),
            ([f, i], "yes", "retry"), ([f, i, f], None, "done"), ([i], "no", "done"),
        ):
            self.assertEqual(rules.next_step_without_policy(statuses, addressed), expected, statuses)


class Statistics(unittest.TestCase):
    def test_limits_against_known_values(self):
        for k, n, upper in ((0, 6, .39), (0, 60, .049), (1, 60, .077), (0, 149, .020)):  # table in section 8
            self.assertAlmostEqual(rules.upper_limit(k, n), upper, delta=.0051 if n == 6 else .0006)
        self.assertAlmostEqual(rules.upper_limit(0, 29), 1 - .05 ** (1 / 29), places=12)
        self.assertAlmostEqual(rules.lower_limit(10, 10), .05 ** .1, places=12)
        self.assertEqual((rules.lower_limit(0, 5), rules.upper_limit(5, 5), rules.upper_limit(0, 0)), (0, 1, None))

    def test_exact_comparison_agrees_with_the_shown_limit(self):
        for n in range(1, 90):
            for k in range(n + 1):
                self.assertEqual(rules.upper_below_tolerance(k, n), rules.upper_limit(k, n) < .1, (k, n))
                self.assertEqual(rules.lower_above_tolerance(k, n), rules.lower_limit(k, n) > .1, (k, n))

    def test_disagreements_allowed_in_section_8(self):
        allowed = lambda n: max((k for k in range(n + 1) if rules.upper_below_tolerance(k, n)), default=None)
        self.assertEqual([allowed(n) for n in (28, 29, 46, 60, 61, 76)], [None, 0, 1, 1, 2, 3])
        self.assertEqual(min(k for k in range(62) if rules.lower_above_tolerance(k, 61)), 11)
        self.assertAlmostEqual(float(rules.binomial_at_most(2, 61, F(1, 10))), .049, delta=.0005)

    def test_fisher(self):
        self.assertEqual(rules.fisher_greater(3, 1, 1, 3), F(17, 70))  # Fisher's tea tasting
        self.assertEqual(rules.fisher_greater(4, 0, 0, 4), F(1, 70))
        self.assertEqual(rules.fisher_greater(5, 2, 0, 0), 1)  # nothing uncovered
        self.assertEqual(rules.fisher_greater(0, 3, 3, 0), 1)

    def test_chance_of_support_in_section_8(self):
        """Recomputes the sample-size table from the rules that this code applies."""
        table = {29: (43, 53, 56), 46: (69, 76, 77), 60: (63, 66, 66), 61: (83, 88, 88), 76: (90, 93, 93)}
        pmf = lambda n, k, p: math.comb(n, k) * p**k * (1 - p) ** (n - k)
        for n, row in table.items():
            for share, expected in zip((.05, .10, .20), row):
                chance = 0
                for uncovered in range(n + 1):
                    for x in range(min(4, n - uncovered + 1)):  # covered but failed
                        for y in range(min(4 - x, uncovered + 1)):  # uncovered but loaded
                            if rules.upper_below_tolerance(x + y, n) and rules.fisher_greater(
                                n - uncovered - x, x, y, uncovered - y) < rules.ERROR_LEVEL:
                                chance += pmf(n, uncovered, share) * pmf(n - uncovered, x, .02) * pmf(uncovered, y, .02)
                self.assertAlmostEqual(100 * chance, expected, delta=.6, msg=(n, share))


def groups(good=0, blocked=0, wrong=0, unprocessed=0, infrastructure=0, unidentified=0):
    """Made-up groups with the same outcome under P4 and P6."""
    kinds = ((good, rules.CLEAN, True), (blocked, rules.FAILED, False), (wrong, rules.CLEAN, False),
             (unprocessed, rules.NOT_PROCESSED, True), (infrastructure, rules.INFRASTRUCTURE, True), (unidentified, rules.UNIDENTIFIED, True))
    states = [(status, cover) for number, status, cover in kinds for _ in range(number)]
    return {f"g{i:03d}": {p: {"status": s, "covered": c} for p in ("P4", "P6")} for i, (s, c) in enumerate(states)}


class H3(unittest.TestCase):
    def verdicts(self, *arguments, **counts):
        result = rules.h3(groups(**counts), *arguments)
        return result, [result["policies"][p]["verdict"] for p in ("P4", "P6")]

    def test_supported(self):
        result, verdicts = self.verdicts(good=53, blocked=6, wrong=2)
        self.assertEqual(verdicts, [rules.SUPPORTED] * 2)
        self.assertEqual((result["policies"]["P4"]["disagree"], result["policies"]["P4"]["n"]), (2, 61))

    def test_three_disagreements_of_61_are_inconclusive_and_eleven_refute(self):
        self.assertEqual(self.verdicts(good=52, blocked=6, wrong=3)[1][0], rules.INCONCLUSIVE)
        self.assertEqual(self.verdicts(good=45, blocked=6, wrong=10)[1][0], rules.INCONCLUSIVE)
        self.assertEqual(self.verdicts(good=44, blocked=6, wrong=11)[1][0], rules.NOT_SUPPORTED)

    def test_no_uncovered_model_is_inconclusive(self):
        result, verdicts = self.verdicts(good=61)
        self.assertEqual(verdicts[0], rules.INCONCLUSIVE)
        self.assertIn("no uncovered model to compare", result["policies"]["P4"]["notes"])

    def test_safeguard(self):
        result, verdicts = self.verdicts(good=55, blocked=6, unprocessed=3)
        p4 = result["policies"]["P4"]
        self.assertEqual((p4["disagree"], p4["n"], p4["conservative_disagree"], p4["conservative_n"]), (0, 61, 3, 64))
        self.assertEqual(verdicts[0], rules.INCONCLUSIVE)
        self.assertEqual(self.verdicts(good=55, blocked=6, unprocessed=2)[1][0], rules.SUPPORTED)

    def test_infrastructure_failures_are_in_neither_rate(self):
        result, verdicts = self.verdicts(good=55, blocked=6, infrastructure=3, unidentified=2)
        p4 = result["policies"]["P4"]
        self.assertEqual((p4["n"], p4["conservative_n"], result["fixed"]), (61, 61, 66))
        self.assertEqual((len(result["infrastructure"]), len(result["unidentified"])), (3, 2))
        self.assertEqual(verdicts[0], rules.SUPPORTED)  # Amendment 1, E changes no verdict
        self.assertEqual((p4["visibility"]["left_out"]["disagree"], p4["visibility"]["left_out"]["n"]), (5, 66))
        self.assertEqual((p4["visibility"]["affected"]["disagree"], p4["visibility"]["affected"]["n"]), (2, 63))

    def limited(self, **counts):
        made = groups(**counts)
        for group in made.values():
            for entry in group.values():
                entry["own_limit"] = entry["status"] == rules.INFRASTRUCTURE
        return made

    def test_second_result_counts_our_own_limits_as_failures(self):
        """The example of the separate check: covered models that hang only under the enforcer."""
        for hang, expected in ((2, rules.SUPPORTED), (3, rules.INCONCLUSIVE)):
            result = rules.h3(self.limited(good=52 - hang + 3, blocked=6, infrastructure=hang))
            first, second = result["policies"]["P4"], result["limits_as_failed"]["policies"]["P4"]
            self.assertEqual((first["disagree"], first["n"], first["verdict"]), (0, 61 - hang, rules.SUPPORTED))
            self.assertEqual((second["disagree"], second["n"], second["verdict"]), (hang, 61, expected))
            self.assertEqual(result["limits_as_failed"]["verdicts_differ"], [] if hang == 2 else ["P4", "P6"])

    def test_second_result_puts_back_only_our_own_limits(self):
        made = self.limited(good=5, infrastructure=4)
        names = sorted(made)[5:]
        made[names[0]]["P6"]["own_limit"] = False  # another cause under P6
        made[names[1]]["P6"]["status"] = rules.UNIDENTIFIED
        made[names[2]]["P6"]["status"] = rules.NOT_PROCESSED
        result = rules.h3(made)
        second = result["limits_as_failed"]
        self.assertEqual((second["put_back"], second["unprocessed"], len(second["primary"])), (names[2:], [names[2]], 6))
        self.assertEqual((result["policies"]["P4"]["n"], second["policies"]["P4"]["conservative_disagree"]), (5, 2))

    def test_a_limit_under_p6_only_needs_a_recorded_cause(self):
        made = self.limited(good=54, blocked=7)
        made["g000"]["P6"].update(status=rules.INFRASTRUCTURE, own_limit=True)
        verdicts = [rules.h3(made, found)["limits_as_failed"]["policies"]["P6"]["verdict"] for found in ((), {"g000"})]
        self.assertEqual(verdicts, [rules.INCONCLUSIVE, rules.SUPPORTED])

    def test_order_of_precedence_when_one_policy_has_each_problem(self):
        made = groups(good=5)
        made["g000"]["P4"]["status"], made["g000"]["P6"]["status"] = rules.NOT_PROCESSED, rules.INFRASTRUCTURE
        made["g001"]["P6"]["status"] = rules.NOT_PROCESSED
        result = rules.h3(made)
        self.assertEqual((result["infrastructure"], result["unprocessed"], len(result["primary"])), (["g000"], ["g001"], 3))
        for policy_name in ("P4", "P6"):  # one unprocessed group counts for both policies
            self.assertEqual(result["policies"][policy_name]["conservative_disagree"], 1)

    def test_loads_under_p4_but_not_p6(self):
        made = groups(good=54, blocked=7)
        made["g000"]["P6"]["status"] = rules.FAILED
        result = rules.h3(made)
        self.assertEqual([result["policies"][p]["verdict"] for p in ("P4", "P6")], [rules.SUPPORTED, rules.INCONCLUSIVE])
        self.assertEqual(rules.h3(made, {"g000"})["policies"]["P6"]["verdict"], rules.SUPPORTED)

    def test_stand_ins_count_as_loading_and_stay_visible(self):
        made = groups(good=55, blocked=6)
        made["g000"]["P4"]["status"] = rules.WITH_STAND_INS
        p4 = rules.h3(made)["policies"]["P4"]
        self.assertEqual((p4["with_stand_ins"], p4["disagree"]), (1, 0))

    def test_small_sample_rule_changes_nothing_unless_it_is_adopted(self):
        made = groups(good=3, wrong=3)
        plain, adopted = (rules.h3(made, frozenset(), *rule)["policies"]["P4"] for rule in ((), ("inconclusive-below-29",)))
        self.assertEqual((plain["verdict"], adopted["verdict"], adopted["registered_verdict"]),
                         (rules.NOT_SUPPORTED, rules.INCONCLUSIVE, rules.NOT_SUPPORTED))
        at_29 = groups(good=20, wrong=9)
        self.assertEqual(rules.h3(at_29, frozenset(), "inconclusive-below-29")["policies"]["P4"]["verdict"], rules.NOT_SUPPORTED)

    def test_open_status_and_empty_sample(self):
        made = groups(good=1)
        made["g000"]["P4"]["status"] = rules.OPEN
        with self.assertRaises(ValueError):
            rules.h3(made)
        self.assertEqual(rules.h3({})["policies"]["P4"]["verdict"], rules.INCONCLUSIVE)


class Docker(Folder):
    """The container command and what the host makes of the reply. No container is started here:
    test_exp3_containers.py does that."""

    LIMITS = {"memory": "8g", "pids": 256, "cpus": 2, "disk": "1g", "seconds": 600}

    def setUp(self):
        super().setUp()
        self.request = {"file": self.folder / "m.bin", "sha256": "0" * 64, "adapter": "flair", "policy_file": self.folder / "p.json",
                        "image": "pilot-flair", "marker": "/tmp/marker"}

    def test_isolation(self):
        create = DockerRunner(self.LIMITS).create_command(self.request, self.folder / "job.json", "sha256:abc")
        value = lambda option: create[create.index(option) + 1]
        self.assertEqual([value(o) for o in ("--network", "--cap-drop", "--security-opt", "--user", "--pull")],
                         ["none", "ALL", "no-new-privileges", "10001:10001", "never"])
        self.assertIn("--read-only", create)
        self.assertEqual((value("--memory"), value("--memory-swap"), value("--pids-limit"), value("--cpus")), ("8g", "8g", "256", "2"))
        self.assertTrue(all("size=1g" in create[i + 1] for i, part in enumerate(create) if part == "--tmpfs"))
        mounts = [create[i + 1] for i, part in enumerate(create) if part == "--mount"]
        self.assertTrue(mounts and all(m.endswith(",readonly") for m in mounts))
        self.assertTrue(any("target=/root/policies/policy.json" in m for m in mounts))
        self.assertFalse({"--privileged", "-v", "--volume", "--pid", "--device", "--cap-add"} & set(create))

    def outcome(self, *lines, state=None, **changes):
        found = exp3_run.evidence_from(*exp3_run.read_stream([json.dumps(x).encode() for x in lines], None), self.LIMITS)
        return rules.file_outcome({**found, "policy": "P4", "container": state or {}, **changes})

    REPORT = {"kind": "report", "exit_code": -9, "timed_out": False, "output_end": "", "printed_stand_ins": 0, "marker_found": None}

    def test_memory_limit_is_an_infrastructure_failure(self):
        self.assertEqual(self.outcome(self.REPORT, state={"OOMKilled": True})[0], rules.INFRASTRUCTURE)
        self.assertEqual(self.outcome({**self.REPORT, "memory_kills": 1})[0], rules.INFRASTRUCTURE)
        self.assertEqual(self.outcome({**self.REPORT, "memory_kills": 0})[0], rules.UNIDENTIFIED)
        self.assertEqual(self.outcome()[0], rules.UNIDENTIFIED)  # the report itself is missing

    def test_time_limit_stays_open_until_a_rule_is_approved(self):
        report = {**self.REPORT, "timed_out": True}
        self.assertEqual(self.outcome(report)[::2], (rules.OPEN, "time_limit_rule"))
        found = {**exp3_run.evidence_from([], report, "", self.LIMITS), "policy": "P4"}
        self.assertEqual(rules.file_outcome(found, time_limit="infrastructure")[0], rules.INFRASTRUCTURE)

    def test_missing_image_starts_nothing(self):
        runner = DockerRunner(self.LIMITS)
        with mock.patch.object(runner, "docker", return_value=subprocess.CompletedProcess([], 1, "", "No such image")) as docker:
            evidence = runner.run(self.request)
        self.assertEqual(rules.file_outcome({**evidence, "policy": "P4"})[0], rules.INFRASTRUCTURE)
        self.assertEqual(docker.call_count, 1)

    def test_limits_must_be_set_and_sensible(self):
        for changes in ({"memory": None}, {"memory": "0"}, {"disk": "-1"}, {"seconds": 0}, {"pids": -1}, {"cpus": 0}):
            with self.assertRaises(ValueError, msg=changes):
                DockerRunner({**self.LIMITS, **changes})
        with self.assertRaises(ValueError):
            DockerRunner({"memory": "8g"})

    def test_unreadable_lines_and_too_much_output(self):
        events, report, others = exp3_run.read_stream([b'{"kind": "event", "value": {"event": "start"}}\n', b"noise\n", b"[1]\n", b'{"kind": "ev'], None)
        self.assertEqual((len(events), report, "noise" in others), (1, None, True))
        stopped = []
        with mock.patch.object(exp3_run, "OUTPUT_LIMIT", 10):
            exp3_run.read_stream([b"x" * 20, b"y"], stopped.append)
        self.assertEqual(len(stopped), 1)

    def test_two_reports_or_a_line_after_the_report_are_not_used(self):
        event = b'{"kind": "event", "value": {"event": "end", "phase": "open"}}\n'
        report = json.dumps(self.REPORT).encode() + b"\n"
        for lines in ([event, report, report], [report, event]):
            events, found, others = exp3_run.read_stream(lines, None)
            self.assertEqual((events, found, others.startswith("NOT USED")), ([], None, True))
        self.assertEqual(self.outcome(self.REPORT, self.REPORT)[0], rules.UNIDENTIFIED)

    def test_lines_of_the_worker(self):
        lines = exp3_inside.Lines()
        self.assertEqual(list(lines.feed(b"a\nb")), [b"a"])
        self.assertEqual(list(lines.feed(b"c\n")), [b"bc"])
        self.assertEqual(list(lines.feed(b"x" * (exp3_inside.LINE_LIMIT + 1))) + list(lines.feed(b"tail\nnext\n")), [None, b"next"])


# Twelve made-up repositories of six publishers. Every model needs Model. By hand:
#   pubE also names Settings, which it never uses: uncovered by P4 and P6, loads with a stand-in.
#   pubF also calls make. Only the made-up analyzer (P5) allows it: P4 fails, P6 loads.
#   pubA's first candidate in the fixed order fails without a policy, so the second is used.
PUBLISHERS = "ABCDEF"


def repositories():
    result = {}
    for letter in PUBLISHERS:
        content, wanted = model(), {"globals": [f"{L}.Model"], "invocations": []}
        if letter == "E":
            content, wanted = model(before=UNUSED), {"globals": [f"{L}.Model", f"{L}.Settings"], "invocations": []}
        if letter == "F":
            content = model(before=call("make", b"K\x01") + b"0")
            wanted = {"globals": [f"{L}.Model", f"{L}.make"], "invocations": [f"{L}.make"]}
        for number in "12":
            result[f"pub{letter}/{letter.lower()}{number}"] = (content, wanted)
    first = min(("pubA/a1", "pubA/a2"), key=exp3.selection_hash)
    result[first] = (model(b"N"), result[first][1])
    return result


class Pipeline(Folder):
    """All steps on made-up files, in plain processes."""

    def setUp(self):
        super().setUp()
        self.pilot = self.folder / "pilot"
        for name_ in ("data/exp2", "policies/p2", "policies/p3", "policies/p5"):
            (self.pilot / name_).mkdir(parents=True)
        self.repositories = repositories()
        self.write_inputs()
        config = {"libraries": {"flair": {"adapter": "fixture", "versions": {}, "enforcer_image": "e", "control_image": "c"}}}
        (self.pilot / "data/exp3_config.json").write_text(json.dumps(config))
        (self.pilot / "policies/p1_core.json").write_bytes(exp3.policy_bytes(policy([], ["none"])))
        for folder, names in (("p2", ["Model", "make"]), ("p3", ["Model"]), ("p5", ["make"])):
            self.generated(folder, policy(names, set(names) & {"make"}))
        self.runner = LocalRunner(L, "test_exp3_double", extra_path=[HERE])

    def generated(self, folder, pairs):
        """A policy folder as exp2_policies.py leaves it. pairs is None for a missing policy."""
        path = self.pilot / f"policies/{folder}/flair.json"
        entry = {"status": "missing"}
        path.unlink(missing_ok=True)
        if pairs is not None:
            path.write_bytes(exp3.policy_bytes(pairs))
            entry = {"status": "generated", "policy_sha256": exp1.sha256(path.read_bytes())}
        core = exp1.sha256((self.pilot / "policies/p1_core.json").read_bytes())
        (path.parent / "generation.json").write_text(json.dumps(
            {"status": "test", "nothing_else_changed": True, "core_sha256": core, "libraries": {"flair": entry}}))

    def write_inputs(self):
        rows = []
        for repository, (content, wanted) in self.repositories.items():
            path = self.pilot / "models" / exp3.slug(repository) / "pytorch_model.bin"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            rows.append({"test_case": "flair", "repository": repository, "revision": "1" * 40, "file": "pytorch_model.bin",
                         "sha256": hashlib.sha256(content).hexdigest(), "complete": True, **wanted})
        (self.pilot / exp3.TRACES).write_text("".join(json.dumps(r) + "\n" for r in rows))
        (self.pilot / exp3.LINKS).write_bytes(exp1.csv_bytes(exp3.LINK_HEADER, []))

    def step(self, *commands, runner=None, stage=None, more=()):
        out = io.StringIO()
        with redirect_stdout(out):
            for command in commands:
                exp3.main([command, "--test-data", "--pilot", str(self.pilot), "--security-files", str(self.folder),
                           *(("--stage", stage) if stage else ()), *more], runner or self.runner)
        return out.getvalue()

    def rows(self, file):
        with open(self.pilot / file, newline="") as handle:
            return list(csv.DictReader(handle))

    def review(self, *rows):
        (self.pilot / "data/exp3_reviews.csv").write_bytes(exp1.csv_bytes(exp3.REVIEW_HEADER, [(*r, "seen in the record", "tester") for r in rows]))

    def security(self, *tests):
        body = []
        for test, kind, content, marker in tests:
            (self.folder / test).write_bytes(content)
            body.append((test, kind, "flair", "pickle", test, hashlib.sha256(content).hexdigest(), "puba", marker, "writes a marker file", "made up"))
        (self.pilot / "data/security_tests.csv").write_bytes(exp1.csv_bytes(exp3.SECURITY_HEADER, body))

    def test_whole_run(self):
        self.security(("attack", "malicious", Security.ATTACK, "m"), ("doubtful", "disputed", START + name("write_marker") + END, "m"))
        self.step("sample", "select", "policies", "load", "time", "security", "report")
        first = min(("pubA/a1", "pubA/a2"), key=exp3.selection_hash)
        (skip,) = self.rows("data/h3_skips.csv")
        self.assertEqual((skip["repository"], skip["reason"]), (first, exp3.NOT_PASSING))
        selected = {r["group"]: r["repository"] for r in self.rows("data/h3_selection.csv")}
        self.assertEqual(len(selected), 6)
        self.assertNotIn(first, selected.values())

        status = {(r["group"], r["policy"]): r["status"] for r in self.rows("results/exp3/loads.csv") if r["policy"] != "none"}
        self.assertEqual({p: status["pube", p] for p in ("P4", "P6")}, dict.fromkeys(("P4", "P6"), rules.WITH_STAND_INS))
        self.assertEqual((status["pubf", "P4"], status["pubf", "P6"]), (rules.FAILED, rules.CLEAN))
        self.assertEqual({status[f"pub{x}", "P1"] for x in "abcdef"}, {rules.FAILED})
        cover = {(r["group"], r["policy"]): r["covered"] for r in self.rows("results/exp3/coverage.csv")}
        self.assertEqual([cover[g, p] for g in ("puba", "pube", "pubf") for p in ("P4", "P6")], ["yes", "yes", "no", "no", "no", "yes"])

        result = json.loads((self.pilot / "results/exp3/h3.json").read_text())
        tables = {p: tuple(result["policies"][p]["table"][k] for k in ("covered_loads", "covered_fails", "uncovered_loads", "uncovered_fails")) for p in ("P4", "P6")}
        self.assertEqual(tables, {"P4": (4, 0, 1, 1), "P6": (5, 0, 1, 0)})
        self.assertEqual({r["verdict"] for r in result["policies"].values()}, {rules.INCONCLUSIVE})

        kinds = {(r["test"], r["policy"]): r["category"] for r in self.rows("results/exp3/security.csv")}
        self.assertEqual({kinds["attack", p] for p in rules.POLICIES}, {rules.STOPPING})
        self.assertEqual({kinds["doubtful", p] for p in rules.POLICIES}, {rules.STAND_IN_ONLY})
        summary = (self.pilot / "results/exp3/summary.md").read_text()
        for part in ("TEST OUTPUT", "in no total of the other classes", "support is impossible", "provisional until point 22"):
            self.assertIn(part, summary)
        malicious = summary.split("### Class: malicious")[1].split("### ")[0]
        self.assertIn("| P1 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |", malicious)  # the disputed file is not counted here
        times = [r for r in self.rows("results/exp3/load_times.csv") if r["policy"] == "none"]
        self.assertEqual({r["loads"] for r in times}, {"10"})

        self.assertEqual(check_exp3.main(["--pilot", str(self.pilot)]), 0)  # the second calculation
        self.assertEqual(repro.verify(self.pilot, "exp3")[0], [])
        self.assertTrue(repro.read_manifest(self.pilot)["experiments"]["exp3"]["test_data"])

        before = {n: (self.pilot / "results/exp3" / n).read_bytes() for n in ("summary.md", "loads.csv", "h3.json", "security.csv")}
        self.step("load", "report")  # nothing is loaded twice, and the report repeats exactly
        for name_, content in before.items():
            self.assertEqual((self.pilot / "results/exp3" / name_).read_bytes(), content, name_)

    def test_report_is_pending_until_there_are_results(self):
        for value in ("registered", "exploratory"):  # the template follows the settings
            (self.pilot / "data/exp3").mkdir(exist_ok=True)
            (self.pilot / "data/exp3/settings.json").write_text(json.dumps({"settings": {"h3_status": {"value": value}}}))
            page = self.folder / f"{value}.md"
            exp3_report.main(["template", "--pilot", str(self.pilot), "--out", str(page)])
            self.assertEqual(page.read_text(), exp3_report.report(exploratory=value == "exploratory"))
        (self.pilot / "data/exp3/settings.json").unlink()
        template = (self.folder / "registered.md").read_text()
        for line in template.splitlines():  # every result cell of the template is empty of numbers
            cells = [c.strip() for c in line.split("|")[2:-1]]
            if line.startswith("| ") and cells and cells[0] not in ("Value", "No policy", "P4", "Group") and set(cells) != {"---"}:
                self.assertEqual(set(cells), {exp3_report.PENDING}, line)
        with self.assertRaisesRegex(exp1.Stop, "no result"):
            exp3_report.checked(self.pilot, self.folder, True)

        self.security(("attack", "malicious", Security.ATTACK, "m"))
        self.step("sample", "select", "policies", "load", "time", "security", "report")
        copy = self.folder / "copy"
        shutil.copytree(self.pilot, copy)
        filled = self.folder / "filled.md"
        exp3_report.main(["fill", "--test-data", "--pilot", str(self.pilot), "--repeat", str(copy), "--out", str(filled)])
        text_ = filled.read_text()
        self.assertEqual(text_.count(exp3_report.PENDING), 1)  # deviations are written by a person
        self.assertEqual(re.findall("^## .*", text_, re.M), re.findall("^## .*", template, re.M))
        for part in (exp3_report.MARK, "| D, groups that disagree | 1 of 6 | 1 of 6 |", "| Covered and loads | 4 | 5 |", "| P4 | pube | pubE/",
                     "| clean load | 0 | 4 | 5 |", "| Load-stopping denial | 1 | 1 |"):
            self.assertIn(part, text_)
        with self.assertRaisesRegex(exp1.Stop, "made-up data"):
            exp3_report.checked(self.pilot, copy, False)
        (copy / "results/exp3/h3.json").write_text("{}")
        with self.assertRaisesRegex(exp1.Stop, "another h3.json"):
            exp3_report.checked(self.pilot, copy, True)
        (self.pilot / "results/exp3/h3.json").write_text("{}")
        with self.assertRaisesRegex(exp1.Stop, "changed after the run"):
            exp3_report.checked(self.pilot, copy, True)

    def test_infrastructure_failure_waits_then_retries_the_same_model(self):
        self.step("sample", "select", "policies")
        broken, count = "pubB", []
        selected = next(r["repository"] for r in self.rows("data/h3_selection.csv") if r["group"] == "pubb")

        class Failing:
            def run(inner, request):
                if broken in str(request["file"]) and "P4" in str(request["policy_file"]) and len(count) < 3:
                    count.append(request["file"])
                    return {"events": [], "start_error": "disk full", "container": {}, "exit_code": None, "limits": {}, "output_end": "", "printed_stand_ins": None}
                return self.runner.run(request)

        base = f"load/{exp3.slug('P4')}/{exp3.slug(selected)}"
        self.assertIn("cause_addressed? (the container did not run: disk full)", self.step("load", runner=Failing()))
        with self.assertRaisesRegex(exp1.Stop, "points are open"):
            self.step("report")
        self.review((f"{base}/attempt-1", "cause_addressed", "yes"), (f"{base}/attempt-2", "cause_addressed", "yes"))
        self.assertIn("All loads are done", self.step("load", runner=Failing()))
        self.assertEqual((len(count), len(set(count))), (3, 1))  # three attempts, one file, no replacement
        self.step("report")
        entry = next(r for r in self.rows("results/exp3/h3_groups.csv") if r["group"] == "pubb")
        self.assertEqual((entry["counted_as"], entry["status_p4"], entry["status_p6"]), ("infrastructure", rules.INFRASTRUCTURE, rules.CLEAN))
        failures = self.rows("results/exp3/infrastructure_failures.csv")
        self.assertEqual([f["attempt_status"] for f in failures], ["retried", "retried", "final"])

    def test_time_limit_is_retried_with_a_raised_limit_and_shown_twice(self):
        """Amendment 6, B and G.3: a load that our limit stops stays out of the registered
        result and counts as failed in the second one."""
        self.step("sample", "select", "policies")
        chosen = {r["group"]: r["repository"] for r in self.rows("data/h3_selection.csv")}
        config = json.loads((self.pilot / "data/exp3_config.json").read_text())
        limits = {"memory": "1g", "disk": "1g", "pids": 64, "cpus": 1, "seconds": 60}
        (self.pilot / "data/exp3_config.json").write_text(json.dumps({**config, "limits": limits}))
        asked = []

        class Slow:
            def run(inner, request):
                found = self.runner.run(request)
                if exp3.slug(chosen["pubb"]) in str(request["file"]) and "P4" in str(request["policy_file"]):
                    asked.append((request["limits"] or limits)["seconds"])
                    found.update(events=[], timed_out=True, limits=request["limits"] or limits)
                return found

        settings = {n: {"value": v} for n, v in exp3_settings.test_values(time_limit_rule="infrastructure").items() if v}
        (self.pilot / "data/exp3").mkdir()
        (self.pilot / exp3_settings.FILE).write_text(json.dumps({"status": "TEST", "settings": settings}))
        self.assertIn("stopped by the time limit of 60 seconds", self.step("load", runner=Slow()))
        base = f"load/{exp3.slug('P4')}/{exp3.slug(chosen['pubb'])}"
        for seconds, problem in ((30, "lower"), (90, None)):
            (self.pilot / "data/exp3_config.json").write_text(json.dumps(
                {**config, "limits": limits, "raised_limits": {chosen["pubb"]: {"seconds": seconds}}}))
            self.review((f"{base}/attempt-1", "cause_addressed", "yes"), (f"{base}/attempt-2", "cause_addressed", "yes"))
            if problem:
                with self.assertRaisesRegex(exp1.Stop, problem):
                    self.step("load", runner=Slow())
        self.step("load", runner=Slow())
        self.assertEqual(asked, [60, 90, 90])
        self.step("time", "report")
        result = json.loads((self.pilot / "results/exp3/h3.json").read_text())
        self.assertEqual((result["policies"]["P4"]["n"], result["limits_as_failed"]["policies"]["P4"]["n"]), (5, 6))
        self.assertEqual(result["limits_as_failed"]["policies"]["P4"]["table"]["covered_fails"], 1)
        self.assertEqual(check_exp3.main(["--pilot", str(self.pilot)]), 0)
        row = next(r for r in self.rows("results/exp3/h3_groups.csv") if r["group"] == "pubb")
        self.assertEqual((row["own_limit_p4"], row["own_limit_p6"], row["counted_as"]), ("yes", "no", "infrastructure"))
        summary = (self.pilot / "results/exp3/summary.md").read_text()
        self.assertIn("Groups put back: 1.", summary)
        self.assertRegex(summary, r"\| flair \| P4 \| .*\| 1 \| 1 \| 2 of 6 \(33.3%\) \| 0 \|")

    def test_timed_loads_take_turns(self):
        self.step("sample", "select", "policies", "load")
        order = []

        class Noted:
            def run(inner, request):
                order.append((str(request["file"]), Path(request["policy_file"]).stem if request["policy_file"] else "none"))
                return self.runner.run(request)

        self.step("time", runner=Noted())
        file = order[0][0]
        own = [policy_ for name_, policy_ in order if name_ == file]
        kinds = len(set(own))
        self.assertGreaterEqual(kinds, 3)
        rounds = [own[i:i + kinds] for i in range(0, len(own), kinds)]
        self.assertEqual((len(rounds), {len(set(r)) for r in rounds}), (10, {kinds}))
        self.assertEqual(len({r[0] for r in rounds}), kinds)  # another one starts each round

    def test_earlier_failure_stays_visible(self):
        row = lambda attempt, file, status: ("g", "flair", "a/b", "P4", attempt, file, status, "why")
        rows = [row(1, "x", rules.FAILED), row(1, "y", rules.INFRASTRUCTURE), row(2, "x", rules.CLEAN), row(2, "y", rules.CLEAN)]
        self.assertEqual(exp3.failed_then_loaded(rows), [("a/b", "P4", "x", 1, "why", 2, rules.CLEAN)])
        self.assertEqual(exp3.failed_then_loaded(rows[:2]), [])

    def test_security_file_that_is_in_the_dataset_must_leave_its_group_out(self):
        content = next(iter(self.repositories.values()))[0]
        self.security(("copy", "malicious", content, "m"))
        self.step("sample", "select")
        path = self.pilot / "data/security_tests.csv"
        path.write_text(path.read_text().replace(",puba,", f",{exp3.ALL_GROUPS},"))
        with self.assertRaisesRegex(exp1.Stop, "must be left out"):
            self.step("policies")

    def test_reads_the_files_that_experiment_2_writes(self):
        listing = [{"repository": r, "tags": ["flair"], "files": ["pytorch_model.bin"]} for r in self.repositories]
        traces = [json.loads(line) for line in (self.pilot / exp3.TRACES).read_text().splitlines()]
        for number, trace in enumerate(traces):  # equal files would be linked into one group (link rule 1)
            trace["sha256"] = f"{number:064x}"
        selected = {case: {} for case in exp2.CASES}
        selected["flair"] = {t["repository"]: {t["file"]: exp2.pairs(t["globals"], t["invocations"])} for t in traces}
        with mock.patch.object(exp2, "select", return_value=(selected, [], [])):
            files, _ = exp2.prepared_files(listing, traces, {}, None)
        for name_ in (exp3.TRACES, exp3.LINKS):
            (self.pilot / name_).write_bytes(files[name_])
        self.step("sample")
        self.assertEqual(len(self.rows("data/h3_sample.csv")), 12)

    def test_steps_keep_their_order(self):
        with self.assertRaisesRegex(exp1.Stop, "h3_sample.csv is missing"):
            self.step("select")
        self.step("sample")
        with self.assertRaisesRegex(exp1.Stop, "not locked"):
            self.step("load")
        self.step("select")
        with self.assertRaisesRegex(exp1.Stop, "locked"):
            self.step("select")
        with self.assertRaisesRegex(exp1.Stop, "run policies first"):
            self.step("load")

    def test_a_missing_file_is_never_a_silent_skip(self):
        repository = min(("pubB/b1", "pubB/b2"), key=exp3.selection_hash)
        (self.pilot / "models" / exp3.slug(repository) / "pytorch_model.bin").unlink()
        self.step("sample")
        with self.assertRaisesRegex(exp1.Stop, "not logged as unavailable"):
            self.step("select")
        (self.pilot / "data/exp3_unavailable.csv").write_bytes(exp1.csv_bytes(exp3.UNAVAILABLE_HEADER, [(repository, "pytorch_model.bin", "removed by its owner")]))
        self.step("select")
        self.assertIn((repository, exp3.UNAVAILABLE), {(r["repository"], r["reason"]) for r in self.rows("data/h3_skips.csv")})

    def test_a_model_lost_after_the_selection(self):
        """Amendment 6, I.2: no replacement, the group leaves both D values and the second result,
        and an outcome that was reached before stays visible."""
        self.step("sample", "select", "policies")
        chosen = {r["group"]: r["repository"] for r in self.rows("data/h3_selection.csv")}
        selection = (self.pilot / "data/h3_selection.csv").read_bytes()
        file = self.pilot / "models" / exp3.slug(chosen["pubb"]) / "pytorch_model.bin"

        class Stopping:
            """The file disappears after its load under P4."""
            def run(inner, request):
                found = self.runner.run(request)
                if exp3.slug(chosen["pubb"]) in str(request["file"]) and "P4" in str(request["policy_file"]):
                    file.unlink()
                return found

        self.assertIn("need files that are not in the model folder", self.step("load", runner=Stopping()))
        with self.assertRaisesRegex(exp1.Stop, "points are open"):
            self.step("report")  # a file that is only missing is no result
        (self.pilot / "data/exp3_unavailable.csv").write_bytes(
            exp1.csv_bytes(exp3.UNAVAILABLE_HEADER, [(chosen["pubb"], "pytorch_model.bin", "removed by its owner")]))
        self.assertIn("All loads are done", self.step("load"))
        self.step("time", "report")
        self.assertEqual((self.pilot / "data/h3_selection.csv").read_bytes(), selection)
        row = next(r for r in self.rows("results/exp3/h3_groups.csv") if r["group"] == "pubb")
        self.assertEqual((row["counted_as"], row["status_p4"], row["file_lost_p4"], row["status_p6"], row["file_lost_p6"], row["own_limit_p6"]),
                         ("infrastructure", rules.CLEAN, "no", rules.INFRASTRUCTURE, "yes", "no"))
        result = json.loads((self.pilot / "results/exp3/h3.json").read_text())
        for part in (result, result["limits_as_failed"]):
            self.assertEqual({r["n"] for r in part["policies"].values()}, {5})
        summary = (self.pilot / "results/exp3/summary.md").read_text()
        self.assertIn("because a file could no longer be downloaded: 1.", summary)
        self.assertIn(f"| pubb | {chosen['pubb']} | {rules.CLEAN} | {rules.INFRASTRUCTURE}, file lost |", summary)
        self.assertEqual(check_exp3.main(["--pilot", str(self.pilot)]), 0)

    def test_a_limit_reached_before_the_model_was_lost_stays(self):
        """Amendment 6, I.2: the load is not missing, so part B applies, and no retry is possible."""
        self.step("sample", "select", "policies")
        chosen = {r["group"]: r["repository"] for r in self.rows("data/h3_selection.csv")}
        limits = {"memory": "1g", "disk": "1g", "pids": 64, "cpus": 1, "seconds": 60}

        class Slow:
            def run(inner, request):
                found = self.runner.run(request)
                if exp3.slug(chosen["pubb"]) in str(request["file"]) and "P4" in str(request["policy_file"]):
                    found.update(events=[], timed_out=True, limits=limits)
                return found

        self.write_settings(time_limit_rule="infrastructure")
        self.assertIn("stopped by the time limit", self.step("load", runner=Slow()))
        (self.pilot / "models" / exp3.slug(chosen["pubb"]) / "pytorch_model.bin").unlink()
        (self.pilot / "data/exp3_unavailable.csv").write_bytes(
            exp1.csv_bytes(exp3.UNAVAILABLE_HEADER, [(chosen["pubb"], "pytorch_model.bin", "gone")]))
        self.assertIn("All loads are done", self.step("load"))
        self.step("time", "report")
        result = json.loads((self.pilot / "results/exp3/h3.json").read_text())
        self.assertEqual((result["policies"]["P4"]["n"], result["limits_as_failed"]["policies"]["P4"]["n"]), (5, 6))
        self.assertEqual(check_exp3.main(["--pilot", str(self.pilot)]), 0)

    def lose(self, repository, file="pytorch_model.bin"):
        (self.pilot / "models" / exp3.slug(repository) / file).unlink(missing_ok=True)
        (self.pilot / "data/exp3_unavailable.csv").write_bytes(exp1.csv_bytes(exp3.UNAVAILABLE_HEADER, [(repository, file, "gone")]))

    def changed(self, repository, policy_, changes, cut_after=None):
        """A runner that changes the evidence of this model under this policy, one change for each
        of its loads (the last one repeats), and is cut off after a number of them."""
        count = []

        class Changed:
            def run(inner, request):
                mine = exp3.slug(repository) in str(request["file"]) and policy_ in str(request["policy_file"])
                if mine and len(count) == cut_after:
                    raise KeyboardInterrupt
                found = self.runner.run(request)
                if mine:
                    found.update(changes[min(len(count), len(changes) - 1)])
                    count.append(1)
                return found
        return Changed()

    SLOW = {"events": [], "timed_out": True, "limits": {"memory": "1g", "disk": "1g", "pids": 64, "cpus": 1, "seconds": 60}}
    NOT_STARTED = {"events": [], "start_error": "disk full", "container": {}, "exit_code": None}

    def lost_row(self):
        self.assertIn("All loads are done", self.step("load"))
        self.step("time", "report")
        self.assertEqual(check_exp3.main(["--pilot", str(self.pilot)]), 0)
        row = next(r for r in self.rows("results/exp3/h3_groups.csv") if r["group"] == "pubb")
        result = json.loads((self.pilot / "results/exp3/h3.json").read_text())
        numbers = tuple(part["policies"]["P6"]["n"] for part in (result, result["limits_as_failed"]))
        lost = re.search(r"no longer be downloaded: (\d+)\.", (self.pilot / "results/exp3/summary.md").read_text())[1]
        return row["status_p6"], row["own_limit_p6"], row["file_lost_p6"], numbers, lost

    def test_a_limit_in_an_unfinished_attempt_stays(self):
        """Amendment 6, I.2 and B. File 1 of 2 reached our time limit, the session was cut, and file 2
        is lost. The same if an earlier attempt ended at the limit and its retry is unfinished."""
        rows = []
        for line in (self.pilot / exp3.TRACES).read_text().splitlines():
            row = json.loads(line)
            (self.pilot / "models" / exp3.slug(row["repository"]) / "second.bin").write_bytes(self.repositories[row["repository"]][0])
            rows += [row, {**row, "file": "second.bin"}]
        (self.pilot / exp3.TRACES).write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.write_settings(time_limit_rule="infrastructure")
        self.step("sample", "select", "policies")
        chosen = next(r["repository"] for r in self.rows("data/h3_selection.csv") if r["group"] == "pubb")
        whole = self.pilot.with_name("whole")
        shutil.copytree(self.pilot, whole)
        base = f"load/{exp3.slug('P6')}/{exp3.slug(chosen)}"
        for name_, changes, cut_after in (("first attempt", [self.SLOW], 1), ("retry", [self.SLOW, self.SLOW, {}], 3)):
            with self.subTest(name_):
                shutil.rmtree(self.pilot)
                shutil.copytree(whole, self.pilot)
                runner = self.changed(chosen, "P6", changes, cut_after)
                if name_ == "retry":
                    self.step("load", runner=runner)
                    self.review((f"{base}/attempt-1", "cause_addressed", "yes"))
                with self.assertRaises(KeyboardInterrupt):
                    self.step("load", runner=runner)
                self.lose(chosen, "second.bin")
                self.assertEqual(self.lost_row(), (rules.INFRASTRUCTURE, "yes", "no", (5, 6), "0"))

    def test_a_file_lost_before_the_retry_is_counted(self):
        """Amendment 6, I, effect. The load ended for another external cause."""
        self.step("sample", "select", "policies")
        chosen = next(r["repository"] for r in self.rows("data/h3_selection.csv") if r["group"] == "pubb")
        self.step("load", runner=self.changed(chosen, "P6", [self.NOT_STARTED]))
        self.lose(chosen)
        self.assertEqual(self.lost_row(), (rules.INFRASTRUCTURE, "no", "yes", (5, 5), "1"))

    def test_clear_keeps_a_model_that_waits_for_a_decision(self):
        """Amendment 6, I.3: kept until its loads under P4 and P6 are finished."""
        self.step("sample", "select", "policies")
        chosen = next(r["repository"] for r in self.rows("data/h3_selection.csv") if r["group"] == "pubb")
        self.step("load", runner=self.changed(chosen, "P4", [self.NOT_STARTED]))
        there = lambda: {r for r in self.repositories if (self.pilot / "models" / exp3.slug(r) / "pytorch_model.bin").is_file()}
        self.step("clear", stage="load")
        self.assertIn(chosen, there())
        self.assertFalse(there() & {r["repository"] for r in self.rows("data/h3_selection.csv")} - {chosen})
        self.review((f"load/{exp3.slug('P4')}/{exp3.slug(chosen)}/attempt-1", "cause_addressed", "yes"))
        self.step("load")
        self.step("clear", stage="load")
        self.assertNotIn(chosen, there())

    def write_settings(self, **changes):
        settings = {n: {"value": v} for n, v in exp3_settings.test_values(**changes).items() if v}
        (self.pilot / "data/exp3").mkdir(exist_ok=True)
        (self.pilot / exp3_settings.FILE).write_text(json.dumps({"status": "TEST", "settings": settings}))

    def full_memory(self, repository, when, peak=1 << 30):
        """A runner in which this model fills the memory limit of 1 GB."""
        class Full:
            def run(inner, request):
                found = self.runner.run(request)
                if exp3.slug(repository) in str(request["file"]) and when(request):
                    found.update(events=[], container={"OOMKilled": True}, exit_code=137, limits={"memory": "1g"})
                    found["inside"] = {**(found["inside"] or {}), "memory_peak": peak, "memory_kills": 1}
                return found
        return Full()

    def with_highest_memory(self):
        path = self.pilot / "data/exp3_config.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "highest_memory": "1g", "machine": "a test"}))

    def test_a_candidate_too_large_for_the_highest_limit_is_skipped(self):
        """Amendment 6, J.2 and J.4: no question, no retry, the next candidate."""
        self.with_highest_memory()
        self.step("sample")
        first = min(("pubB/b1", "pubB/b2"), key=exp3.selection_hash)
        self.step("select", runner=self.full_memory(first, lambda r: True))
        (skip,) = [r for r in self.rows("data/h3_skips.csv") if r["repository"] == first]
        self.assertEqual(skip["reason"], exp3.NOT_LOADING)
        self.assertEqual(len(list((self.pilot / "results/exp3/records").glob(f"without-policy/*/{exp3.slug(first)}/attempt-*"))), 1)
        self.assertIn("pubb", {r["group"] for r in self.rows("data/h3_selection.csv")})
        self.step("policies", "load", "time", "report")
        summary = (self.pilot / "results/exp3/summary.md").read_text()
        self.assertIn("more memory than the limit: 1. Groups without a usable model in which this happened: 0.", summary)
        self.assertRegex(summary, rf"\| pubb \| {first} \| flair \| pytorch_model.bin \|")

    def test_too_large_only_under_a_policy(self):
        """Amendment 6, J.3: no retry, left out of the registered result, failed in the second one."""
        self.with_highest_memory()
        self.write_settings(time_limit_rule="infrastructure")
        self.step("sample", "select", "policies")
        chosen = next(r["repository"] for r in self.rows("data/h3_selection.csv") if r["group"] == "pubb")
        self.assertIn("All loads are done", self.step("load", runner=self.full_memory(chosen, lambda r: "P4" in str(r["policy_file"]))))
        self.step("time", "report")
        result = json.loads((self.pilot / "results/exp3/h3.json").read_text())
        self.assertEqual((result["policies"]["P4"]["n"], result["limits_as_failed"]["policies"]["P4"]["n"]), (5, 6))
        self.assertIn("reached the memory limit: 1.", (self.pilot / "results/exp3/summary.md").read_text())

    def test_memory_failure_below_the_limit_still_asks(self):
        """Amendment 6, J.1: the machine ran short for another reason, so point 19 applies."""
        self.with_highest_memory()
        self.step("sample", "select", "policies")
        chosen = next(r["repository"] for r in self.rows("data/h3_selection.csv") if r["group"] == "pubb")
        runner = self.full_memory(chosen, lambda r: "P4" in str(r["policy_file"]), peak=1 << 28)
        self.assertIn("cause_addressed?", self.step("load", runner=runner))

    def test_an_open_pair_is_linked_in_every_step(self):
        """Amendment 8, part E: two publishers of an open pair are one group in the sample, the
        policies and H3, as if a person had linked them."""
        pair = ("flair", "pubB/b1", "pubC/c1")
        self.assertLessEqual(set(pair[1:]), set(self.repositories))
        header = ("calculation", *exp3.LINK_HEADER)
        (self.pilot / exp3.LINKS).write_bytes(exp1.csv_bytes(header, [("pair linked", *pair, "open pair", "nobody decided")]))
        with self.assertRaisesRegex(exp1.Stop, "needs Amendment 8"):
            self.step("sample")
        self.write_settings(open_pairs="all-linked")
        self.step("sample", "select", "policies", "load", "report")
        sample = {r["repository"]: r["group"] for r in self.rows("data/h3_sample.csv")}
        self.assertEqual(sample[pair[1]], sample[pair[2]])
        self.assertEqual(len(self.rows("data/h3_selection.csv")), 5)
        (row,) = [r for r in self.rows("results/exp3/training.csv") if r["held_out_group"] == sample[pair[1]]]
        self.assertEqual((row["held_out_repositories"], row["training_repositories"], row["in_both"]), ("4", "8", "0"))
        self.assertEqual({r["n"] for r in json.loads((self.pilot / "results/exp3/h3.json").read_text())["policies"].values()}, {5})

    def test_without_link_rule_4_the_result_is_exploratory(self):
        """Amendment 9, F: the groups with the most links in every step, and no verdict anywhere."""
        pair = ("flair", "pubB/b1", "pubC/c1", "listed", "every listed pair is linked")
        other = ("flair", "pubD/d1", "pubE/e1", "listed", "every listed pair is linked")
        path = self.pilot / exp3.FIRST_LINKS
        write = lambda *rows: path.write_bytes(exp1.csv_bytes(("calculation", *exp3.LINK_HEADER), rows))
        self.write_settings(open_pairs="most-links", h3_status="exploratory")
        path.parent.mkdir()
        with self.assertRaises(FileNotFoundError):  # the traces and links of the full route are not used
            self.step("sample")
        (self.pilot / exp3.TRACES).rename(self.pilot / exp3.FIRST_TRACES)
        with self.assertRaisesRegex(exp1.Stop, "links.csv is missing"):
            self.step("sample")
        (self.pilot / exp3.LINKS).unlink()
        path.write_bytes(exp1.csv_bytes(exp3.LINK_HEADER, []))
        with self.assertRaisesRegex(exp1.Stop, "does not name its calculations"):
            self.step("sample")
        for rows in ([("pair linked", *pair)], [(exp3.FEWEST_LINKS, *pair), (exp3.MOST_LINKS, *other)], [(exp3.FEWEST_LINKS, *pair)]):
            write(*rows)
            with self.assertRaisesRegex(exp1.Stop, "calculation"):
                self.step("sample")
        everything = [(exp3.MOST_LINKS, "flair", a, b, "listed", "e") for a, b in zip(sorted(self.repositories), sorted(self.repositories)[1:])]
        write(*everything)
        with self.assertRaisesRegex(exp1.Stop, "no H3 sample"):  # one group is left
            self.step("sample")
        self.assertFalse((self.pilot / "data/h3_sample.csv").exists())
        write((exp3.MOST_LINKS, *pair), (exp3.MOST_LINKS, *other))  # 4 groups, too few for the registered rule
        self.step("sample", "select", "policies", "load", "time", "report")
        self.assertIn("pubb+pubc", {r["group"] for r in self.rows("data/h3_selection.csv")})
        result = json.loads((self.pilot / "results/exp3/h3.json").read_text())
        for part in (result, result["limits_as_failed"]):
            for entry in part["policies"].values():
                self.assertEqual((entry["n"], entry["verdict"], entry["registered_verdict"], entry["fisher_p"]), (4, rules.NO_VERDICT, None, None))
                self.assertEqual({entry[k] for k in ("lower", "upper", "conservative_upper")} | {v["upper"] for v in entry["visibility"].values()}, {None})
        self.assertEqual(check_exp3.main(["--pilot", str(self.pilot)]), 0)
        copy = self.pilot.with_name("copy")
        shutil.copytree(self.pilot, copy)
        page = exp3_report.report(exp3_report.checked(self.pilot, copy, True), True)
        for text in ((self.pilot / "results/exp3/summary.md").read_text(), page):
            self.assertIn(rules.NOT_TESTED, text)
            self.assertNotRegex(text.replace(rules.NOT_TESTED, ""), r"(?i)inconclusive|supported|support is|fisher|95%|\d%|verdict of|verdict would")
            for part in re.split(r"(?m)^(?=## )", text):  # every table of results is named exploratory
                if any(w in part.partition("\n")[2] for w in ("| P4 |", "| D")) and "| --- |" in part:
                    self.assertIn("xploratory", part.partition("\n")[0])
        template = exp3_report.report(exploratory=True)
        self.assertEqual(re.findall("^## .*", page, re.M), re.findall("^## .*", template, re.M))
        self.assertNotIn("Fisher", template)
        self.assertIn("Libraries without a group in the sample: none.", (self.pilot / "results/exp3/summary.md").read_text())
        inputs = repro.read_manifest(self.pilot)["experiments"]["exp3"]["inputs"]
        self.assertTrue(any("exp2/first/clean_traces.jsonl" in str(i) for i in inputs))
        self.assertTrue(any("exp2/first/links.csv" in str(i) for i in inputs))
        result["policies"]["P4"]["registered_verdict"] = "Supported"
        (self.pilot / "results/exp3/h3.json").write_text(json.dumps(result))
        self.assertEqual(check_exp3.main(["--pilot", str(self.pilot)]), 1)  # the second calculation notices it

    def test_starts_from_the_real_output_folder_of_experiment_2(self):
        """The made-up world of test_exp2_first.py: exp2_first.py writes its files, and sample reads them as they are."""
        from test_exp2_first import WholeWay
        self.addCleanup(WholeWay.doClassCleanups)
        WholeWay.setUpClass()
        self.addCleanup(WholeWay.tearDownClass)
        shutil.rmtree(self.pilot / "data/exp2")
        shutil.copytree(WholeWay.pilot / "data/exp2", self.pilot / "data/exp2")
        self.write_settings(open_pairs="most-links", h3_status="exploratory", two_libraries="first-match")
        self.step("sample")
        with open(self.pilot / "data/exp2/first/groups.csv", newline="") as handle:
            theirs = {(r["test_case"], r["repository"]): r["group"] for r in csv.DictReader(handle) if r["calculation"] == exp3.MOST_LINKS}
        sample = self.rows("data/h3_sample.csv")
        self.assertTrue(sample)
        self.assertLessEqual({(r["library"], r["repository"]) for r in sample}, set(theirs))
        for library in {r["library"] for r in sample}:  # inside a library, the same repositories share a group
            for a in sample:
                for b in sample:
                    if a["library"] == b["library"] == library and theirs[library, a["repository"]] == theirs[library, b["repository"]]:
                        self.assertEqual(a["group"], b["group"])

    def test_most_links_and_exploratory_belong_together(self):
        for changes in ({"open_pairs": "most-links"}, {"h3_status": "exploratory"}):
            self.write_settings(**changes)
            with self.subTest(changes), self.assertRaisesRegex(exp1.Stop, "belong together"):
                self.step("sample")

    def test_clear_keeps_a_possible_model_for_its_loads(self):
        """Amendment 6, I.3."""
        self.step("sample", "select")
        chosen = {r["repository"] for r in self.rows("data/h3_selection.csv")}
        there = lambda: {r for r in self.repositories if (self.pilot / "models" / exp3.slug(r) / "pytorch_model.bin").is_file()}
        self.step("clear", stage="select")
        self.assertEqual(there(), chosen)
        self.step("clear", stage="select", more=("--max-gb", "0"))
        self.assertEqual(there(), set())

    def test_missing_static_policies(self):
        (self.pilot / "policies/p2/generation.json").unlink()
        self.step("sample", "select")
        with self.assertRaisesRegex(exp1.Stop, "P2 was not generated"):
            self.step("policies")
        self.generated("p2", None)
        self.step("policies", "load", "report")
        self.assertRegex((self.pilot / "results/exp3/summary.md").read_text(), r"\| flair \| P2 \| 0 of 0 .* \| 6 \|")

    def test_missing_p5_stops_because_no_rule_exists(self):
        self.generated("p5", None)
        self.step("sample", "select", "policies", "load")
        with self.assertRaisesRegex(exp1.Stop, "no rule for H3"):
            self.step("report")

    def test_changed_versions_and_records_stop(self):
        self.step("sample", "select", "policies", "load")
        path = self.pilot / "data/exp3_config.json"
        config = json.loads(path.read_text())
        config["libraries"]["flair"]["library_commit"] = "https://example.invalid/flair@" + "1" * 40
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(exp1.Stop, "ran with the library from none"):
            self.step("report")
        config["libraries"]["flair"].update(library_commit="none", versions={"flair": "0.15.1"})
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(exp1.Stop, "planned"):
            self.step("report")

    def test_review_needs_evidence_and_an_existing_record(self):
        self.step("sample", "select", "policies", "load")
        self.review(("load/nothing", "cause_addressed", "yes"))
        with self.assertRaisesRegex(exp1.Stop, "does not exist"):
            self.step("report")
        with self.assertRaisesRegex(exp1.Stop, "evidence or reviewer"):
            exp3.Reviews([dict(zip(exp3.REVIEW_HEADER, ("x", "cause_addressed", "yes", " ", "tester")))])
        with self.assertRaisesRegex(exp1.Stop, "cannot be"):
            exp3.Reviews([dict(zip(exp3.REVIEW_HEADER, ("x", "stop_cause", "whatever", "e", "tester")))])

    def test_fetch_gets_one_candidate_per_group_and_logs_it(self):
        """The next candidate is fetched only after the first one was skipped."""
        saved = {}
        for repository in self.repositories:
            path = self.pilot / "models" / exp3.slug(repository) / "pytorch_model.bin"
            saved[repository] = path.read_bytes()
            path.unlink()
        self.step("sample")
        data, sample = exp3.read_traces(self.pilot / exp3.TRACES), self.rows("data/h3_sample.csv")
        config = json.loads((self.pilot / "data/exp3_config.json").read_text())
        bench = exp3.Bench(self.pilot, self.pilot / "models", config, self.runner, exp3.Reviews([]), True, exp3_settings.test_values())
        log, asked = self.pilot / "data/exp3_fetch_log.csv", []

        def get(repository, revision, file, digest, target, limit):
            asked.append(repository)
            if len(asked) == 1:
                raise OSError("connection lost")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(saved[repository])

        fetch = lambda: exp3.fetch_needed(bench, exp3.needed_to_select(bench, sample, data, {}), data, log, None, get)[0]
        self.assertEqual(len(fetch()), 1)
        self.assertEqual((len(asked), len(set(asked))), (6, 6))
        self.assertEqual(fetch(), [])  # only the lost one again
        self.assertEqual(len(asked), 7)
        with self.assertRaisesRegex(exp1.Stop, "not in the model folder"):
            self.step("select")  # pubA's first candidate does not pass, so its second is needed
        self.assertEqual(fetch(), [])
        self.step("select")
        self.assertEqual(len(asked), 8)
        rows = self.rows("data/exp3_fetch_log.csv")
        self.assertEqual((len(rows), rows[0]["result"]), (8, "failed: connection lost"))

    def portions(self):
        """Take all model files away. Returns (get, state): get puts one back, as a download would."""
        saved = {}
        for repository in self.repositories:
            path = self.pilot / "models" / exp3.slug(repository) / "pytorch_model.bin"
            saved[repository] = path.read_bytes()
            path.unlink()
        state = {"asked": [], "largest": 0, "size": max(map(len, saved.values())), "all": sum(map(len, saved.values()))}

        def get(repository, revision, file, digest, target, limit):
            content = saved[repository]
            if len(content) > limit:
                raise exp3.NoRoom(f"{len(content)} bytes")
            state["asked"].append(repository)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            state["largest"] = max(state["largest"], sum(p.stat().st_size for p in (self.pilot / "models").rglob("*") if p.is_file()))
        return get, state

    def bench(self, runner=None):
        config = json.loads((self.pilot / "data/exp3_config.json").read_text())
        reviews = exp3.Reviews(exp1.read_csv(self.pilot / "data/exp3_reviews.csv", exp3.REVIEW_HEADER))
        return exp3.Bench(self.pilot, self.pilot / "models", config, runner or self.runner, reviews, True, exp3_settings.test_values())

    def in_portions(self, command, get, limit, runner=None):
        """fetch, the command, clear, and so on, as in EXPERIMENT-3.md. Returns the number of rounds."""
        data, log = exp3.read_traces(self.pilot / exp3.TRACES), self.pilot / "data/exp3_fetch_log.csv"
        selection = self.rows("data/h3_selection.csv") if command != "select" else ()
        for number in range(1, 200):
            bench = self.bench()
            if command == "select":
                needed = exp3.needed_to_select(bench, self.rows("data/h3_sample.csv"), data, {})
            else:
                policies = {r["group"]: dict.fromkeys(rules.POLICIES, set()) for r in selection}
                needed = exp3.needed_to_load(bench, selection, data, policies)
                if command == "time":
                    needed = exp3.needed_to_time(bench, selection, data, exp3.loading_rows(bench, selection, data, policies)[0])
            try:
                exp3.fetch_needed(bench, needed, data, log, limit, get)
            except exp1.Stop as error:  # possible models fill the folder; Amendment 6, I.3: as far as the disk allows
                self.assertRegex(str(error), "does not fit.*clear --max-gb")
                self.assertEqual(command, "select")
                self.step("clear", stage=command, more=("--max-gb", "0"))
                continue
            try:
                done = "are done" in self.step(command, runner=runner) or command == "select"
            except exp1.Stop as error:
                self.assertIn("not in the model folder", str(error))
                done = False
            self.step("clear", stage=command)
            if done:
                return number
        self.fail("never complete")

    def test_security_list_can_come_after_the_loads(self):
        """It has its own approval, so its policies are added when the others exist already."""
        self.step("sample", "select", "policies", "load")
        before = (self.pilot / "results/exp3/training.csv").read_bytes()
        self.security(("attack", "malicious", Security.ATTACK, "m"))
        path = self.pilot / "data/security_tests.csv"
        path.write_text(path.read_text().replace("puba", exp3.ALL_GROUPS))
        with self.assertRaisesRegex(exp1.Stop, "run policies first"):
            self.step("security")
        self.step("policies", "security", "report")
        after = (self.pilot / "results/exp3/training.csv").read_bytes()
        self.assertEqual(len(after.splitlines()), len(before.splitlines()) + 1)
        (self.pilot / "results/exp3/training.csv").write_bytes(before.replace(b"flair", b"other"))
        with self.assertRaisesRegex(exp1.Stop, "training.csv is fixed"):
            self.step("policies")

    def test_portions_give_the_same_result_as_all_files_at_once(self):
        """The sample does not fit into the space, and every load is still made exactly once."""
        fewer = mock.patch.object(rules, "TIMED_LOADS", 2)  # test_whole_run makes all ten
        fewer.start()
        self.addCleanup(fewer.stop)
        whole = Pipeline("test_whole_run")
        whole.setUp()
        self.addCleanup(whole.doCleanups)
        whole.step("sample", "select", "policies", "load", "time", "report")

        get, state = self.portions()
        limit = 2 * state["size"]
        self.assertGreater(state["all"], 2 * limit)
        self.step("sample")
        self.assertGreater(self.in_portions("select", get, limit), 2)
        self.step("policies")
        self.assertGreater(self.in_portions("load", get, limit), 2)
        self.assertGreater(self.in_portions("time", get, limit), 2)
        self.step("report")
        self.assertLessEqual(state["largest"], limit)
        self.assertEqual([p for p in (self.pilot / "models").rglob("*") if p.is_file()], [])
        for file in ("data/h3_selection.csv", "data/h3_skips.csv", "results/exp3/loads.csv", "results/exp3/h3.json", "results/exp3/h3_groups.csv"):
            self.assertEqual((self.pilot / file).read_bytes(), (whole.pilot / file).read_bytes(), file)
        names = lambda case: sorted(p.relative_to(case.pilot).as_posix() for p in (case.pilot / "results/exp3/records").rglob("*.json"))
        self.assertEqual(names(self), names(whole))

    def test_an_interrupted_portion_goes_on_without_repeating_a_load(self):
        get, state = self.portions()
        self.step("sample")
        self.in_portions("select", get, None)
        self.step("policies")
        loaded = []

        class Interrupted:
            def run(inner, request):
                if len(loaded) in (4, 9) and loaded[-1] is not None:
                    loaded.append(None)
                    raise KeyboardInterrupt
                loaded.append((str(request["file"]), str(request["policy_file"])))
                return self.runner.run(request)

        for _ in range(2):
            with self.assertRaises(KeyboardInterrupt):
                self.in_portions("load", get, 2 * state["size"], Interrupted())
        self.in_portions("load", get, 2 * state["size"], Interrupted())
        made = [x for x in loaded if x]
        self.assertEqual((len(made), len(set(made))), (36, 36))  # 6 groups under 6 policies

    def test_a_load_without_its_file_records_nothing(self):
        self.step("sample", "select", "policies")
        self.portions()
        self.assertIn("6 models need files", self.step("load"))
        self.assertFalse((self.pilot / "results/exp3/records/load").exists())

    def test_a_portion_that_is_too_small_says_so(self):
        get, state = self.portions()
        self.step("sample")
        data, sample = exp3.read_traces(self.pilot / exp3.TRACES), self.rows("data/h3_sample.csv")
        needed = exp3.needed_to_select(self.bench(), sample, data, {})
        with self.assertRaisesRegex(exp1.Stop, "does not fit into the portion"):
            exp3.fetch_needed(self.bench(), needed, data, self.pilot / "log.csv", 10, get)
        (row,) = self.rows("log.csv")
        self.assertIn("no room", row["result"])

    def test_a_refusal_stops_the_download_at_once(self):
        get, state = self.portions()
        self.step("sample")
        data, sample = exp3.read_traces(self.pilot / exp3.TRACES), self.rows("data/h3_sample.csv")
        for code, asked in ((429, 1), (403, 1), (404, 6)):
            calls = []

            def refuse(*arguments):
                calls.append(arguments)
                raise urllib.error.HTTPError("https://huggingface.co/x", code, "made up", {}, None)

            run = lambda: exp3.fetch_needed(self.bench(), exp3.needed_to_select(self.bench(), sample, data, {}), data, self.pilot / "log.csv", None, refuse)
            if code == 404:
                self.assertEqual(len(run()[0]), 6)
            else:
                with self.assertRaisesRegex(exp1.Stop, f"refused with {code}"):
                    run()
            self.assertEqual(len(calls), asked)

    def test_clear_keeps_what_is_needed_and_removes_skipped_candidates_first(self):
        self.step("sample")
        self.step("clear")  # nothing was loaded, so only later candidates go
        left = {p.parent.name for p in (self.pilot / "models").rglob("*") if p.is_file()}
        first = {r["repository"] for r in self.rows("data/h3_sample.csv") if r["order"] == "1"}
        self.assertEqual(left, {exp3.slug(r) for r in first})
        self.write_inputs()
        self.step("select")
        selected = {r["repository"] for r in self.rows("data/h3_selection.csv")}
        size = lambda: sum(p.stat().st_size for p in (self.pilot / "models").rglob("*") if p.is_file())
        chosen = sum(len(self.repositories[r][0]) for r in selected)
        self.step("policies", "load")
        with redirect_stdout(io.StringIO()):
            exp3.main(["clear", "--test-data", "--pilot", str(self.pilot), "--max-gb", str(chosen / 10**9)], self.runner)
        self.assertEqual(size(), chosen)
        self.assertEqual({p.parent.name for p in (self.pilot / "models").rglob("*") if p.is_file()}, {exp3.slug(r) for r in selected})

    def test_hold_out_is_recorded(self):
        self.step("sample", "select", "policies")
        for row in self.rows("results/exp3/training.csv"):
            self.assertEqual((row["held_out_repositories"], row["training_repositories"], row["training_groups"], row["in_both"]), ("2", "10", "5", "0"))

    def test_security_file_without_a_publisher_uses_all_groups(self):
        self.security(("attack", "malicious", Security.ATTACK, "m"))
        path = self.pilot / "data/security_tests.csv"
        path.write_text(path.read_text().replace(",puba,", f",{exp3.ALL_GROUPS},"))
        self.step("sample", "select", "policies", "load", "security", "report")
        row = next(r for r in self.rows("results/exp3/training.csv") if r["held_out_group"] == exp3.ALL_GROUPS)
        self.assertEqual((row["held_out_repositories"], row["training_repositories"]), ("0", "12"))
        path.write_text(path.read_text().replace("writes a marker file", ""))
        with self.assertRaisesRegex(exp1.Stop, "expected attack effect"):
            self.step("report")

    def test_undecided_security_effect_stops_the_report(self):
        self.security(("attack", "malicious", START + call("make") + END, ""))
        self.step("sample", "select", "policies", "load", "security")
        with self.assertRaisesRegex(exp1.Stop, "attack_effect"):
            self.step("report")


class Rules(unittest.TestCase):
    """Groups, leakage and gates."""

    def data(self, libraries):
        return {library: {r: {"revision": "1" * 40, "files": {"f.pt": {"sha256": "0", "wanted": {("global", n) for n in names}}}}
                          for r, names in content.items()} for library, content in libraries.items()}

    def test_example_order_of_section_8(self):
        order = sorted(("example/model-a", "example/model-b", "example/model-c"), key=exp3.selection_hash)
        self.assertEqual([exp3.selection_hash(r)[:12] for r in order], ["64723e5be864", "9db7c966976d", "eb10a35a93d9"])
        self.assertEqual(exp3.selection_hash("Example/Model-B"), exp3.selection_hash("example/model-b"))

    def test_groups_join_across_libraries_and_leave_training_together(self):
        a = {f"p{i}/m{j}": {f"n{i}"} for i in range(5) for j in range(2)}
        b = {f"p{i}/x{j}": {f"k{i}"} for i in range(5) for j in range(2)}
        data = self.data({"flair": a, "yolov5": b})
        links = [("yolov5", "p0/x0", "p1/x0", "1", "hash")]
        rows = exp3.h3_sample(self.data({"flair": a, "yolov5": {**b, "q/y": {"k"}}}), links)
        self.assertEqual(len({r[0] for r in rows}), 5)  # p0+p1, p2, p3, p4, q
        groups_ = exp3.h3_groups(data, links, ["flair", "yolov5"])
        fixed = {"P1": set(), "P2": None, "P3": None, "P5": {("global", "s")}}
        built = exp3.fold_policies(data, links, groups_, "p0+p1", "flair", fixed)
        self.assertEqual(built["P4"], {("global", f"n{i}") for i in (2, 3, 4)})  # nothing from p0, p1 or the other library
        self.assertEqual(built["P6"], built["P4"] | {("global", "s")})
        self.assertIsNone(built["P2"])

    def test_small_libraries_and_settings_files_do_not_qualify(self):
        big = {f"p{i}/m{j}": {"n"} for i in range(5) for j in range(2)}
        small = dict(list(big.items())[:9])
        self.assertEqual(exp3.qualifying(self.data({"flair": big, "yolov5": small, exp1.SETTINGS_CASE: big}), []), ["flair"])
        with self.assertRaisesRegex(exp1.Stop, "minimum size"):
            exp3.h3_sample(self.data({"yolov5": small}), [])

    def test_repository_in_two_libraries_stops(self):
        big = {f"p{i}/m{j}": {"n"} for i in range(5) for j in range(2)}
        with self.assertRaisesRegex(exp1.Stop, "no rule"):
            exp3.h3_sample(self.data({"flair": big, "pyannote": big}), [])

    def test_other_pytorch_version_needs_an_amendment(self):
        settings = {"adapter": "flair", "versions": {"torch": "2.6.0"}, "enforcer_image": "e", "control_image": "c"}
        with self.assertRaisesRegex(exp1.Stop, "amendment"):
            exp3.check_config({"libraries": {"flair": settings}})
        settings["version_exception"] = {"reason": "r", "evidence": "e", "amendment": "Amendment 3"}
        exp3.check_config({"libraries": {"flair": settings}})
        exp3.check_config({"libraries": {"flair": {**settings, "versions": {"torch": "2.5.0+cpu"}, "version_exception": None}}})

    def test_real_run_needs_torch_version_and_library_commit(self):
        good = {"adapter": "flair", "versions": {"torch": "2.5.0"}, "enforcer_image": "e", "control_image": "c",
                "library_commit": "https://example.invalid/flair@" + "1" * 40}
        machine = {"machine": "a test", "highest_memory": "1g"}
        check = lambda approved=True, **change: exp3.check_config({**machine, "libraries": {"flair": {**good, **change}}}, approved)
        check()
        with self.assertRaisesRegex(exp1.Stop, "no torch"):
            check(versions={"flair": "0.14.0"})
        without = {k: v for k, v in good.items() if k != "library_commit"}
        with self.assertRaisesRegex(exp1.Stop, "library_commit"):
            exp3.check_config({**machine, "libraries": {"flair": without}}, True)
        for bad in (None, "", "none", "1" * 40, "https://example.invalid/flair@" + "1" * 7, "https://example.invalid/flair@main",
                    good["library_commit"] + "1", good["library_commit"] + "\n"):
            with self.subTest(bad=bad), self.assertRaisesRegex(exp1.Stop, "library_commit"):
                check(library_commit=bad)
        check(False, library_commit="none", versions={})  # tests on made-up data

    def test_a_limit_above_the_memory_of_the_machine_stops(self):
        gb = 1 << 30
        config = {"limits": {"memory": "8g"}, "raised_limits": {"a/b": {"memory": "14g"}}}
        exp3.check_memory(config, 15 * gb)
        with self.assertRaisesRegex(exp1.Stop, "a/b: memory 14g"):
            exp3.check_memory(config, 15 * gb - 1)
        with self.assertRaisesRegex(exp1.Stop, "limits: memory 8g"):
            exp3.check_memory({"limits": {"memory": "8g"}}, 8 * gb)
        self.assertGreater(exp3.machine_memory(), 0)

    def test_real_run_needs_the_files_of_the_inference_check(self):
        """Made-up files in the place of PickleBall's."""
        with tempfile.TemporaryDirectory() as folder:
            repository, inputs = Path(folder) / "repository", Path(folder) / "inputs"
            inputs.mkdir()
            for source in exp3.INFERENCE_INPUTS:
                (repository / source).parent.mkdir(parents=True)
                (repository / source).write_bytes(source.encode())
            for missing in (None, "", inputs, Path(folder) / "absent"):
                with self.subTest(missing=missing), self.assertRaisesRegex(exp1.Stop, "must be a folder"):
                    exp3.check_inference_inputs(missing, repository)
            for source in exp3.INFERENCE_INPUTS:
                (inputs / Path(source).name).write_bytes(source.encode())
            exp3.check_inference_inputs(str(inputs), repository)
            (inputs / "test.wav").write_bytes(b"another file")
            with self.assertRaisesRegex(exp1.Stop, "is not PickleBall's"):
                exp3.check_inference_inputs(str(inputs), repository)

    def test_the_files_of_the_inference_check_are_those_of_the_loading_code(self):
        used = set(re.findall(r'INPUTS, "([^"]+)"', (HERE / "exp3_adapters.py").read_text()))
        self.assertEqual(used, {Path(source).name for source in exp3.INFERENCE_INPUTS})
        for source in exp3.INFERENCE_INPUTS:
            self.assertTrue((HERE.parent / source).is_file(), source)

    def test_prepared_config_passes_the_checks_of_a_real_run(self):
        config = json.loads((HERE / "data/exp3_config.json").read_text())
        exp3.check_config(config, True)
        exp3.check_raised(config)
        exp3.check_memory(config, round(15.7 * (1 << 30)))
        for change, problem in (({"highest_memory": None}, "highest_memory must be written"),
                                ({"highest_memory": "12g"}, "above highest_memory"),
                                ({"raised_limits": {"a/b": {"memory": "15g"}}}, "never raised")):
            with self.subTest(problem=problem), self.assertRaisesRegex(exp1.Stop, problem):
                changed = {**config, **change}
                exp3.check_config(changed, True)
                exp3.check_raised(changed)

    def test_when_a_file_counts_as_unavailable(self):
        """Amendment 6, I.1, in a real run: the download log decides, not only a person's word."""
        data = {"flair": {"a/b": {"files": {"m.bin": set()}}}}
        row = [{"repository": "a/b", "file": "m.bin", "note": "n"}]
        entry = lambda day, result, file="m.bin": {"repository": "a/b", "file": file, "time_utc": f"2027-01-{day:02}T10:00:00Z", "result": result}
        gone, server, limit = "failed: HTTP Error 404: Not Found", "failed: HTTP Error 503: busy", "failed: HTTP Error 429: Too Many Requests"
        read = lambda log, approved=True: exp3.read_unavailable(row, log, data, approved)
        self.assertIn("404: Not Found (first try 2027-01-01T10:00:00Z", read([entry(1, gone)])["a/b"])
        self.assertIn("Gated", read([entry(1, "failed: HTTP Error 403: Forbidden; X-Error-Code: GatedRepo")])["a/b"])
        self.assertIn("503", read([entry(1, server), entry(8, server)])["a/b"])
        for name_, log, problem in (
                ("403 that can be a limit", [entry(1, "failed: HTTP Error 403: Forbidden")], "not yet for 7 days"),
                ("no try", [], "no failed download"), ("another file", [entry(1, gone, "other")], "no failed download"),
                ("saved later", [entry(1, gone), entry(2, "saved")], "no failed download"),
                ("too early", [entry(1, server), entry(7, limit)], "not yet for 7 days"),
                ("saved in between", [entry(1, server), entry(2, "saved"), entry(9, server)], "not yet for 7 days")):
            with self.subTest(name_), self.assertRaisesRegex(exp1.Stop, problem):
                read(log)
        self.assertEqual(read([], approved=False), {"a/b": "m.bin: n"})
        with self.assertRaisesRegex(exp1.Stop, "no eligible file"):
            exp3.read_unavailable([{**row[0], "file": "x"}], [], data, True)

    def test_when_the_container_reached_the_highest_memory_limit(self):
        """Amendment 6, J.1. Every condition alone changes the answer."""
        made = lambda kills=1, peak=1 << 30, limit="1g", killed=False: {
            "events": [], "container": {"OOMKilled": killed}, "exit_code": 137, "limits": {"memory": limit}, "timed_out": False, "start_error": None,
            "inside": {"memory_kills": kills, "memory_peak": peak}}
        self.assertTrue(rules.reached_memory(made(), "1g"))
        self.assertTrue(rules.reached_memory(made(kills=0, killed=True), "1024m"))
        for name_, evidence, highest in (("no kill", made(kills=0), "1g"), ("a lower limit", made(limit="512m", peak=1 << 29), "1g"),
                                         ("not full", made(peak=1 << 29), "1g"), ("no peak", made(peak=None), "1g")):
            with self.subTest(name_):
                self.assertFalse(rules.reached_memory(evidence, highest))
        with mock.patch.object(rules, "own_limit", return_value=rules.MEMORY):  # own_limit also asks for a kill; this asks again
            self.assertFalse(rules.reached_memory(made(kills=0), "1g"))

    def test_other_groups_need_their_amendment(self):
        for (name_, value), number in ((("open_pairs", "all-linked"), 8), (("open_pairs", "most-links"), 9), (("h3_status", "exploratory"), 9)):
            self.assertIn(f"Amendment {number}", exp3_settings.SETTINGS[name_][1][value][1])
        approved = "## Amendment {} — point 22\n**Date:** 1 January 2027\n**Approved by:** a made-up name\n"
        with tempfile.TemporaryDirectory() as folder:
            pilot = Path(folder)
            (pilot / "data/exp3").mkdir(parents=True)
            prepared = json.loads((HERE / "data/exp3/settings.json").read_text())
            for changes, number in (({}, 9), ({"open_pairs": {"value": "all-linked", "amendment": 8}, "h3_status": {"value": "registered", "amendment": None}}, 8)):
                with self.subTest(number):
                    (pilot / exp3_settings.FILE).write_text(json.dumps({**prepared, "settings": {**prepared["settings"], **changes}}))
                    (pilot / "amendments.md").write_text(approved.format(5) + approved.format(6))
                    with self.assertRaisesRegex(exp1.Stop, f"no Amendment {number}"):
                        exp3_settings.load(pilot, True)
                    (pilot / "amendments.md").write_text("".join(map(approved.format, (5, 6, number))))
                    exp3_settings.load(pilot, True)

    def test_groups_with_an_open_pair(self):
        """Amendment 8, part E. Without it, the scripts stop at an open pair."""
        with tempfile.TemporaryDirectory() as folder:
            path, link = Path(folder) / "links.csv", ("flair", "a/x", "b/y", "4", "e")
            write = lambda *rows: path.write_bytes(exp1.csv_bytes(("calculation", *exp3.LINK_HEADER), rows))
            other = ("flair", "c/z", "d/w", "4", "e")
            path.write_bytes(exp1.csv_bytes(exp3.LINK_HEADER, [link]))
            for rule in ("none", "all-linked"):
                self.assertEqual(exp3.read_links(path, rule), [link])
            write(("pair not linked", *link), ("pair linked", *link), ("pair linked", *other))
            with self.assertRaisesRegex(exp1.Stop, "needs Amendment 8"):
                exp3.read_links(path)
            self.assertEqual(exp3.read_links(path, "all-linked"), [link, other])
            write(("linked: no pair", *link), ("linked: pair 1", *link), ("linked: pair 1", *other), ("linked: pair 2", *link),
                  ("linked: pair 2", *other), ("linked: pair 1, 2", *link), ("linked: pair 1, 2", *other),
                  ("linked: pair 1, 2", "flair", "e/e", "f/f", "4", "e"))
            self.assertEqual(len(exp3.read_links(path, "all-linked")), 3)
            write(("pair not linked", *link), ("pair not linked", *other), ("pair linked", *link))
            with self.assertRaisesRegex(exp1.Stop, "not the calculation"):
                exp3.read_links(path, "all-linked")
            write(("pair not linked", *link), ("pair linked", *other))
            with self.assertRaisesRegex(exp1.Stop, "no calculation has"):
                exp3.read_links(path, "all-linked")
        prepared = json.loads((HERE / "data/exp3/settings.json").read_text())["settings"]
        self.assertEqual((prepared["open_pairs"], prepared["h3_status"]),
                         ({"value": "most-links", "amendment": 9}, {"value": "exploratory", "amendment": 9}))

    def test_fixed_order_for_a_repository_in_two_libraries(self):
        big = {f"p{i}/m{j}": {"n"} for i in range(5) for j in range(2)}
        rows = exp3.h3_sample(self.data({"flair": big, "yolov5": big}), [], "first-match")
        self.assertEqual((len(rows), {r[4] for r in rows}), (10, {"yolov5"}))

    def test_a_repository_in_two_libraries_does_not_change_the_next_ones(self):
        """m0 of every publisher is in both libraries, a1 and b1 in one of them. Every pair is tried,
        because the libraries are read in alphabetical order and the fixed order is another one."""
        order = exp3_settings.LIBRARY_ORDER
        for first, second in itertools.combinations(order, 2):
            data = self.data({first: {f"p{i}/{m}": {"n"} for i in range(5) for m in ("m0", "a1")},
                              second: {f"p{i}/{m}": {"n"} for i in range(5) for m in ("m0", "b1")}})
            expected = {f"p{i}/{m}": home for i in range(5) for m, home in (("m0", first), ("a1", first), ("b1", second))}
            with self.subTest(first=first, second=second):
                self.assertEqual({r[2]: r[4] for r in exp3.h3_sample(data, [], "first-match")}, expected)

    def test_smaller_libraries_take_part_only_without_a_verdict(self):
        """Amendment 9, F.3: at least two groups. A library with one group is left out and named."""
        data = self.data({"flair": {"p1/a": {"n"}, "p2/b": {"n"}}, "yolov5": {"p1/c": {"n"}, "p1/d": {"n"}},
                          exp1.SETTINGS_CASE: {f"q{i}/s": {"n"} for i in range(12)}})
        self.assertEqual((exp3.qualifying(data, []), exp3.qualifying(data, [], True)), ([], ["flair"]))
        self.assertEqual(exp3.left_out_libraries(data, [], True), ["yolov5"])
        self.assertEqual({r[2] for r in exp3.h3_sample(data, [], "first-match", True)}, {"p1/a", "p2/b"})
        with self.assertRaisesRegex(exp1.Stop, "no H3 sample"):
            exp3.h3_sample(data, [("flair", "p1/a", "p2/b", "listed", "e")], "first-match", True)

    def test_real_run_refuses_drafts_and_an_open_point_22(self):
        with tempfile.TemporaryDirectory() as folder:
            pilot = Path(folder)
            with self.assertRaisesRegex(exp1.Stop, "does not exist"):
                exp3.check_approved(pilot, [])
            (pilot / "preregistration.md").write_text("approved text")
            (pilot / "amendments.md").write_text("Date: [[DATE]]")
            with self.assertRaisesRegex(exp1.Stop, "draft"):
                exp3.check_approved(pilot, [])

    def test_settings_of_a_real_run(self):
        """Every open point needs a value, and a value outside Round 8 an approved amendment."""
        approved = "## Amendment 5 — point 22 and more\n**Date:** 1 January 2027\n**Approved by:** a made-up name\n"
        with tempfile.TemporaryDirectory() as folder:
            pilot = Path(folder)
            (pilot / "data/exp3").mkdir(parents=True)

            def load(text, status="final", **changes):
                (pilot / "amendments.md").write_text(text)
                entries = {n: {"value": next(iter(o)), "amendment": 5} for n, (_, o, _) in exp3_settings.SETTINGS.items()}
                (pilot / exp3_settings.FILE).write_text(json.dumps({"status": status, "settings": {**entries, **changes}}))
                return exp3_settings.load(pilot, True)

            self.assertEqual(load(approved)["point_22"], "entered-only")
            self.assertEqual(load(approved)["small_sample"], "registered-rule")
            for text, changes, problem in (
                ("", {}, "no Amendment 5"), (approved.replace("a made-up name", ""), {}, "Approved by"),
                (approved + "DRAFT", {}, "draft"), (approved.replace("point 22", "rules"), {}, "does not name point 22"),
                (approved, {"point_22": {"value": None}}, "decided first"), (approved, {"point_22": {"value": "x"}}, "cannot be"),
                (approved, {"point_22": {"value": "entered-only"}}, "names no amendment"), (approved, {"status": "TEST"}, "not final"),
                (approved, {"other": {}}, "Unknown"),
            ):
                with self.assertRaisesRegex(exp1.Stop, problem, msg=problem):
                    load(text, **changes)
            (pilot / exp3_settings.FILE).unlink()
            with self.assertRaisesRegex(exp1.Stop, "point_22"):
                exp3_settings.load(pilot, True)
            self.assertIsNone(exp3_settings.load(pilot, False)["point_22"])  # test data leave it open

    def test_prepared_settings_pass_only_with_their_amendments(self):
        """The prepared settings file has a known value everywhere."""
        path = HERE / "data/exp3/settings.json"
        if not path.exists():
            self.skipTest("no prepared settings file")
        self.assertEqual(set(json.loads(path.read_text())["settings"]), set(exp3_settings.SETTINGS))
        text = (HERE / "amendments.md").read_text(encoding="utf-8")
        if all(f"## Amendment {n} " in text for n in (5, 6, 9)):
            self.assertEqual(exp3_settings.load(HERE, True)["open_pairs"], "most-links")
        else:
            with self.assertRaises(exp1.Stop):
                exp3_settings.load(HERE, True)

    def test_every_script_that_is_used_is_recorded(self):
        names = {p.name for p in exp3.own_scripts()}
        self.assertLessEqual({"exp3.py", "exp3_rules.py", "exp3_run.py", "exp3_inside.py", "exp3_worker.py", "exp3_adapters.py",
                              "exp3_settings.py", "exp2.py", "exp2_settings.py", "exp2_trace.py", "exp1.py", "repro.py"}, names)
        loaded = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, '.'); import exp3, exp3_run; print(*sorted("
                                 "getattr(m, '__file__', None) or '' for m in list(sys.modules.values())))"], cwd=HERE, capture_output=True, text=True)
        beside = {Path(p).name for p in loaded.stdout.split() if Path(p).resolve().parent == HERE}
        self.assertTrue(beside)
        self.assertLessEqual(beside, names)

    def test_what_was_known_about_a_candidate(self):
        row = lambda repository: ("g", 1, repository, "h", "ultralytics", "r", "[]")
        found = exp3.overlap([row("A/x"), row("a/new"), row("b/y"), row("Bingsu/yolo-world-mirror")], ["a/X"])
        self.assertEqual([r[3:] for r in found], [("yes", "yes", "no"), ("no", "yes", "no"), ("no", "no", "no"), ("no", "no", "yes")])
    def test_real_mode_needs_committed_inputs(self):
        """In a throwaway repository with made-up text: the gate opens only when all is committed."""
        with tempfile.TemporaryDirectory() as folder:
            pilot = Path(folder) / "pilot"
            (pilot / "data/exp2").mkdir(parents=True)
            for script in [*HERE.glob("exp*.py"), HERE / "repro.py"]:
                (pilot / script.name).write_bytes(script.read_bytes())
            (pilot / "preregistration.md").write_text("made-up text")
            (pilot / "amendments.md").write_text("## Amendment 9: point 22\n**Date:** made up\n**Approved by:** made up\n")
            (pilot / "data/exp3").mkdir()
            (pilot / exp3_settings.FILE).write_text(json.dumps({"status": "final", "settings": {
                n: {"value": next(iter(o)), "amendment": 9} for n, (_, o, _) in exp3_settings.SETTINGS.items()}}))
            (pilot / "data/traces.jsonl").write_text(json.dumps({"repository": "p0/m00"}) + "\n")
            (pilot / "lock.txt").write_text("")
            settings = {"adapter": "flair", "versions": {"torch": "2.5.0"}, "enforcer_image": "e", "control_image": "c", "lockfile": "lock.txt"}
            config = lambda **more: (pilot / "data/exp3_config.json").write_text(json.dumps(
                {"machine": "a test", "highest_memory": "1g", "libraries": {"flair": {**settings, **more}}}))
            config()
            (pilot / exp3.LINKS).write_bytes(exp1.csv_bytes(exp3.LINK_HEADER, []))
            (pilot / exp3.TRACES).write_text("".join(json.dumps({
                "test_case": "flair", "repository": f"p{i}/m{i}{j}", "revision": "1" * 40, "file": "f", "sha256": "0" * 64,
                "globals": [], "invocations": []}) + "\n" for i in range(5) for j in range(2)))
            git = lambda *a: subprocess.run(["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@example.org", *a], check=True, capture_output=True)
            run = lambda command: subprocess.run([sys.executable, "-B", pilot / "exp3.py", command, "--approved-run"], capture_output=True, text=True)
            git("init", "-q")
            self.assertIn("library_commit", run("sample").stderr)
            config(library_commit="https://example.invalid/flair@" + "1" * 40, versions={})
            self.assertIn("no torch", run("sample").stderr)
            config(library_commit="https://example.invalid/flair@" + "1" * 40)
            self.assertIn("STOPPED", run("sample").stderr)
            git("add", "-A")
            git("commit", "-qm", "made up")
            done = run("sample")
            self.assertIn("5 publisher groups, 10 candidates", done.stdout, done.stderr)
            self.assertIn("STOPPED", run("select").stderr)  # h3_sample.csv must be committed first

            # Every policy rests on the shared core, so the later commands need it committed and unchanged.
            (pilot / "policies").mkdir()
            core = [pilot / "policies/p1_core.json", pilot / "policies/p1_core.provenance.json"]
            for file in core:
                file.write_text("{}")
            (pilot / "data/h3_selection.csv").write_bytes(exp1.csv_bytes(exp3.SELECTION_HEADER, []))
            (pilot / "data/h3_skips.csv").write_bytes(exp1.csv_bytes(exp3.SKIP_HEADER, []))
            git("add", "-A")
            git("commit", "-qm", "made up")
            uncommitted = "Commit all inputs|p1_core.*did not match|error-unmatch"
            self.assertNotRegex(run("policies").stderr, uncommitted)
            for file in core:
                for command in ("policies", "load"):
                    with self.subTest(file=file.name, command=command):
                        file.write_text("{ }")
                        self.assertRegex(run(command).stderr, uncommitted)
                        file.write_text("{}")
            git("rm", "-q", "--cached", core[0])
            git("commit", "-qm", "made up")
            self.assertRegex(run("load").stderr, uncommitted)

    def test_download_checks_host_and_hash(self):
        self.assertTrue(exp3.allowed_address("https://cdn-lfs.huggingface.co/x"))
        for bad in ("http://huggingface.co/x", "https://huggingface.co.evil.org/x", "https://example.org/x"):
            self.assertFalse(exp3.allowed_address(bad))
        opener = mock.Mock()
        headers = {}

        class Reply(io.BytesIO):
            pass

        def reply(url, timeout):
            made = Reply(b"made up")
            made.headers = headers
            return made

        opener.open.side_effect = reply
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "a/f.bin"
            with self.assertRaisesRegex(exp1.Stop, "SHA-256"):
                exp3.fetch("a/b", "1" * 40, "f.bin", "0" * 64, target, opener=opener)
            self.assertEqual(list(target.parent.iterdir()), [])
            exp3.fetch("a/b", "1" * 40, "f.bin", hashlib.sha256(b"made up").hexdigest(), target, opener=opener)
            self.assertEqual(target.read_bytes(), b"made up")
            for size, limit in (({}, 6), ({"Content-Length": "7"}, 6)):  # stopped by the size it says, or while reading
                headers.clear()
                headers.update(size)
                other = Path(folder) / "b/f.bin"
                with self.assertRaises(exp3.NoRoom):
                    exp3.fetch("a/b", "1" * 40, "f.bin", hashlib.sha256(b"made up").hexdigest(), other, 6, opener)
                self.assertEqual(list(other.parent.iterdir()), [])
            exp3.fetch("a/b", "1" * 40, "f.bin", hashlib.sha256(b"made up").hexdigest(), other, 7, opener)
        self.assertEqual(opener.open.call_args.args[0], f"https://huggingface.co/a/b/resolve/{'1' * 40}/f.bin")


class Text(unittest.TestCase):
    """The fixed values and names in the code appear in Round 8."""

    def test_values(self):
        found = [p for p in (HERE / "preregistration.md", HERE / "proposals/Final preregistration approval candidate - round 8.md") if p.exists()]
        if not found:
            self.skipTest("the preregistration text is not beside the scripts")
        document = found[0].read_text(encoding="utf-8")
        for part in (*rules.CATEGORIES, exp3.SELECTION_SEED, "at most two retries", "below 10%", "Fisher p < 0.05",
                     "over 10 loads", "61 publisher groups", "2.5.0 by default"):
            self.assertIn(part, document)
        self.assertEqual((rules.MAX_ATTEMPTS, rules.TIMED_LOADS, rules.TARGET_GROUPS), (3, 10, 61))
        for category in ("Clean load", "Load with stand-ins", "Failed load"):
            self.assertTrue(re.search(re.escape(category), document))


if __name__ == "__main__":
    unittest.main()
