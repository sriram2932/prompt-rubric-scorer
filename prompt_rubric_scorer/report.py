"""Text, Markdown, CSV and JSON rendering. No long dashes anywhere."""

from __future__ import annotations

import csv
import io
import json

from .agreement import Agreement, kappa_label
from .model import Rubric
from .scoring import GroupResult, ItemResult


def _num(value: float | None, digits: int = 1) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def rubric_text(rubric: Rubric, markdown: bool = False) -> str:
    lines = []
    title = f"Rubric: {rubric.name}"
    lines.append(f"# {title}" if markdown else title)
    lines.append("")
    for criterion in rubric.criteria:
        lines.append(
            f"{criterion.name} ({criterion.id}), weight {criterion.weight:g}, "
            f"scale {criterion.scale_min} to {criterion.scale_max}"
        )
        if criterion.description:
            lines.append(f"  {criterion.description}")
        for score in sorted(criterion.anchors):
            lines.append(f"  {score}: {criterion.anchors[score]}")
        lines.append("")
    lines.append(f"Total weight: {rubric.total_weight:g}")
    lines.append(
        "A criterion marked NA drops out and the other weights rescale."
    )
    return "\n".join(lines).rstrip() + "\n"


def score_text(
    rubric: Rubric,
    results: list[ItemResult],
    by_model: list[GroupResult],
    by_language: list[GroupResult],
    criteria: list[dict],
    head_to_head: list[dict],
    pass_mark: float,
    markdown: bool = False,
) -> str:
    lines = []
    heading = "Rubric scores"
    lines.append(f"# {heading}" if markdown else heading)
    lines.append("")
    lines.append(f"Pass mark: {pass_mark:g} out of 100.")
    lines.append("")

    lines.append("## By model" if markdown else "By model")
    for group in by_model:
        lines.append(
            f"  {group.name}: {_num(group.mean_score)} mean over "
            f"{group.items} items, {_num(group.pass_rate, 0)}% at or above "
            "the pass mark"
        )
        parts = [
            f"{cid} {_num(group.criterion_means.get(cid), 2)}"
            for cid in (c.id for c in rubric.criteria)
        ]
        lines.append("    " + ", ".join(parts))
    lines.append("")

    if head_to_head:
        lines.append("## Head to head" if markdown else "Head to head")
        for row in head_to_head:
            lines.append(
                f"  {row['first']} vs {row['second']} on "
                f"{row['shared_prompts']} shared prompts: "
                f"{row['first_wins']} {'win' if row['first_wins'] == 1 else 'wins'}, "
                f"{row['second_wins']} {'loss' if row['second_wins'] == 1 else 'losses'}, "
                f"{row['ties']} {'tie' if row['ties'] == 1 else 'ties'}, mean margin "
                f"{row['mean_margin']:+.1f} points"
            )
        lines.append("")

    lines.append("## By language" if markdown else "By language")
    for group in by_language:
        lines.append(
            f"  {group.name}: {_num(group.mean_score)} mean over "
            f"{group.items} items, {_num(group.pass_rate, 0)}% passing"
        )
    lines.append("")

    lines.append("## By criterion" if markdown else "By criterion")
    for row in criteria:
        lines.append(
            f"  {row['criterion']}: mean {_num(row['mean'], 2)} from "
            f"{row['ratings']} ratings, {row['not_applicable']} marked NA, "
            f"{_num(row['share_at_top'], 0)}% at the top score"
        )
    lines.append("")

    lines.append("## Items, lowest first" if markdown else "Items, lowest first")
    ordered = sorted(
        results, key=lambda r: (r.mean_score is None, r.mean_score or 0)
    )
    for result in ordered:
        raters = ", ".join(
            f"{rater} {_num(total)}"
            for rater, total in sorted(result.by_rater.items())
        )
        lines.append(
            f"  {result.item.id} [{result.item.model}, "
            f"{result.item.language}] {_num(result.mean_score)}"
            + (f" ({raters})" if raters else " (no scores)")
            + (
                f", rater spread {_num(result.spread)}"
                if result.spread is not None
                else ""
            )
        )
    return "\n".join(lines).rstrip() + "\n"


def score_csv(results: list[ItemResult], rubric: Rubric) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["item_id", "prompt_id", "model", "language", "topic", "mean_score"]
        + [c.id for c in rubric.criteria]
        + ["rater_spread"]
    )
    for result in sorted(results, key=lambda r: r.item.id):
        writer.writerow(
            [
                result.item.id,
                result.item.prompt_id,
                result.item.model,
                result.item.language,
                result.item.topic,
                "" if result.mean_score is None else f"{result.mean_score:.2f}",
            ]
            + [
                ""
                if c.id not in result.criterion_means
                else f"{result.criterion_means[c.id]:.2f}"
                for c in rubric.criteria
            ]
            + ["" if result.spread is None else f"{result.spread:.2f}"]
        )
    return buffer.getvalue()


def score_json(
    rubric: Rubric,
    results: list[ItemResult],
    by_model: list[GroupResult],
    criteria: list[dict],
    head_to_head: list[dict],
    pass_mark: float,
) -> str:
    payload = {
        "rubric": rubric.name,
        "pass_mark": pass_mark,
        "by_model": [
            {
                "model": g.name,
                "items": g.items,
                "mean_score": g.mean_score,
                "pass_rate_pct": g.pass_rate,
                "criterion_means": g.criterion_means,
            }
            for g in by_model
        ],
        "head_to_head": head_to_head,
        "by_criterion": criteria,
        "items": [
            {
                "item_id": r.item.id,
                "prompt_id": r.item.prompt_id,
                "model": r.item.model,
                "language": r.item.language,
                "topic": r.item.topic,
                "mean_score": r.mean_score,
                "by_rater": r.by_rater,
                "criterion_means": r.criterion_means,
                "rater_spread": r.spread,
            }
            for r in results
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def agreement_text(
    rows: list[Agreement], first: str, second: str, markdown: bool = False
) -> str:
    lines = []
    heading = f"Rater agreement: {first} vs {second}"
    lines.append(f"# {heading}" if markdown else heading)
    lines.append("")
    for row in rows:
        lines.append(
            f"  {row.label}: {row.pairs} pairs, exact "
            f"{_num(row.exact_pct, 0)}%, within one "
            f"{_num(row.within_one_pct, 0)}%, mean gap "
            f"{_num(row.mean_abs_diff, 2)}, bias {_num(row.bias, 2)}, "
            f"kappa {_num(row.kappa, 3)}, weighted kappa "
            f"{_num(row.weighted_kappa, 3)} "
            f"({kappa_label(row.weighted_kappa)})"
        )
    lines.append("")
    lines.append(
        "Bias is the second rater minus the first, so a negative bias "
        "means the second rater scores lower on average."
    )
    lines.append(
        "Weighted kappa is the number to trust on an ordered scale. "
        "The word labels are rough bands, not verdicts."
    )
    return "\n".join(lines).rstrip() + "\n"


def agreement_csv(rows: list[Agreement]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "criterion", "pairs", "exact_pct", "within_one_pct",
            "mean_abs_diff", "bias", "kappa", "weighted_kappa", "label",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.label, row.pairs,
                "" if row.exact_pct is None else f"{row.exact_pct:.2f}",
                "" if row.within_one_pct is None else f"{row.within_one_pct:.2f}",
                "" if row.mean_abs_diff is None else f"{row.mean_abs_diff:.4f}",
                "" if row.bias is None else f"{row.bias:.4f}",
                "" if row.kappa is None else f"{row.kappa:.4f}",
                "" if row.weighted_kappa is None else f"{row.weighted_kappa:.4f}",
                kappa_label(row.weighted_kappa),
            ]
        )
    return buffer.getvalue()


def agreement_json(rows: list[Agreement], first: str, second: str) -> str:
    payload = {
        "first_rater": first,
        "second_rater": second,
        "rows": [
            {
                "criterion": row.label,
                "pairs": row.pairs,
                "exact_pct": row.exact_pct,
                "within_one_pct": row.within_one_pct,
                "mean_abs_diff": row.mean_abs_diff,
                "bias": row.bias,
                "kappa": row.kappa,
                "weighted_kappa": row.weighted_kappa,
                "label": kappa_label(row.weighted_kappa),
            }
            for row in rows
        ],
    }
    return json.dumps(payload, indent=2) + "\n"


def disagreements_text(rows: list[dict], threshold: int, markdown: bool = False) -> str:
    lines = []
    heading = f"Disagreements of {threshold} points or more"
    lines.append(f"# {heading}" if markdown else heading)
    lines.append("")
    if not rows:
        lines.append("  None. The raters never split that far.")
    for row in rows:
        lines.append(
            f"  {row['item_id']} {row['criterion']}: "
            f"{row['first_rater']} gave {row['first_score']}, "
            f"{row['second_rater']} gave {row['second_score']} "
            f"(gap {row['gap']})"
        )
        for side in ("first", "second"):
            note = row[f"{side}_note"]
            if note:
                lines.append(f"    {row[f'{side}_rater']}: {note}")
    return "\n".join(lines).rstrip() + "\n"


def disagreements_csv(rows: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "item_id", "criterion", "first_rater", "first_score",
            "second_rater", "second_score", "gap", "first_note", "second_note",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row["item_id"], row["criterion"], row["first_rater"],
                row["first_score"], row["second_rater"], row["second_score"],
                row["gap"], row["first_note"], row["second_note"],
            ]
        )
    return buffer.getvalue()
