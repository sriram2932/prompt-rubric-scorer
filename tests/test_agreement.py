import unittest

from prompt_rubric_scorer.agreement import (
    agreement_for,
    disagreements,
    kappa_label,
    rater_pairs,
)
from prompt_rubric_scorer.model import Criterion, Rubric, Score

RUBRIC = Rubric("test", (Criterion("accuracy", "Accuracy", 1),))
CATS = [1, 2, 3, 4, 5]


class AgreementTests(unittest.TestCase):
    def test_perfect_agreement(self):
        row = agreement_for("x", [(1, 1), (3, 3), (5, 5), (2, 2)], CATS)
        self.assertEqual(row.exact_pct, 100.0)
        self.assertEqual(row.kappa, 1.0)
        self.assertEqual(row.weighted_kappa, 1.0)
        self.assertEqual(row.bias, 0.0)

    def test_known_kappa_value(self):
        # Classic textbook shape: 20 pairs, observed agreement 0.8,
        # both raters split 10/10, so chance agreement is 0.5 and
        # kappa is (0.8 - 0.5) / 0.5 = 0.6.
        pairs = [(1, 1)] * 8 + [(2, 2)] * 8 + [(1, 2)] * 2 + [(2, 1)] * 2
        row = agreement_for("x", pairs, [1, 2])
        self.assertAlmostEqual(row.kappa, 0.6)

    def test_weighted_kappa_rewards_near_misses(self):
        near = agreement_for("x", [(4, 5), (5, 4), (3, 4), (4, 3)] * 3, CATS)
        far = agreement_for("x", [(1, 5), (5, 1), (2, 5), (5, 2)] * 3, CATS)
        self.assertGreater(near.weighted_kappa, far.weighted_kappa)
        # Both have zero exact agreement, so plain kappa cannot tell
        # them apart as clearly.
        self.assertEqual(near.exact_pct, 0.0)
        self.assertEqual(far.exact_pct, 0.0)

    def test_single_score_used_by_both_is_undefined(self):
        row = agreement_for("x", [(4, 4)] * 10, CATS)
        self.assertEqual(row.exact_pct, 100.0)
        self.assertIsNone(row.kappa)
        self.assertIsNone(row.weighted_kappa)

    def test_bias_sign(self):
        row = agreement_for("x", [(5, 3), (4, 3), (5, 4)], CATS)
        self.assertLess(row.bias, 0)
        self.assertAlmostEqual(row.mean_abs_diff, 4 / 3)

    def test_no_pairs(self):
        row = agreement_for("x", [], CATS)
        self.assertEqual(row.pairs, 0)
        self.assertIsNone(row.weighted_kappa)

    def test_kappa_labels(self):
        self.assertEqual(kappa_label(None), "undefined")
        self.assertEqual(kappa_label(-0.1), "worse than chance")
        self.assertEqual(kappa_label(0.5), "moderate")
        self.assertEqual(kappa_label(0.9), "almost perfect")


class PairingTests(unittest.TestCase):
    def setUp(self):
        self.scores = [
            Score("i1", "r1", "accuracy", 5),
            Score("i1", "r2", "accuracy", 3, "too generous"),
            Score("i2", "r1", "accuracy", 4),
            Score("i2", "r2", "accuracy", None),
            Score("i3", "r1", "accuracy", 2),
        ]

    def test_na_and_missing_drop_pairs(self):
        pairs = rater_pairs(RUBRIC, self.scores, "r1", "r2")
        self.assertEqual(pairs["accuracy"], [(5, 3)])
        self.assertEqual(pairs["overall"], [(5, 3)])

    def test_disagreements_threshold_and_notes(self):
        rows = disagreements(self.scores, "r1", "r2", threshold=2)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["gap"], 2)
        self.assertEqual(rows[0]["second_note"], "too generous")
        self.assertEqual(disagreements(self.scores, "r1", "r2", threshold=3), [])


if __name__ == "__main__":
    unittest.main()
