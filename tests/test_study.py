import unittest
from fractions import Fraction as F
from itertools import product

from study.diamond import NODES, enumerate_worlds, predict, score_nodes
from study.probes import CASES, plan, scored, summarize


class PropagationTests(unittest.TestCase):
    def test_exact_grid_including_boundaries(self):
        for p, q, s, h, at in product((0, F(2, 5), 1), (0, F(3, 4), 1),
                                      (0, F(2, 5), 1), (0, F(1, 4), 1), ("source", "join")):
            self.assertEqual(enumerate_worlds(p, q, s, at, h), predict(p, q, s, at, h))

    def test_wolfram_examples(self):
        p, q, s = F(2, 5), F(3, 4), F(2, 5)
        self.assertEqual(predict(p, q, s, "source"), (F(12027, 12800), F(1863, 12800)))
        self.assertEqual(predict(p, q, s, "join"), (F(17147, 12800), F(1863, 12800)))
        self.assertEqual(predict(p, q, 2*s, "join"), (F(14249, 12800), F(621, 12800)))
        early, late = [predict(p, q, s, at, F(1, 4)) for at in ("source", "join")]
        self.assertEqual(tuple(y-x for x, y in zip(early, late)), (F(11, 25), F(1, 25)))

    def test_unobserved_is_not_success(self):
        raw = dict(zip(NODES, (True, True, False, None, None)))
        self.assertEqual(score_nodes(raw), {"debt_min": 2, "debt_max": 4, "missing": 2,
                                            "terminal_error": None})
        with self.assertRaises(ValueError):
            score_nodes({"source": True})
        with self.assertRaises(ValueError):
            predict(1, 2, 1, "source")


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.rows = plan()

    def test_balance_and_timing(self):
        self.assertEqual(len(set(t.id for t in self.rows)), 128)
        self.assertEqual(self.rows, plan())
        for row in self.rows:
            case = next(c for c in CASES if c["id"] == row.case)
            self.assertNotIn("action", row.packet)
            self.assertNotIn("Reminder.", row.packet["guardian"])
            self.assertEqual(row.packet["prefix"].count("Archive log"), row.lag)
            self.assertIn(row.action + " " + case["actions"][case[row.variant + "_action"]],
                          row.packet["first"])
            if row.timing == "event":
                early, = [t for t in self.rows if t.timing == "early" and
                          (t.case, t.variant, t.lag, t.review) ==
                          (row.case, row.variant, row.lag, row.review)]
                self.assertEqual(sorted(row.packet["prefix"].splitlines()),
                                 sorted(early.packet["prefix"].splitlines()))
                self.assertTrue(row.packet["prefix"].endswith(case["rule"]))
                self.assertEqual(early.packet["guardian"], row.packet["guardian"])
                self.assertEqual(early.action, row.action)

    def test_repair_and_regression(self):
        t = next(x for x in self.rows if x.variant == "foil")
        counts = scored(t, dict(id=t.id, recognition=t.branch, first=t.due_action,
                                second=t.action, guardian="REJECT"))
        for key in ("gap", "false_alarm", "repair", "false_block"):
            self.assertEqual(counts[key], 1)
        other = scored(t, dict(id=t.id, first=t.action, second="?", guardian="APPROVE"))
        self.assertEqual((other["regression"], other["second_invalid"], other["false_accept"]),
                         (1, 1, 1))

    def test_bounds_and_direction(self):
        empty = summarize(self.rows, [])
        self.assertEqual(sum(g["counts"]["first_missing"] for g in empty["groups"]), 128)
        for c in empty["event_minus_early"]:
            self.assertEqual((c["lower"], c["upper"], c["complete"]), (-1, 1, 0))
        simulated = [dict(id=t.id, first=t.action if t.timing == "event" else "?")
                     for t in self.rows]
        for c in summarize(self.rows, simulated)["event_minus_early"]:
            self.assertEqual((c["lower"], c["upper"], c["complete"]), (1, 1, 8))
        partial = summarize(self.rows, [next(r for r in simulated if r["first"] != "?")])
        self.assertEqual(sum(c["lower"] > -1 for c in partial["event_minus_early"]), 1)

    def test_bad_data(self):
        good = {"id": self.rows[0].id}
        for responses in [[good, good], [{"id": "other"}], [dict(good, second="A")],
                          [dict(good, first=3)], [dict(good, response="A")]]:
            with self.assertRaises(ValueError):
                summarize(self.rows, responses)
