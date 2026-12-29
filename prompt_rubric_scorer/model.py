"""Core data types for prompt-rubric-scorer."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Criterion:
    """One rubric criterion, scored on an integer scale."""

    id: str
    name: str
    weight: float
    description: str = ""
    scale_min: int = 1
    scale_max: int = 5
    anchors: dict[int, str] = field(default_factory=dict)

    def normalise(self, score: float) -> float:
        """Map a raw score onto 0 to 100."""
        span = self.scale_max - self.scale_min
        if span <= 0:
            raise ValueError(f"criterion {self.id} has an empty scale")
        return (score - self.scale_min) / span * 100.0


@dataclass(frozen=True)
class Rubric:
    name: str
    criteria: tuple[Criterion, ...]

    def criterion(self, criterion_id: str) -> Criterion | None:
        for item in self.criteria:
            if item.id == criterion_id:
                return item
        return None

    @property
    def total_weight(self) -> float:
        return sum(item.weight for item in self.criteria)


@dataclass(frozen=True)
class Item:
    """One prompt and one model response to it."""

    id: str
    prompt_id: str
    prompt: str
    response: str
    model: str
    language: str = "en"
    topic: str = ""


@dataclass(frozen=True)
class Score:
    """One rater scoring one item on one criterion.

    A score of None means the rater marked it not applicable, for
    example Tamil fluency on an English answer. Not applicable is
    different from missing: it is a deliberate mark, and it is left
    out of every average instead of counting as zero.
    """

    item_id: str
    rater: str
    criterion_id: str
    value: int | None
    note: str = ""
