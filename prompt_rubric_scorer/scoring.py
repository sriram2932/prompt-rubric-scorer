"""Weighted rubric scores, per item, per criterion and per model."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from statistics import mean

from .model import Item, Rubric, Score


@dataclass
class ItemResult:
    item: Item
    # rater -> weighted score out of 100, only for raters who scored it
    by_rater: dict[str, float]
    # criterion id -> mean raw score across raters who rated it
    criterion_means: dict[str, float]
    mean_score: float | None
    spread: float | None  # highest rater total minus lowest


@dataclass
class GroupResult:
    name: str
    items: int
    mean_score: float | None
    criterion_means: dict[str, float]
    pass_rate: float | None


def weighted_total(rubric: Rubric, values: dict[str, int | None]) -> float | None:
    """Weighted score out of 100 from raw criterion scores.

    Criteria marked not applicable, or not scored at all, drop out and
    the remaining weights are rescaled. So an English answer is not
    punished for having no Tamil fluency score. Returns None when
    nothing usable was scored.
    """
    total = 0.0
    weight_used = 0.0
    for criterion in rubric.criteria:
        value = values.get(criterion.id)
        if value is None:
            continue
        total += criterion.weight * criterion.normalise(value)
        weight_used += criterion.weight
    if weight_used == 0:
        return None
    return total / weight_used


def score_items(
    rubric: Rubric, items: list[Item], scores: list[Score]
) -> list[ItemResult]:
    by_item_rater: dict[tuple[str, str], dict[str, int | None]] = defaultdict(dict)
    by_item_criterion: dict[tuple[str, str], list[int]] = defaultdict(list)
    for score in scores:
        by_item_rater[(score.item_id, score.rater)][score.criterion_id] = score.value
        if score.value is not None:
            by_item_criterion[(score.item_id, score.criterion_id)].append(score.value)

    results = []
    for item in items:
        by_rater = {}
        for (item_id, rater), values in sorted(by_item_rater.items()):
            if item_id != item.id:
                continue
            total = weighted_total(rubric, values)
            if total is not None:
                by_rater[rater] = total
        criterion_means = {
            criterion.id: mean(by_item_criterion[(item.id, criterion.id)])
            for criterion in rubric.criteria
            if by_item_criterion.get((item.id, criterion.id))
        }
        totals = list(by_rater.values())
        results.append(
            ItemResult(
                item=item,
                by_rater=by_rater,
                criterion_means=criterion_means,
                mean_score=mean(totals) if totals else None,
                spread=(max(totals) - min(totals)) if len(totals) > 1 else None,
            )
        )
    return results


def group_results(
    rubric: Rubric,
    results: list[ItemResult],
    key: str,
    pass_mark: float = 70.0,
) -> list[GroupResult]:
    """Average item scores by model, language or topic.

    Each item counts once, using the mean across its raters first.
    Averaging raw scores instead would let an item with more raters
    outweigh the rest.
    """
    groups: dict[str, list[ItemResult]] = defaultdict(list)
    for result in results:
        groups[getattr(result.item, key) or "(blank)"].append(result)

    out = []
    for name in sorted(groups):
        members = groups[name]
        scored = [r for r in members if r.mean_score is not None]
        criterion_means = {}
        for criterion in rubric.criteria:
            values = [
                r.criterion_means[criterion.id]
                for r in members
                if criterion.id in r.criterion_means
            ]
            if values:
                criterion_means[criterion.id] = mean(values)
        out.append(
            GroupResult(
                name=name,
                items=len(members),
                mean_score=mean([r.mean_score for r in scored]) if scored else None,
                criterion_means=criterion_means,
                pass_rate=(
                    sum(1 for r in scored if r.mean_score >= pass_mark) / len(scored) * 100.0
                    if scored
                    else None
                ),
            )
        )
    return out


def criterion_results(
    rubric: Rubric, scores: list[Score]
) -> list[dict]:
    """Mean, spread and count per criterion across every rating."""
    rows = []
    for criterion in rubric.criteria:
        values = [
            s.value
            for s in scores
            if s.criterion_id == criterion.id and s.value is not None
        ]
        na = sum(
            1 for s in scores if s.criterion_id == criterion.id and s.value is None
        )
        rows.append(
            {
                "criterion": criterion.id,
                "name": criterion.name,
                "weight": criterion.weight,
                "ratings": len(values),
                "not_applicable": na,
                "mean": mean(values) if values else None,
                "lowest": min(values) if values else None,
                "highest": max(values) if values else None,
                "share_at_top": (
                    sum(1 for v in values if v == criterion.scale_max) / len(values) * 100.0
                    if values
                    else None
                ),
            }
        )
    return rows


def paired_prompts(results: list[ItemResult]) -> list[dict]:
    """Head to head on prompts both models answered.

    Overall averages can mislead when models answered different
    prompts. This only compares prompts where both sides have a
    score, and reports wins, losses and ties per pair of models.
    """
    by_prompt: dict[str, dict[str, float]] = defaultdict(dict)
    for result in results:
        if result.mean_score is not None:
            by_prompt[result.item.prompt_id][result.item.model] = result.mean_score

    models = sorted({r.item.model for r in results})
    rows = []
    for i, first in enumerate(models):
        for second in models[i + 1:]:
            margins = [
                scores[first] - scores[second]
                for scores in by_prompt.values()
                if first in scores and second in scores
            ]
            if not margins:
                continue
            rows.append(
                {
                    "first": first,
                    "second": second,
                    "shared_prompts": len(margins),
                    "first_wins": sum(1 for m in margins if m > 0.5),
                    "second_wins": sum(1 for m in margins if m < -0.5),
                    "ties": sum(1 for m in margins if abs(m) <= 0.5),
                    "mean_margin": mean(margins),
                }
            )
    return rows
