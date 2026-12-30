"""The second calculation agrees with exp2.py on made-up data, and notices a changed number.
Run with: python3 -m unittest test_check_exp2"""

import unittest

import check_exp2
import test_exp2
from test_exp2 import quiet


class SecondCalculation(unittest.TestCase):
    build, run_it, rows = test_exp2.Pipeline.build, test_exp2.Pipeline.run_it, test_exp2.Pipeline.rows

    def check(self):
        found = []
        shown = quiet(lambda: found.extend(check_exp2.main(
            ["--pilot", str(self.pilot), "--core59", str(self.repository.core59)])))
        self.assertIn("TEST DATA", shown)
        return found, shown

    def test_agrees(self):
        for static, publishers in (({"flair": 2, "ultralytics": 3, "yolov5": 0}, 10), ({"flair": 1, "ultralytics": 1, "yolov5": 0}, 10),
                                   ({"flair": 3, "ultralytics": 0, "yolov5": 3}, 25), ({"flair": 0, "ultralytics": 0, "yolov5": 0}, 61)):
            with self.subTest(static=static, publishers=publishers):
                self.build(static, publishers=publishers)
                self.run_it()
                found, shown = self.check()
                self.assertEqual(found, [], shown)

    def test_missing_policy_and_gate(self):
        self.build({"flair": 1, "ultralytics": 0, "yolov5": 0}, plan={"flair": {"failures": 10**6}})
        self.run_it()
        found, shown = self.check()
        self.assertEqual(found, [])
        self.assertIn("decision was not checked", shown)
        self.build({"flair": 0, "ultralytics": 0}, cases=("flair", "ultralytics"))
        self.run_it()
        self.assertEqual(self.check()[0], [])

    def test_notices_a_changed_number(self):
        self.build({"flair": 2, "ultralytics": 3, "yolov5": 0})
        self.run_it()
        path = self.pilot / "results/exp2/library_results.csv"
        path.write_text(path.read_text().replace("0.200000", "0.300000", 1))
        self.assertEqual(len(self.check()[0]), 1)
        path = self.pilot / "results/exp2/decision.json"
        path.write_text(path.read_text().replace('"static analysis helps"', '"inconclusive"', 1))
        self.assertEqual(len(self.check()[0]), 2)


if __name__ == "__main__":
    unittest.main()
