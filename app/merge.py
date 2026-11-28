"""Merge several per-document summaries into one patient record."""

import re
from typing import Any, Callable, Iterable

from app.models import MedicalSummary, PatientInfo
from app.rules import BRAND_TO_GENERIC, KNOWN_GENERICS

_CONFIDENCE_RANK = {"low": 0, "medium": 1, "high": 2}
_MAX_NOTE_LENGTH = 300


def normalize_name(name: str) -> str:
    """Lowercase, trim, and collapse repeated spaces."""
    return re.sub(r"\s+", " ", name.strip().lower())


def generic_name(name: str) -> str:
    """Return the generic drug name found inside a medication name.

    "Coumadin 5mg" -> "warfarin"; unknown names are just normalized.
    """
    for token in re.findall(r"[a-z]+(?:-[a-z]+)*", name.lower()):
        if token in BRAND_TO_GENERIC:
            return BRAND_TO_GENERIC[token]
        if token in KNOWN_GENERICS:
            return token
    return normalize_name(name)


def _merge_group(group: list[Any], conflict_attrs: tuple[str, ...]) -> Any:
    """Merge duplicates of the same fact into a single item."""
    best = max(group, key=lambda item: _CONFIDENCE_RANK[item.confidence])
    merged = best.model_copy(deep=True)
    if len(group) == 1:
        return merged

    notes = [merged.conflict_note] if merged.conflict_note else []
    for attr in conflict_attrs:
        values: dict[str, str] = {}
        for item in group:
            value = getattr(item, attr)
            if value:
                values.setdefault(value, item.source_document)

        if len(values) == 1:
            # Only one document knew this detail, so keep it.
            setattr(merged, attr, next(iter(values)))
        elif len(values) > 1:
            # Documents disagree: never pick a winner, ask a human to check.
            setattr(merged, attr, None)
            merged.needs_review = True
            parts = " vs ".join(f"{v} ({src})" for v, src in values.items())
            notes.append(f"Conflicting {attr}: {parts}")

    if notes:
        merged.conflict_note = "; ".join(notes)[:_MAX_NOTE_LENGTH]
    return merged


def _merge_list(
    items: Iterable[Any],
    key_fn: Callable[[Any], Any],
    conflict_attrs: tuple[str, ...] = (),
) -> list[Any]:
    """Group items by key and merge each group."""
    groups: dict[Any, list[Any]] = {}
    for item in items:
        groups.setdefault(key_fn(item), []).append(item)
    return [_merge_group(group, conflict_attrs) for group in groups.values()]


def _merge_patient(summaries: list[MedicalSummary]) -> PatientInfo:
    """Take the first known value for each demographic field."""
    values: dict[str, Any] = {}
    for field in ("name", "age", "sex"):
        values[field] = next(
            (
                getattr(s.patient, field)
                for s in summaries
                if getattr(s.patient, field) is not None
            ),
            None,
        )
    return PatientInfo(**values)


def merge_summaries(summaries: list[MedicalSummary]) -> MedicalSummary:
    """Combine summaries from several documents into one record.

    Critical flags are not merged; rebuild them with build_critical_flags().
    """

    def collect(field: str) -> list[Any]:
        return [item for s in summaries for item in getattr(s, field)]

    medications = _merge_list(
        collect("medications"),
        lambda m: generic_name(m.name),
        ("start_date", "dose"),
    )
    for med in medications:
        if not med.dose:
            med.needs_review = True  # a medicine without a dose is unsafe to trust

    merged = MedicalSummary(
        patient=_merge_patient(summaries),
        conditions=_merge_list(
            collect("conditions"), lambda c: normalize_name(c.name), ("diagnosed_date",)
        ),
        medications=medications,
        allergies=_merge_list(collect("allergies"), lambda a: normalize_name(a.substance)),
        procedures=_merge_list(
            collect("procedures"), lambda p: normalize_name(p.name), ("date",)
        ),
        lab_results=_merge_list(
            collect("lab_results"), lambda r: (normalize_name(r.test), r.date)
        ),
    )

    notices = [s.demo_notice for s in summaries if getattr(s, "demo_notice", None)]
    if notices and hasattr(merged, "demo_notice"):
        merged.demo_notice = notices[0]
    return merged