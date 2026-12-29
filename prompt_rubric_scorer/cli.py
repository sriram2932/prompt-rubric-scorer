"""Command line interface.

Exit codes: 0 fine, 1 a check failed (an item under the pass mark,
or weighted kappa under the floor), 2 bad input.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import report
from .agreement import agreement_report, disagreements
from .load import coverage_warnings, load_items, load_rubric, load_scores
from .scoring import criterion_results, group_results, paired_prompts, score_items

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_RUBRIC = DATA_DIR / "rubric.json"
DEFAULT_ITEMS = DATA_DIR / "sample_items.json"
DEFAULT_SCORES = DATA_DIR / "sample_scores.csv"


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--rubric", default=str(DEFAULT_RUBRIC))
    parser.add_argument("--items", default=str(DEFAULT_ITEMS))
    parser.add_argument("--scores", default=str(DEFAULT_SCORES))
    parser.add_argument(
        "--format", choices=["text", "md", "csv", "json"], default="text"
    )
    parser.add_argument("--out", help="write output to this file instead")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="prompt-rubric-scorer",
        description="Score model responses against a written rubric.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    score = sub.add_parser("score", help="weighted scores by model and item")
    _add_common(score)
    score.add_argument("--pass-mark", type=float, default=70.0)
    score.add_argument("--no-fail", action="store_true")

    agreement = sub.add_parser("agreement", help="agreement between two raters")
    _add_common(agreement)
    agreement.add_argument("--raters", nargs=2, metavar=("FIRST", "SECOND"))
    agreement.add_argument("--min-kappa", type=float, default=0.6)
    agreement.add_argument("--no-fail", action="store_true")

    split = sub.add_parser("disagreements", help="where raters split widest")
    _add_common(split)
    split.add_argument("--raters", nargs=2, metavar=("FIRST", "SECOND"))
    split.add_argument("--threshold", type=int, default=2)

    rubric = sub.add_parser("rubric", help="print the rubric with anchors")
    rubric.add_argument("--rubric", default=str(DEFAULT_RUBRIC))
    rubric.add_argument("--format", choices=["text", "md"], default="text")
    rubric.add_argument("--out")

    validate = sub.add_parser("validate", help="check all three files")
    validate.add_argument("--rubric", default=str(DEFAULT_RUBRIC))
    validate.add_argument("--items", default=str(DEFAULT_ITEMS))
    validate.add_argument("--scores", default=str(DEFAULT_SCORES))

    template = sub.add_parser("template", help="print blank starter files")
    template.add_argument(
        "--kind", choices=["rubric", "items", "scores"], default="scores"
    )
    return parser


def _load_all(args) -> tuple | None:
    rubric, problems = load_rubric(args.rubric)
    if rubric is None:
        for problem in problems:
            print(problem, file=sys.stderr)
        return None
    items, item_problems = load_items(args.items)
    scores, score_problems = load_scores(args.scores, rubric, items)
    problems = item_problems + score_problems
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return None
    return rubric, items, scores


def _pick_raters(scores, requested) -> tuple[str, str] | None:
    raters = sorted({s.rater for s in scores})
    if requested:
        missing = [r for r in requested if r not in raters]
        if missing:
            print(
                f"unknown rater(s): {', '.join(missing)}. "
                f"Raters in file: {', '.join(raters)}",
                file=sys.stderr,
            )
            return None
        return requested[0], requested[1]
    if len(raters) < 2:
        print("need scores from at least two raters", file=sys.stderr)
        return None
    return raters[0], raters[1]


def _emit(text: str, out: str | None) -> None:
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "template":
        if args.kind == "scores":
            sys.stdout.write("item_id,rater,criterion,score,note\n")
            sys.stdout.write("item-01,rater-a,accuracy,4,\n")
            sys.stdout.write("item-01,rater-a,tamil_fluency,NA,English answer\n")
        elif args.kind == "rubric":
            sys.stdout.write(
                json.dumps(
                    {
                        "name": "my rubric",
                        "criteria": [
                            {
                                "id": "accuracy",
                                "name": "Accuracy",
                                "weight": 3,
                                "scale_min": 1,
                                "scale_max": 5,
                                "description": "Is it right?",
                                "anchors": {"1": "Wrong", "5": "Fully right"},
                            }
                        ],
                    },
                    indent=2,
                )
                + "\n"
            )
        else:
            sys.stdout.write(
                json.dumps(
                    {
                        "items": [
                            {
                                "id": "item-01",
                                "prompt_id": "prompt-01",
                                "prompt": "Your prompt here",
                                "response": "The model answer here",
                                "model": "model-a",
                                "language": "en",
                                "topic": "",
                            }
                        ]
                    },
                    indent=2,
                )
                + "\n"
            )
        return 0

    if args.command == "rubric":
        rubric, problems = load_rubric(args.rubric)
        if rubric is None:
            for problem in problems:
                print(problem, file=sys.stderr)
            return 2
        _emit(report.rubric_text(rubric, markdown=args.format == "md"), args.out)
        return 0

    loaded = _load_all(args)
    if loaded is None:
        return 2
    rubric, items, scores = loaded

    if args.command == "validate":
        warnings = coverage_warnings(rubric, items, scores)
        raters = sorted({s.rater for s in scores})
        print(
            f"OK: {len(rubric.criteria)} criteria, {len(items)} items, "
            f"{len(scores)} scores from {len(raters)} raters "
            f"({', '.join(raters)})."
        )
        for warning in warnings:
            print(f"warning: {warning}")
        return 0

    if args.command == "score":
        if not 0 <= args.pass_mark <= 100:
            print("pass mark must be between 0 and 100", file=sys.stderr)
            return 2
        results = score_items(rubric, items, scores)
        by_model = group_results(rubric, results, "model", args.pass_mark)
        by_language = group_results(rubric, results, "language", args.pass_mark)
        criteria = criterion_results(rubric, scores)
        head_to_head = paired_prompts(results)
        if args.format == "csv":
            text = report.score_csv(results, rubric)
        elif args.format == "json":
            text = report.score_json(
                rubric, results, by_model, criteria, head_to_head, args.pass_mark
            )
        else:
            text = report.score_text(
                rubric, results, by_model, by_language, criteria,
                head_to_head, args.pass_mark, markdown=args.format == "md",
            )
        _emit(text, args.out)
        below = [
            r for r in results
            if r.mean_score is not None and r.mean_score < args.pass_mark
        ]
        return 1 if below and not args.no_fail else 0

    picked = _pick_raters(scores, args.raters)
    if picked is None:
        return 2
    first, second = picked

    if args.command == "agreement":
        rows = agreement_report(rubric, scores, first, second)
        if args.format == "csv":
            text = report.agreement_csv(rows)
        elif args.format == "json":
            text = report.agreement_json(rows, first, second)
        else:
            text = report.agreement_text(
                rows, first, second, markdown=args.format == "md"
            )
        _emit(text, args.out)
        overall = rows[-1]
        weak = (
            overall.weighted_kappa is None
            or overall.weighted_kappa < args.min_kappa
        )
        return 1 if weak and not args.no_fail else 0

    if args.command == "disagreements":
        if args.threshold < 1:
            print("threshold must be at least 1", file=sys.stderr)
            return 2
        rows = disagreements(scores, first, second, args.threshold)
        if args.format == "csv":
            text = report.disagreements_csv(rows)
        elif args.format == "json":
            text = json.dumps(rows, indent=2, ensure_ascii=False) + "\n"
        else:
            text = report.disagreements_text(
                rows, args.threshold, markdown=args.format == "md"
            )
        _emit(text, args.out)
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
