"""Build the one-page, ER-ready summary from one or more extracted summaries."""

import re
from itertools import chain
from pathlib import Path
from typing import Iterable, Optional

from app.extractor import ExtractionError, extract_summary
from app.flags import InteractionFinding, build_critical_flags, check_interactions
from app.merge import generic_name, merge_summaries
from app.models import (
    Allergy,
    Condition,
    CriticalFlag,
    LabResult,
    MedicalSummary,
    Medication,
    PatientInfo,
    Procedure,
    StrictModel,
)
from app.rules import BRAND_TO_GENERIC, KNOWN_GENERICS

DISCLAIMER = (
    "This summary was produced by software from the documents listed. It supports, "
    "and does not replace, a clinician's judgment, and it is not medical advice. "
    "Items marked 'Needs review' have not been confirmed."
)


class ERSummary(StrictModel):
    """Everything shown on the one-page emergency summary."""

    patient: PatientInfo
    critical_flags: list[CriticalFlag]
    interactions: list[InteractionFinding]
    duplicate_warnings: list[str]
    conditions: list[Condition]
    medications: list[Medication]
    allergies: list[Allergy]
    procedures: list[Procedure]
    lab_results: list[LabResult]
    review_items: list[str]
    source_documents: list[str]
    demo_notice: Optional[str] = None
    disclaimer: str = DISCLAIMER

    def patient_line(self) -> str:
        """One readable line about the patient."""
        parts = [self.patient.name or "Name not stated"]
        if self.patient.age is not None:
            parts.append(f"{self.patient.age} years")
        if self.patient.sex:
            parts.append(self.patient.sex)
        return ", ".join(parts)


def _label(fact) -> str:
    """Return a short human-readable name for any fact."""
    for attr in ("name", "substance", "test", "label"):
        value = getattr(fact, attr, None)
        if value:
            return value
    return "item"


def _reason(fact) -> str:
    """Explain why a fact needs a human to check it."""
    if fact.conflict_note:
        return fact.conflict_note
    if isinstance(fact, Medication) and not fact.dose:
        return "dose not stated"
    if fact.confidence == "low":
        return "low confidence extraction"
    return "please confirm"


def _review_items(summary: MedicalSummary) -> list[str]:
    """List every fact that a person should double-check."""
    groups = (
        ("Condition", summary.conditions),
        ("Medication", summary.medications),
        ("Allergy", summary.allergies),
        ("Procedure", summary.procedures),
        ("Lab result", summary.lab_results),
    )
    items: list[str] = []
    for kind, facts in groups:
        for fact in facts:
            if fact.needs_review:
                items.append(
                    f"{kind}: {_label(fact)} - {_reason(fact)} (source: {fact.source_document})"
                )
    return items


def _source_documents(summary: MedicalSummary) -> list[str]:
    """Collect the names of every document that contributed a fact."""
    facts = chain(
        summary.conditions,
        summary.medications,
        summary.allergies,
        summary.procedures,
        summary.lab_results,
    )
    return sorted({fact.source_document for fact in facts})


def _drug_word(name: str) -> Optional[str]:
    """Return the brand or generic word recognised inside a medication name."""
    for token in re.findall(r"[a-z]+(?:-[a-z]+)*", name.lower()):
        if token in BRAND_TO_GENERIC or token in KNOWN_GENERICS:
            return token
    return None


def find_duplicate_therapy(summaries: list[MedicalSummary]) -> list[str]:
    """Warn when one drug is listed under two names (for example brand and generic).

    Merging silently combines such entries, so this check runs on the
    un-merged summaries to catch a possible double dose.
    """
    words_by_generic: dict[str, set[str]] = {}
    for summary in summaries:
        for med in summary.medications:
            word = _drug_word(med.name)
            if word:
                words_by_generic.setdefault(generic_name(med.name), set()).add(word)

    warnings: list[str] = []
    for generic, words in sorted(words_by_generic.items()):
        if len(words) > 1:
            names = " and ".join(f"'{word}'" for word in sorted(words))
            warnings.append(
                f"Possible duplicate therapy: {names} are the same drug ({generic}). "
                "Confirm the patient is not taking it twice."
            )
    return warnings


def build_er_summary(summaries: list[MedicalSummary]) -> ERSummary:
    """Merge per-document summaries and add flags, interactions and review items."""
    merged = merge_summaries(summaries)
    return ERSummary(
        patient=merged.patient,
        critical_flags=build_critical_flags(merged),
        interactions=check_interactions(merged),
        duplicate_warnings=find_duplicate_therapy(summaries),
        conditions=merged.conditions,
        medications=merged.medications,
        allergies=merged.allergies,
        procedures=merged.procedures,
        lab_results=merged.lab_results,
        review_items=_review_items(merged),
        source_documents=_source_documents(merged),
        demo_notice=getattr(merged, "demo_notice", None),
    )


def summarize_files(paths: Iterable[Path]) -> tuple[Optional[ERSummary], list[ExtractionError]]:
    """Extract every file, then build one summary from the ones that worked."""
    summaries: list[MedicalSummary] = []
    failures: list[ExtractionError] = []
    for path in paths:
        result = extract_summary(path)
        if isinstance(result, ExtractionError):
            failures.append(result)
        else:
            summaries.append(result)
    if not summaries:
        return None, failures
    return build_er_summary(summaries), failures


def to_plain_text(er: ERSummary) -> str:
    """Render the summary as plain text that can be copied or printed."""
    lines = ["EMERGENCY SUMMARY", er.patient_line(), ""]

    def section(title: str, rows: list[str]) -> None:
        lines.append(title.upper())
        if rows:
            lines.extend(f"- {row}" for row in rows)
        else:
            lines.append("- None found")
        lines.append("")

    section(
        "Critical flags",
        [f"{f.label} ({f.severity or 'unrated'}): {f.reason}" for f in er.critical_flags],
    )
    section(
        "Possible interactions",
        [f"{' + '.join(i.drugs)} ({i.severity}): {i.reason} {i.advice}" for i in er.interactions]
        + er.duplicate_warnings,
    )
    section(
        "Allergies",
        [f"{a.substance} - {a.reaction or 'reaction not stated'}" for a in er.allergies],
    )
    section(
        "Medications",
        [
            f"{m.name} - {m.dose or 'dose not stated'} - {m.frequency or 'frequency not stated'}"
            for m in er.medications
        ],
    )
    section("Conditions", [f"{c.name} ({c.status})" for c in er.conditions])
    section("Procedures", [f"{p.name} - {p.date or 'date not stated'}" for p in er.procedures])
    section(
        "Lab results",
        [f"{r.test}: {r.value} {r.unit or ''}".strip() for r in er.lab_results],
    )
    section("Needs review", er.review_items)
    section("Source documents", er.source_documents)
    lines.append(er.disclaimer)
    return "\n".join(lines)
def extract_files(
    paths: Iterable[Path], *, use_cache: bool = True
) -> tuple[list[MedicalSummary], list[ExtractionError]]:
    """Extract every file and return the successes and failures separately."""
    summaries: list[MedicalSummary] = []
    failures: list[ExtractionError] = []
    for path in paths:
        result = extract_summary(path, use_cache=use_cache)
        if isinstance(result, ExtractionError):
            failures.append(result)
        else:
            summaries.append(result)
    return summaries, failures


def finalize_summary(merged: MedicalSummary, duplicate_warnings: list[str]) -> ERSummary:
    """Build the final ER summary from an already merged (and reviewed) record.

    Duplicate-therapy warnings must be found before merging, so they are
    passed in and attached here.
    """
    er = build_er_summary([merged])
    return er.model_copy(update={"duplicate_warnings": duplicate_warnings})
    
    