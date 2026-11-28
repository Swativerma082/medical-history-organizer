"""Deterministic safety logic: critical flags and possible-interaction checks.

Wording is deliberately cautious. Nothing here is a diagnosis.
"""

from typing import Any, Literal

from app.merge import generic_name, normalize_name
from app.models import CriticalFlag, MedicalSummary, StrictModel
from app.rules import (
    ALLERGY_CLASSES,
    ANTICOAGULANTS,
    ANTIPLATELETS,
    DIABETES_KEYWORDS,
    IMPLANT_KEYWORDS,
    INTERACTION_RULES,
)

ADVICE = "Possible interaction. Confirm with a clinician or pharmacist."
_SEVERITY_ORDER = {"high": 0, "moderate": 1}


class InteractionFinding(StrictModel):
    """One possible drug-drug or drug-allergy concern."""

    kind: Literal["drug_drug", "drug_allergy"]
    drugs: list[str]
    reason: str
    severity: Literal["high", "moderate"]
    source_documents: list[str]
    advice: str = ADVICE


def _make_flag(fact: Any, label: str, reason: str, severity: str) -> CriticalFlag:
    """Build a CriticalFlag that inherits provenance from the underlying fact."""
    return CriticalFlag(
        label=label,
        reason=reason,
        severity=severity,
        confidence=fact.confidence,
        source_document=fact.source_document,
        source_quote=fact.source_quote,
        needs_review=fact.needs_review,
    )


def build_critical_flags(summary: MedicalSummary) -> list[CriticalFlag]:
    """List what an emergency clinician should notice first."""
    flags: list[CriticalFlag] = []
    seen: set[str] = set()

    def add(fact: Any, label: str, reason: str, severity: str) -> None:
        if label.lower() in seen:  # never show the same flag twice
            return
        seen.add(label.lower())
        flags.append(_make_flag(fact, label, reason, severity))

    for med in summary.medications:
        drug = generic_name(med.name)
        if drug in ANTICOAGULANTS:
            add(med, "Blood thinner (anticoagulant)",
                f"Takes {med.name}; bleeding risk is relevant for injury or procedures.",
                "high")
        elif drug in ANTIPLATELETS:
            add(med, "Antiplatelet medicine",
                f"Takes {med.name}; may increase bleeding risk.", "moderate")
        if "insulin" in med.name.lower():
            add(med, "Insulin use",
                f"Takes {med.name}; blood sugar may drop or rise quickly.", "high")

    for allergy in summary.allergies:
        reaction = allergy.reaction or "reaction not documented"
        add(allergy, f"Allergy: {allergy.substance}", f"Documented allergy ({reaction}).", "high")

    named_facts = [(p, p.name) for p in summary.procedures] + [
        (c, c.name) for c in summary.conditions
    ]
    for fact, name in named_facts:
        if any(word in name.lower() for word in IMPLANT_KEYWORDS):
            add(fact, f"Implant/device: {name}",
                "A device is present; relevant for imaging and procedures.", "moderate")

    for condition in summary.conditions:
        if any(word in condition.name.lower() for word in DIABETES_KEYWORDS):
            add(condition, "Diabetes", "Blood sugar management matters during emergency care.",
                "moderate")

    flags.sort(key=lambda f: _SEVERITY_ORDER.get(f.severity or "", 2))
    return flags


def check_interactions(summary: MedicalSummary) -> list[InteractionFinding]:
    """Find possible drug-drug and drug-allergy concerns.

    All listed medicines are treated as current, since the schema has no
    start/stop status.
    """
    findings: list[InteractionFinding] = []
    meds_by_generic: dict[str, list[Any]] = {}
    for med in summary.medications:
        meds_by_generic.setdefault(generic_name(med.name), []).append(med)

    for rule in INTERACTION_RULES:
        first = meds_by_generic.get(rule["drug_a"])
        second = meds_by_generic.get(rule["drug_b"])
        if first and second:
            findings.append(
                InteractionFinding(
                    kind="drug_drug",
                    drugs=[first[0].name, second[0].name],
                    reason=rule["effect"],
                    severity=rule["severity"],
                    source_documents=sorted({first[0].source_document, second[0].source_document}),
                )
            )

    reported: set[tuple[str, str]] = set()
    for allergy in summary.allergies:
        related = ALLERGY_CLASSES.get(generic_name(allergy.substance), set())
        for drug, meds in meds_by_generic.items():
            if drug in related and (normalize_name(allergy.substance), drug) not in reported:
                reported.add((normalize_name(allergy.substance), drug))
                findings.append(
                    InteractionFinding(
                        kind="drug_allergy",
                        drugs=[meds[0].name],
                        reason=(
                            f"Documented {allergy.substance} allergy; "
                            f"{meds[0].name} is in the same drug family."
                        ),
                        severity="high",
                        source_documents=sorted({allergy.source_document, meds[0].source_document}),
                    )
                )
    return findings