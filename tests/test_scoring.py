import unittest

from prompt_rubric_scorer.model import Criterion, Item, Rubric, Score
from prompt_rubric_scorer.scoring import (
    criterion_results,
    group_results,
    paired_prompts,
    score_items,
    weighted_total,
)

RUBRIC = Rubric(
    "test",
    (
        Criterion("accuracy", "Accuracy", 3),
        Criterion("tone", "Tone", 1),
        Criterion("tamil_fluency", "Tamil fluency", 2),
    ),
)


def item(item_id, model="model-a", language="en", prompt_id=None):
    return Item(
        id=item_id,
        prompt_id=prompt_id or item_id,
        prompt="p",
        response="r",
        model=model,
        language=language,
    )


class WeightedTotalTests(unittest.TestCase):
    def test_top_scores_give_100(self):
        self.assertEqual(
            weighted_total(RUBRIC, {"accuracy": 5, "tone": 5, "tamil_fluency": 5}),
            100.0,
        )

    def test_bottom_scores_give_0(self):
        self.assertEqual(
            weighted_total(RUBRIC, {"accuracy": 1, "tone": 1, "tamil_fluency": 1}),
            0.0,
        )

    def test_na_rescales_weights(self):
        # Accuracy 5 (100, weight 3), tone 1 (0, weight 1), fluency NA.
        # 300 / 4 = 75, not 300 / 6 = 50.
        self.assertEqual(
            weighted_total(RUBRIC, {"accuracy": 5, "tone": 1, "tamil_fluency": None}),
            75.0,
        )

    def test_missing_criterion_also_rescales(self):
        self.assertEqual(weighted_total(RUBRIC, {"accuracy": 3}), 50.0)

    def test_nothing_scored_is_none(self):
        self.assertIsNone(weighted_total(RUBRIC, {"accuracy": None}))
        self.assertIsNone(weighted_total(RUBRIC, {}))

    def test_weight_matters(self):
        heavy = weighted_total(RUBRIC, {"accuracy": 5, "tone": 5, "tamil_fluency": 1})
        light = weighted_total(RUBRIC, {"accuracy": 1, "tone": 5, "tamil_fluency": 5})
        self.assertGreater(heavy, light)


class ScoreItemsTests(unittest.TestCase):
    def setUp(self):
        self.items = [item("i1"), item("i2", model="model-b")]
        self.scores = [
            Score("i1", "r1", "accuracy", 5),
            Score("i1", "r1", "tone", 3),
            Score("i1", "r2", "accuracy", 3),
            Score("i1", "r2", "tone", 3),
            Score("i2", "r1", "accuracy", 1),
            Score("i2", "r1", "tamil_fluency", None),
        ]

    def test_mean_and_spread_across_raters(self):
        results = score_items(RUBRIC, self.items, self.scores)
        first = results[0]
        # r1: (3*100 + 1*50)/4 = 87.5; r2: (3*50 + 1*50)/4 = 50
        self.assertEqual(first.by_rater, {"r1": 87.5, "r2": 50.0})
        self.assertEqual(first.mean_score, 68.75)
        self.assertEqual(first.spread, 37.5)

    def test_criterion_means_skip_na(self):
        results = score_items(RUBRIC, self.items, self.scores)
        self.assertEqual(results[0].criterion_means["accuracy"], 4.0)
        self.assertNotIn("tamil_fluency", results[1].criterion_means)

    def test_unscored_item(self):
        results = score_items(RUBRIC, [item("x")], [])
        self.assertIsNone(results[0].mean_score)
        self.assertIsNone(results[0].spread)


class GroupTests(unittest.TestCase):
    def test_group_mean_counts_each_item_once(self):
        items = [item("i1"), item("i2")]
        scores = [
            Score("i1", "r1", "accuracy", 5),
            Score("i1", "r2", "accuracy", 5),
            Score("i1", "r3", "accuracy", 5),
            Score("i2", "r1", "accuracy", 1),
        ]
        results = score_items(RUBRIC, items, scores)
        groups = group_results(RUBRIC, results, "model", pass_mark=70)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].mean_score, 50.0)
        self.assertEqual(groups[0].pass_rate, 50.0)

    def test_head_to_head_only_shared_prompts(self):
        items = [
            item("p1-a", "model-a", prompt_id="p1"),
            item("p1-b", "model-b", prompt_id="p1"),
            item("p2-a", "model-a", prompt_id="p2"),
        ]
        scores = [
            Score("p1-a", "r1", "accuracy", 5),
            Score("p1-b", "r1", "accuracy", 3),
            Score("p2-a", "r1", "accuracy", 1),
        ]
        rows = paired_prompts(score_items(RUBRIC, items, scores))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["shared_prompts"], 1)
        self.assertEqual(rows[0]["first_wins"], 1)
        self.assertEqual(rows[0]["mean_margin"], 50.0)

    def test_criterion_results_count_na(self):
        rows = criterion_results(
            RUBRIC,
            [
                Score("i1", "r1", "tamil_fluency", None),
                Score("i1", "r2", "tamil_fluency", 4),
            ],
        )
        fluency = [r for r in rows if r["criterion"] == "tamil_fluency"][0]
        self.assertEqual(fluency["ratings"], 1)
        self.assertEqual(fluency["not_applicable"], 1)
        self.assertEqual(fluency["mean"], 4.0)


if __name__ == "__main__":
    unittest.main()
