import json
import tempfile
import unittest
from pathlib import Path

from prompt_rubric_scorer.load import (
    coverage_warnings,
    load_items,
    load_rubric,
    load_scores,
)
from prompt_rubric_scorer.model import Criterion, Item, Rubric, Score

RUBRIC = Rubric("test", (Criterion("accuracy", "Accuracy", 3),))
ITEMS = [Item("i1", "p1", "prompt", "response", "model-a")]


def write(tmp, name, text):
    path = Path(tmp) / name
    path.write_text(text, encoding="utf-8")
    return path


class LoadTests(unittest.TestCase):
    def test_rubric_problems_collected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(
                tmp,
                "rubric.json",
                json.dumps(
                    {
                        "criteria": [
                            {"id": "a", "weight": 0},
                            {"id": "a", "weight": 1},
                            {"id": "b", "weight": 1, "scale_min": 5, "scale_max": 5},
                        ]
                    }
                ),
            )
            rubric, problems = load_rubric(path)
            self.assertIsNone(rubric)
            self.assertEqual(len(problems), 3)

    def test_items_duplicate_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(
                tmp,
                "items.json",
                json.dumps(
                    {
                        "items": [
                            {"id": "i1", "prompt": "p", "response": "r", "model": "m"},
                            {"id": "i1", "prompt": "p", "response": "r", "model": "m"},
                            {"id": "i2", "prompt": "", "response": "r", "model": "m"},
                        ]
                    }
                ),
            )
            items, problems = load_items(path)
            self.assertEqual(len(items), 2)
            self.assertEqual(len(problems), 2)

    def test_scores_all_problems_with_line_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(
                tmp,
                "scores.csv",
                "item_id,rater,criterion,score,note\n"
                "i1,r1,accuracy,4,\n"
                "nope,r1,accuracy,4,\n"
                "i1,r1,speed,4,\n"
                "i1,r1,accuracy,9,\n"
                "i1,r1,accuracy,4,duplicate\n"
                "i1,r2,accuracy,four,\n",
            )
            scores, problems = load_scores(path, RUBRIC, ITEMS)
            self.assertEqual(len(scores), 1)
            self.assertEqual(len(problems), 5)
            self.assertTrue(all("line" in p for p in problems))

    def test_na_spellings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(
                tmp,
                "scores.csv",
                "item_id,rater,criterion,score\n"
                "i1,r1,accuracy,NA\n"
                "i1,r2,accuracy,n/a\n",
            )
            scores, problems = load_scores(path, RUBRIC, ITEMS)
            self.assertEqual(problems, [])
            self.assertEqual([s.value for s in scores], [None, None])

    def test_bad_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(tmp, "scores.csv", "item,score\ni1,4\n")
            scores, problems = load_scores(path, RUBRIC, ITEMS)
            self.assertEqual(scores, [])
            self.assertEqual(len(problems), 1)

    def test_coverage_warnings(self):
        warnings = coverage_warnings(
            RUBRIC, ITEMS, [Score("i1", "r1", "accuracy", None)]
        )
        self.assertTrue(any("no usable scores" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
