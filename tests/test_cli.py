import contextlib
import io
import json
import unittest

from prompt_rubric_scorer.cli import main


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_validate_sample(self):
        code, out, _ = run(["validate"])
        self.assertEqual(code, 0)
        self.assertIn("4 criteria, 24 items, 192 scores", out)

    def test_score_sample_numbers(self):
        # These are the numbers quoted in the README. If the sample
        # data changes, this test should fail and the README should
        # be updated with it.
        code, out, _ = run(["score", "--no-fail"])
        self.assertEqual(code, 0)
        self.assertIn("model-a: 81.5 mean over 12 items, 92%", out)
        self.assertIn("model-b: 56.8 mean over 12 items, 25%", out)
        self.assertIn("10 wins, 1 loss, 1 tie, mean margin +24.7", out)
        self.assertIn("accuracy 4.62", out)
        self.assertIn("tamil_fluency 4.25", out)

    def test_score_exit_one_below_pass_mark(self):
        code, _, _ = run(["score"])
        self.assertEqual(code, 1)

    def test_agreement_sample_numbers(self):
        code, out, _ = run(["agreement", "--no-fail"])
        self.assertEqual(code, 0)
        self.assertIn("overall: 84 pairs, exact 63%", out)
        self.assertIn("weighted kappa 0.736 (substantial)", out)
        self.assertIn("tone: 24 pairs, exact 50%", out)
        self.assertIn("weighted kappa 0.411 (moderate)", out)

    def test_agreement_exit_codes(self):
        code, _, _ = run(["agreement"])
        self.assertEqual(code, 0)  # 0.736 clears the 0.6 floor
        code, _, _ = run(["agreement", "--min-kappa", "0.8"])
        self.assertEqual(code, 1)

    def test_disagreements_are_both_tone(self):
        code, out, _ = run(["disagreements"])
        self.assertEqual(code, 0)
        self.assertIn("p06-b tone", out)
        self.assertIn("p09-b tone", out)

    def test_json_and_csv_formats(self):
        code, out, _ = run(["score", "--format", "json", "--no-fail"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(len(payload["items"]), 24)
        code, out, _ = run(["agreement", "--format", "csv", "--no-fail"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("criterion,pairs,"))

    def test_unknown_rater_is_bad_input(self):
        code, _, err = run(["agreement", "--raters", "rater-1", "nobody"])
        self.assertEqual(code, 2)
        self.assertIn("unknown rater", err)

    def test_rubric_and_template(self):
        code, out, _ = run(["rubric"])
        self.assertEqual(code, 0)
        self.assertIn("Tamil fluency", out)
        code, out, _ = run(["template", "--kind", "scores"])
        self.assertEqual(code, 0)
        self.assertIn("item_id,rater,criterion,score,note", out)


if __name__ == "__main__":
    unittest.main()
