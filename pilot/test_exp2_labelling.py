"""Tests of exp2_labelling.py on made-up data."""
import base64
import contextlib
import html
import io
import json
import re
import tempfile
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import exp1
import exp2_labelling as lab
from repro import Stop, csv_bytes, json_bytes

CARD = "# My model\n\nThis is a fine-tuned version of org/base.\nIt <b>detects</b> </script> birds."
ROWS = [("flair", "a/one", "org/base", "card", "This is a fine-tuned version of org/base."),
        ("flair", "b/two", "org/base", "base_model", "org/base")]
REPOSITORIES = [("flair", "a/one"), ("flair", "b/two"), ("flair", "org/base"), ("yolov5", "c/three")]
SNAPSHOT = {"a/one": {"card_text": " ".join(CARD.split())}, "b/two": {"card_text": "", "base_model": "org/base"}}


RATED = {("b/two", "org/base")}
ABOUT = {"name": "Person 1", "relationship": "none", "author": "no", "read_before": "none", "experiment_1": "no", "saw_ai": "no",
         "used_ai": "no", "saw_other": "no", "saw_data": "no", "publish": "no", "details": "none"}


def answers(first, second="no", **extra):
    return {"E2-001": {"decision": first, **extra}, "E2-002": {"decision": second}}


def saved(who, given=None, kind="main", rows=ROWS, missed=(), finished=True, **about):
    return {"listing": lab.listing_hash(rows), "labeller": who, "kind": kind, "finished": finished, "missed": list(missed),
            "answers": given or {}, "declaration": {**ABOUT, "name": f"Person {who}", **about}}


class Pages(unittest.TestCase):
    def page(self, who=1, kind="main", **more):
        return lab.page(ROWS, REPOSITORIES, SNAPSHOT, who, kind, {"a/one": CARD}, **more).decode("utf-8")

    def data(self, page):
        return json.loads(base64.b64decode(re.search(r'atob\("([^"]+)"\)', page).group(1)))

    def test_same_content_for_both(self):
        one, two = (self.data(self.page(w)) for w in (1, 2))
        same = {"labeller": 0, "file": ""}
        self.assertEqual({**one, **same}, {**two, **same})

    def test_pairs_that_ai_rated_go_to_somebody_else(self):
        ids = {w: [s["id"] for s in self.data(self.page(w, rated=RATED))["statements"]] for w in lab.PEOPLE}
        self.assertEqual(ids, {1: ["E2-001"], 2: ["E2-001", "E2-002"], 3: ["E2-002"]})
        third = self.page(3, rated=RATED)
        self.assertEqual([r[1] for r in self.data(third)["repositories"]], ["b/two", "org/base"])
        self.assertNotIn("Experiment 1 AI", third)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_script_of_the_page_is_valid(self):
        script = self.page(1).split("<script>")[1].split("</script>")[0]
        run = subprocess.run(["node", "--check", "-"], input=script.encode(), capture_output=True)
        self.assertEqual(run.returncode, 0, run.stderr.decode())

    def test_reproducible(self):
        self.assertEqual(self.page(), self.page())

    def test_no_answer_and_no_way_out(self):
        page = self.page()
        self.assertEqual(set(self.data(page)["statements"][0]), {"id", *exp1.CANDIDATE_HEADER})
        self.assertIn("default-src 'none'", page)
        self.assertNotIn("https://", page)
        self.assertEqual(page.count("</script>"), 1)  # card text cannot end the script
        self.assertNotIn("@@", page)

    def test_rule_is_word_for_word(self):
        registered = (Path(lab.__file__).parent / "preregistration.md").read_text(encoding="utf-8")
        plain = lambda x: html.unescape(re.sub("<[^>]+>", "", x))
        for paragraph in lab.RULE:
            self.assertIn(paragraph, registered)
            self.assertIn(paragraph.replace("**", ""), plain(self.page()))

    def test_test_pages_are_marked(self):
        self.assertIn("TEST with made-up statements", self.page(test=True))
        self.assertNotIn("TEST with made-up", self.page())


class Added(unittest.TestCase):
    def test_statements_are_merged_without_a_name(self):
        new = dict(zip(exp1.CANDIDATE_HEADER, ("flair", "a/one", "b/two", "card", "It <b>detects</b>")))
        self.assertEqual(lab.merge_missed(ROWS, [{"missed": [new]}, {"missed": [new]}], REPOSITORIES, SNAPSHOT), [tuple(new.values())])

    def test_statement_must_be_in_the_card_and_case(self):
        for change in ({"evidence": "not there"}, {"evidence": ""}, {"repository_b": "c/three"}, {"repository_b": "a/one"}):
            new = {**dict(zip(exp1.CANDIDATE_HEADER, ("flair", "a/one", "b/two", "card", "birds."))), **change}
            with self.assertRaises(Stop):
                lab.merge_missed(ROWS, [{"missed": [new]}, {"missed": []}], REPOSITORIES, SNAPSHOT)


class Combining(unittest.TestCase):
    def test_agreement_is_final(self):
        result, left = lab.combine(ROWS, {1: answers("yes", "yes"), 2: answers("yes", "yes")}, {})
        self.assertEqual((left, [r[5:] for r in result]), ({}, [("yes", "yes", "yes", "")] * 2))

    def test_a_difference_waits_for_its_resolution(self):
        both = {1: answers("yes"), 2: answers("no")}
        result, left = lab.combine(ROWS, both, {})
        self.assertIsNone(result)
        self.assertEqual({i: [a["labeller"] for a in x] for i, x in left.items()}, {"E2-001": [1, 2]})
        for final in ("yes", "no", "unresolved"):
            result, left = lab.combine(ROWS, both, {"E2-001": (final, "the words of the card")})
            self.assertEqual(result[0][5:], ("yes", "no", final, "the words of the card"))
        self.assertIsNone(lab.combine(ROWS, both, {"E2-001": ("yes", " ")})[0])

    def test_an_agreed_answer_cannot_be_changed(self):
        with self.assertRaises(Stop):
            lab.combine(ROWS, {1: answers("no"), 2: answers("no")}, {"E2-001": ("yes", "changed")})

    def test_missing_answer_stops(self):
        with self.assertRaises(Stop):
            lab.combine(ROWS, {1: answers("maybe"), 2: answers("no")}, {})

    def test_the_third_person_replaces_the_author(self):
        given = {1: answers("yes", "yes"), 2: answers("yes", "no"), 3: answers("no", "no")}
        self.assertEqual([r[5:8] for r in lab.combine(ROWS, given, {}, RATED)[0]], [("yes", "yes", "yes"), ("no", "no", "no")])
        with self.assertRaises(Stop):  # an answer of the author does not count there
            lab.combine(ROWS, {1: given[1], 2: given[2]}, {}, RATED)
        self.assertEqual(lab.counts(ROWS, given, RATED)["decided_by_labeller_3_instead_of_1"], ["E2-002"])

    def test_each_discussion_is_for_its_own_two_people(self):
        given = {1: answers("yes", "yes"), 2: answers("no", "no"), 3: answers("no", "yes")}
        _, left = lab.combine(ROWS, given, {}, RATED)
        data = lambda who: json.loads(base64.b64decode(re.search(r'atob\("([^"]+)"\)', lab.page(
            ROWS, REPOSITORIES, SNAPSHOT, who, "discussion", {"a/one": CARD}, 1, left, rated=RATED).decode()).group(1)))
        for who, statement, people in ((12, "E2-001", [1, 2]), (23, "E2-002", [3, 2])):
            page = data(who)
            self.assertEqual([s["id"] for s in page["statements"]], [statement])
            self.assertEqual([f["labeller"] for f in page["statements"][0]["first"]], people)
            self.assertEqual(list(page["cards"]), [page["statements"][0]["repository_a"]])

    def test_registered_script_accepts_the_result(self):
        result, _ = lab.combine(ROWS, {1: answers("yes", "yes"), 2: answers("yes", "yes")}, {})
        rows = [dict(zip(exp1.DECISION_HEADER, r)) for r in result]
        links = exp1.rule4_links([rows[0]], ROWS[:1], {"flair": {"a/one": 1, "org/base": 1}}, SNAPSHOT)
        self.assertEqual(links[0][:4], ("flair", "a/one", "org/base", "4"))

    def test_counts(self):
        found = lab.counts(ROWS, {1: answers("yes", wording_unclear=True), 2: answers("no")})
        self.assertEqual(found, {"statements": 2, "both_yes": 0, "both_no": 1, "first_answers_differ": 1, "wording_unclear": 1,
                                 "decided_by_labeller_3_instead_of_1": []})


class Independence(unittest.TestCase):
    def test_a_third_person_with_only_a_second_page_says_who_they_are(self):
        page = lab.page(ROWS, REPOSITORIES, SNAPSHOT, 3, "follow-up", {"a/one": CARD}, rated=RATED, new=True).decode()
        data = json.loads(base64.b64decode(re.search(r'atob\("([^"]+)"\)', page).group(1)))
        self.assertEqual([q[0] for q in data["declaration"]], [q[0] for q in lab.DECLARATION])
        first = [saved(1, author="yes"), saved(2)]
        lab.check_independence([*first, saved(3, kind="follow-up")])
        for change in ({"author": "yes"}, {"name": "Person 1"}, {"name": ""}):
            with self.assertRaises(Stop, msg=str(change)):
                lab.check_independence([*first, saved(3, kind="follow-up", **change)])

    def test_only_independent_people(self):
        lab.check_independence([saved(1, author="yes"), saved(2), saved(3)])
        for change in ({"saw_ai": "yes"}, {"used_ai": "yes"}, {"saw_other": "yes"}, {"saw_data": "yes"}, {"publish": ""}, {"name": "person 1 "},
                       {"author": "yes"}):
            with self.assertRaises(Stop, msg=str(change)):
                lab.check_independence([saved(1, author="yes"), saved(2, **change)])

    def test_a_hand_in_that_was_interrupted(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "in.txt").write_bytes(b"x")
            with mock.patch.object(lab, "read_answer_file"):
                with mock.patch.object(lab, "json_bytes", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                    lab.receive(folder / "in.txt", folder / "kept", "l", 1, "main")
                (folder / "other.txt").write_bytes(b"y")
                with self.assertRaisesRegex(Stop, "never replaced"):
                    lab.receive(folder / "other.txt", folder / "kept", "l", 1, "main")
                self.assertEqual(lab.receive(folder / "in.txt", folder / "kept", "l", 1, "main")["sha256"], lab.sha256(b"x"))

    def test_files_are_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            path, listing = Path(folder) / "a.txt", lab.listing_hash(ROWS)
            path.write_bytes(lab.encode(saved(1)))
            self.assertNotIn(b"declaration", path.read_bytes())  # not readable at a glance
            self.assertEqual(lab.read_answer_file(path, listing, 1, "main")["labeller"], 1)
            for wrong in ((listing, 2, "main"), ("x", 1, "main"), (listing, 1, "follow-up")):
                with self.assertRaises(Stop):
                    lab.read_answer_file(path, *wrong)
            path.write_bytes(lab.encode(saved(1, finished=False)))
            with self.assertRaisesRegex(Stop, "before every question"):
                lab.read_answer_file(path, listing, 1, "main")


class SecondPage(unittest.TestCase):
    def test_a_statement_added_by_hand_brings_in_a_third_person(self):
        """The list has no pair that AI rated before, but labeller 2 adds one. Every step goes through the commands."""
        with tempfile.TemporaryDirectory() as folder:
            root, cards = Path(folder), {"o/a": "This is a copy of b.", "o/b": "Made from c.", "o/c": "Alone."}
            data = root / "pilot/data/exp2"
            (data / "hf_snapshot/cards").mkdir(parents=True)
            for name, card in cards.items():
                (data / f"hf_snapshot/cards/{name[2:]}.md").write_text(card)
            (data / "hf_snapshot/hf_metadata.json").write_bytes(json_bytes({"trace_sha256": "0", "repositories": [
                {"repository": n, "revision": "1" * 40, "status": "ok", "base_model": None, "files": [], "card_status": "ok",
                 "card": {"file": f"{n[2:]}.md", "sha256": lab.sha256(c.encode())}} for n, c in cards.items()]}))
            rows = [("flair", "o/a", "o/b", "card", "This is a copy of b.")]
            (data / "rule4_candidates.csv").write_bytes(csv_bytes(exp1.CANDIDATE_HEADER, rows))
            (data / "rule4_repositories.json").write_bytes(json_bytes([["flair", n] for n in cards]))
            (data / "rule4_rated_before.json").write_bytes(json_bytes([["o/b", "o/c"]]))
            (data / "repositories.json").write_bytes(json_bytes({"status": "TEST"}))
            received = ["--received", str(root / "in")]

            def run(command, *more):
                with contextlib.redirect_stdout(io.StringIO()):
                    lab.main([command, "--pilot", str(root / "pilot"), *more])

            added = dict(zip(exp1.CANDIDATE_HEADER, ("flair", "o/b", "o/c", "card", "Made from c.")))
            for who, missed in ((1, ()), (2, [added])):
                (root / "saved.txt").write_bytes(lab.encode(saved(who, {"E2-001": {"decision": "yes"}}, rows=rows, missed=missed)))
                run("receive", *received, "--file", str(root / "saved.txt"), "--labeller", str(who))
            run("follow-up", *received, "--out", str(root / "second"))
            asked = {}
            for path in (root / "second").iterdir():
                found = json.loads(base64.b64decode(re.search(r'atob\("([^"]+)"\)', path.read_text(encoding="utf-8")).group(1)))
                asked[found["labeller"]] = [q[0] for q in found["declaration"]]
            self.assertEqual(asked, {2: [q[0] for q in lab.DECLARATION if q[3]], 3: [q[0] for q in lab.DECLARATION]})


if __name__ == "__main__":
    unittest.main()
