import json
import unittest
from pathlib import Path

from src.traffictwin.maut import Criteria, load_scenarios, measurements, rank, utility


class TestMAUT(unittest.TestCase):
    def setUp(self):
        self.data = load_scenarios()

    def test_decreasing_utility(self):
        self.assertEqual([utility(x, 60) for x in (0, 15, 60, 90)], [1, 0.75, 0, 0])
        for value in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                utility(value, 60)

    def test_repeated_runs_and_fixed_plan(self):
        scenario = next(s for s in self.data if s["id"] == "FD104/workday1")
        observed = measurements(scenario, "cameras")
        for value, expected in zip(observed, Criteria(20, 0.3, 21.9, 28.5)):
            self.assertAlmostEqual(value, expected)
        fixed = measurements(scenario, "vanilla")
        self.assertEqual(fixed.wait, fixed.failure20)
        self.assertEqual(fixed.wait, fixed.failure40)

    def test_hierarchy(self):
        scores = rank(self.data)
        self.assertEqual(len(self.data), 9)
        self.assertEqual([s.policy for s in scores], ["ml", "cameras", "vanilla"])
        for row in scores:
            u = row.utilities
            expected = 0.56*u.wait + 0.14*u.spread + 0.15*u.failure20 + 0.15*u.failure40
            self.assertAlmostEqual(row.total, expected)
        self.assertAlmostEqual(scores[0].total, 0.5466851852)

    def test_sensitivity(self):
        self.assertEqual(rank(self.data, normal_weight=0)[0].policy, "vanilla")
        self.assertEqual(rank(self.data, wait_weight=1)[0].policy, "cameras")

    def test_presentation_data(self):
        js = (Path(__file__).resolve().parents[1] / "site/maut.js").read_text(encoding="utf-8")
        snapshot = json.loads(js.split("const localRows = ")[1].split(";")[0])
        expected = [[s["id"], *[[round(x, 1) for x in measurements(s, p)]
                     for p in ("vanilla", "cameras", "ml")]] for s in self.data]
        self.assertEqual(snapshot, expected)
        day = next(s for s in self.data if s["id"] == "FD106/workday1")
        model = next(row for row in rank([day]) if row.policy == "ml")
        self.assertAlmostEqual(model.total, 0.5467833333)
        self.assertEqual(rank(s for s in self.data if s["id"] != "FD106/weekend")[0].policy, "cameras")

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            rank(self.data, normal_weight=1.1)
        with self.assertRaises(ValueError):
            rank([])
        with self.assertRaises(ValueError):
            rank(self.data * 2)
        self.data[0]["repeated"]["ml_f40"]["jammed_runs"] = 1
        with self.assertRaises(ValueError):
            rank(self.data)
