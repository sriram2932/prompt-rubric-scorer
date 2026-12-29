"""Loading and validating the rubric, items and scores files.

Validation collects every problem it can find, with line numbers for
the CSV, instead of stopping at the first one. Fixing a scores file
one error per run is miserable.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .model import Criterion, Item, Rubric, Score

NA_VALUES = {"", "na", "n/a", "none", "-"}


def load_rubric(path: str | Path) -> tuple[Rubric | None, list[str]]:
    problems: list[str] = []
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"rubric: cannot read {path}: {exc}"]

    criteria = []
    seen: set[str] = set()
    entries = raw.get("criteria")
    if not isinstance(entries, list) or not entries:
        return None, ["rubric: 'criteria' must be a non-empty list"]
    for index, entry in enumerate(entries, start=1):
        where = f"rubric criterion {index}"
        if not isinstance(entry, dict):
            problems.append(f"{where}: not an object")
            continue
        cid = str(entry.get("id", "")).strip()
        if not cid:
            problems.append(f"{where}: missing id")
            continue
        if cid in seen:
            problems.append(f"{where}: duplicate id {cid!r}")
            continue
        seen.add(cid)
        try:
            weight = float(entry.get("weight", 1))
        except (TypeError, ValueError):
            problems.append(f"{where} ({cid}): weight is not a number")
            continue
        if weight <= 0:
            problems.append(f"{where} ({cid}): weight must be above zero")
            continue
        scale_min = entry.get("scale_min", 1)
        scale_max = entry.get("scale_max", 5)
        if not isinstance(scale_min, int) or not isinstance(scale_max, int):
            problems.append(f"{where} ({cid}): scale bounds must be whole numbers")
            continue
        if scale_max <= scale_min:
            problems.append(f"{where} ({cid}): scale_max must exceed scale_min")
            continue
        anchors = {}
        for key, text in (entry.get("anchors") or {}).items():
            try:
                anchors[int(key)] = str(text)
            except (TypeError, ValueError):
                problems.append(f"{where} ({cid}): anchor key {key!r} is not a score")
        criteria.append(
            Criterion(
                id=cid,
                name=str(entry.get("name", cid)),
                weight=weight,
                description=str(entry.get("description", "")),
                scale_min=scale_min,
                scale_max=scale_max,
                anchors=anchors,
            )
        )
    if problems:
        return None, problems
    return Rubric(name=str(raw.get("name", "rubric")), criteria=tuple(criteria)), []


def load_items(path: str | Path) -> tuple[list[Item], list[str]]:
    problems: list[str] = []
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [], [f"items: cannot read {path}: {exc}"]
    entries = raw.get("items") if isinstance(raw, dict) else raw
    if not isinstance(entries, list) or not entries:
        return [], ["items: expected a non-empty list of items"]

    items = []
    seen: set[str] = set()
    for index, entry in enumerate(entries, start=1):
        where = f"items entry {index}"
        if not isinstance(entry, dict):
            problems.append(f"{where}: not an object")
            continue
        item_id = str(entry.get("id", "")).strip()
        if not item_id:
            problems.append(f"{where}: missing id")
            continue
        if item_id in seen:
            problems.append(f"{where}: duplicate id {item_id!r}")
            continue
        seen.add(item_id)
        for field_name in ("prompt", "response", "model"):
            if not str(entry.get(field_name, "")).strip():
                problems.append(f"{where} ({item_id}): missing {field_name}")
        items.append(
            Item(
                id=item_id,
                prompt_id=str(entry.get("prompt_id", item_id)),
                prompt=str(entry.get("prompt", "")),
                response=str(entry.get("response", "")),
                model=str(entry.get("model", "")),
                language=str(entry.get("language", "en")),
                topic=str(entry.get("topic", "")),
            )
        )
    return items, problems


def load_scores(
    path: str | Path, rubric: Rubric, items: list[Item]
) -> tuple[list[Score], list[str]]:
    problems: list[str] = []
    item_ids = {item.id for item in items}
    scores: list[Score] = []
    seen: set[tuple[str, str, str]] = set()
    try:
        handle = Path(path).open(newline="", encoding="utf-8-sig")
    except OSError as exc:
        return [], [f"scores: cannot read {path}: {exc}"]
    with handle:
        reader = csv.DictReader(handle)
        required = {"item_id", "rater", "criterion", "score"}
        if reader.fieldnames is None or not required.issubset(
            {name.strip() for name in reader.fieldnames}
        ):
            return [], [
                "scores: header must include item_id, rater, criterion, score"
            ]
        for line, row in enumerate(reader, start=2):
            item_id = (row.get("item_id") or "").strip()
            rater = (row.get("rater") or "").strip()
            criterion_id = (row.get("criterion") or "").strip()
            raw_score = (row.get("score") or "").strip()
            where = f"scores line {line}"
            if not item_id and not rater and not criterion_id:
                continue
            if item_id not in item_ids:
                problems.append(f"{where}: unknown item {item_id!r}")
                continue
            criterion = rubric.criterion(criterion_id)
            if criterion is None:
                problems.append(f"{where}: unknown criterion {criterion_id!r}")
                continue
            if not rater:
                problems.append(f"{where}: missing rater")
                continue
            key = (item_id, rater, criterion_id)
            if key in seen:
                problems.append(
                    f"{where}: duplicate score for {item_id} by {rater} on {criterion_id}"
                )
                continue
            seen.add(key)
            if raw_score.lower() in NA_VALUES:
                value = None
            else:
                try:
                    value = int(raw_score)
                except ValueError:
                    problems.append(
                        f"{where}: score {raw_score!r} is not a whole number or NA"
                    )
                    continue
                if not criterion.scale_min <= value <= criterion.scale_max:
                    problems.append(
                        f"{where}: score {value} outside "
                        f"{criterion.scale_min} to {criterion.scale_max} for {criterion_id}"
                    )
                    continue
            scores.append(
                Score(
                    item_id=item_id,
                    rater=rater,
                    criterion_id=criterion_id,
                    value=value,
                    note=(row.get("note") or "").strip(),
                )
            )
    return scores, problems


def coverage_warnings(
    rubric: Rubric, items: list[Item], scores: list[Score]
) -> list[str]:
    """Gaps that are not errors but change what the numbers mean."""
    warnings = []
    raters = sorted({s.rater for s in scores})
    scored_items = {s.item_id for s in scores if s.value is not None}
    for item in items:
        if item.id not in scored_items:
            warnings.append(f"item {item.id} has no usable scores")
    for rater in raters:
        rated = {
            (s.item_id, s.criterion_id) for s in scores if s.rater == rater
        }
        expected = len(items) * len(rubric.criteria)
        if len(rated) < expected:
            warnings.append(
                f"rater {rater} scored {len(rated)} of {expected} "
                "item and criterion combinations"
            )
    return warnings
