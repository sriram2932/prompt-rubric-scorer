"""How well two raters agree, beyond raw percent agreement.

Percent agreement flatters everyone: if most answers are good, two
raters agree often just by both saying 4 or 5. Cohen's kappa corrects
for the agreement you would expect by chance given each rater's own
habits. Because rubric scores are ordered, the quadratic weighted
kappa matters more: a 4 against a 5 is a near miss, a 2 against a 5
is a real disagreement, and the weighted version treats them
differently.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import mean

from .model import Rubric, Score


@dataclass
class Agreement:
    label: str
    pairs: int
    exact_pct: float | None
    within_one_pct: float | None
    mean_abs_diff: float | None
    bias: float | None  # mean of second rater minus first
    kappa: float | None
    weighted_kappa: float | None


def _kappa(pairs: list[tuple[int, int]], categories: list[int], weighted: bool) -> float | None:
    if not pairs or len(categories) < 2:
        return None
    n = len(pairs)
    first_counts = Counter(a for a, _ in pairs)
    second_counts = Counter(b for _, b in pairs)
    span = max(categories) - min(categories)

    def weight(a: int, b: int) -> float:
        if not weighted:
            return 1.0 if a == b else 0.0
        return 1.0 - ((a - b) / span) ** 2

    observed = sum(weight(a, b) for a, b in pairs) / n
    expected = sum(
        weight(a, b) * (first_counts[a] / n) * (second_counts[b] / n)
        for a in categories
        for b in categories
    )
    if expected >= 1.0:
        # Both raters used one identical score for everything. Kappa
        # is undefined, not perfect. Say so instead of printing 1.0.
        return None
    return (observed - expected) / (1.0 - expected)


def agreement_for(
    label: str, pairs: list[tuple[int, int]], categories: list[int]
) -> Agreement:
    if not pairs:
        return Agreement(label, 0, None, None, None, None, None, None)
    return Agreement(
        label=label,
        pairs=len(pairs),
        exact_pct=sum(1 for a, b in pairs if a == b) / len(pairs) * 100.0,
        within_one_pct=sum(1 for a, b in pairs if abs(a - b) <= 1) / len(pairs) * 100.0,
        mean_abs_diff=mean([abs(a - b) for a, b in pairs]),
        bias=mean([b - a for a, b in pairs]),
        kappa=_kappa(pairs, categories, weighted=False),
        weighted_kappa=_kappa(pairs, categories, weighted=True),
    )


def rater_pairs(
    rubric: Rubric, scores: list[Score], first: str, second: str
) -> dict[str, list[tuple[int, int]]]:
    """Paired scores per criterion, plus a pooled 'overall' list.

    Only item and criterion combinations both raters actually scored
    count. A not applicable mark from either side drops the pair.
    """
    lookup: dict[tuple[str, str, str], int | None] = {}
    for score in scores:
        lookup[(score.item_id, score.criterion_id, score.rater)] = score.value

    pairs: dict[str, list[tuple[int, int]]] = defaultdict(list)
    keys = {(item_id, criterion_id) for item_id, criterion_id, _ in lookup}
    for item_id, criterion_id in sorted(keys):
        a = lookup.get((item_id, criterion_id, first))
        b = lookup.get((item_id, criterion_id, second))
        if a is None or b is None:
            continue
        pairs[criterion_id].append((a, b))
        pairs["overall"].append((a, b))
    return dict(pairs)


def agreement_report(
    rubric: Rubric, scores: list[Score], first: str, second: str
) -> list[Agreement]:
    pairs = rater_pairs(rubric, scores, first, second)
    rows = []
    for criterion in rubric.criteria:
        categories = list(range(criterion.scale_min, criterion.scale_max + 1))
        rows.append(
            agreement_for(criterion.id, pairs.get(criterion.id, []), categories)
        )
    # Pooled overall uses the widest scale in the rubric.
    low = min(c.scale_min for c in rubric.criteria)
    high = max(c.scale_max for c in rubric.criteria)
    rows.append(
        agreement_for("overall", pairs.get("overall", []), list(range(low, high + 1)))
    )
    return rows


def disagreements(
    scores: list[Score], first: str, second: str, threshold: int = 2
) -> list[dict]:
    """Item and criterion pairs where raters differ by threshold or more."""
    lookup: dict[tuple[str, str, str], Score] = {}
    for score in scores:
        lookup[(score.item_id, score.criterion_id, score.rater)] = score

    rows = []
    keys = {(item_id, criterion_id) for item_id, criterion_id, _ in lookup}
    for item_id, criterion_id in sorted(keys):
        a = lookup.get((item_id, criterion_id, first))
        b = lookup.get((item_id, criterion_id, second))
        if a is None or b is None or a.value is None or b.value is None:
            continue
        gap = abs(a.value - b.value)
        if gap >= threshold:
            rows.append(
                {
                    "item_id": item_id,
                    "criterion": criterion_id,
                    "first_rater": first,
                    "first_score": a.value,
                    "second_rater": second,
                    "second_score": b.value,
                    "gap": gap,
                    "first_note": a.note,
                    "second_note": b.note,
                }
            )
    rows.sort(key=lambda row: (-row["gap"], row["item_id"], row["criterion"]))
    return rows


def kappa_label(value: float | None) -> str:
    """Plain words for a kappa value, Landis and Koch bands.

    The bands are a rough guide people quote, not a law. The README
    says so, and the raw number is always printed next to the label.
    """
    if value is None:
        return "undefined"
    if value < 0:
        return "worse than chance"
    if value < 0.21:
        return "slight"
    if value < 0.41:
        return "fair"
    if value < 0.61:
        return "moderate"
    if value < 0.81:
        return "substantial"
    return "almost perfect"
