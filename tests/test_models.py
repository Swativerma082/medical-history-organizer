"""Tests for the Day 1 Pydantic schema and expected JSON sample files."""

import json
from pathlib import Path

from pydantic import ValidationError
import pytest

from app.models import (
    Allergy,
    Condition,
    LabResult,
    MedicalSummary,
    Medication,
    Procedure,
)

EXPECTED_DIR = Path(__file__).resolve().parent.parent / "samples" / "expected"


def test_valid_summary_loads() -> None:
    """A complete, valid MedicalSummary loads and keeps expected values."""
    summary = MedicalSummary(
        patient={"name": "Arthur Pendelton", "age": 74, "sex": "M"},
        conditions=[
            Condition(
                name="Type 2 Diabetes Mellitus",
                status="active",
                diagnosed_date="2016-04-10",
                confidence="high",
                source_document="03_discharge_summary.txt",
                source_quote="Type 2 Diabetes Mellitus (Active, diagnosed 2016-04-10)",
                needs_review=False,
            )
        ],
        medications=[
            Medication(
                name="Clopidogrel",
                dose="75 mg",
                frequency="once daily",
                start_date="2023-06-14",
                prescriber="Dr. Priya Nair",
                confidence="high",
                source_document="03_discharge_summary.txt",
                needs_review=False,
            )
        ],
        allergies=[
            Allergy(
                substance="Penicillin",
                reaction="Anaphylaxis",
                severity="severe",
                confidence="high",
                source_document="03_discharge_summary.txt",
                needs_review=False,
            )
        ],
    )

    assert summary.patient.name == "Arthur Pendelton"
    assert summary.conditions[0].status == "active"
    assert summary.medications[0].dose == "75 mg"
    assert summary.allergies[0].substance == "Penicillin"


@pytest.mark.parametrize(
    "expected_file",
    sorted(EXPECTED_DIR.glob("*.json")),
    ids=lambda path: path.name,
)
def test_expected_json_files_match_schema(expected_file: Path) -> None:
    """All 3 expected JSON files in samples/expected/ validate against MedicalSummary."""
    raw_data = json.loads(expected_file.read_text(encoding="utf-8"))
    summary = MedicalSummary.model_validate(raw_data)
    assert summary.patient.name == "Arthur Pendelton"


def test_invalid_confidence_is_rejected() -> None:
    """Confidence only accepts 'high', 'medium', or 'low'."""
    with pytest.raises(ValidationError):
        Condition(
            name="Hypertension",
            status="active",
            confidence="certain",  # invalid
            source_document="03_discharge_summary.txt",
            needs_review=False,
        )


def test_invalid_status_and_non_iso_date_are_rejected() -> None:
    """Status must be active/resolved/unknown and dates must be YYYY-MM-DD."""
    with pytest.raises(ValidationError):
        Condition(
            name="Hypertension",
            status="cured",  # invalid
            confidence="high",
            source_document="03_discharge_summary.txt",
        )

    with pytest.raises(ValidationError):
        Procedure(
            name="Coronary stent placement",
            date="06/14/2023",  # not YYYY-MM-DD
            confidence="high",
            source_document="03_discharge_summary.txt",
        )


def test_missing_dates_and_missing_dose_stay_none() -> None:
    """Missing dates and missing fields remain None and are never guessed."""
    condition = Condition(
        name="Hypertension",
        status="active",
        confidence="high",
        source_document="03_discharge_summary.txt",
    )
    med = Medication(
        name="Lisinopril",
        dose=None,
        frequency="once daily",
        start_date=None,
        confidence="medium",
        source_document="12_missing_dose_med_note.txt",
        needs_review=True,
    )
    lab = LabResult(
        test="HbA1c",
        value="7.8",
        unit="%",
        date=None,
        confidence="medium",
        source_document="04_clinic_note.txt",
        needs_review=True,
    )
    procedure = Procedure(
        name="Coronary stent placement",
        confidence="medium",
        source_document="08_messy_er_note.txt",
    )

    assert condition.diagnosed_date is None
    assert med.start_date is None
    assert med.dose is None
    assert lab.date is None
    assert procedure.date is None


def test_unknown_fields_are_rejected() -> None:
    """StrictModel rejects unexpected keys on Fact subclasses, PatientInfo, and MedicalSummary."""
    with pytest.raises(ValidationError):
        Condition(
            name="Hypertension",
            status="active",
            confidence="high",
            source_document="03_discharge_summary.txt",
            unexpected_field="should fail",
        )

    with pytest.raises(ValidationError):
        MedicalSummary(
            patient={"name": "Arthur Pendelton", "unknown_key": 123},
        )

    with pytest.raises(ValidationError):
        MedicalSummary(extra_section=[])


def test_low_confidence_forces_needs_review() -> None:
    """Any Fact with confidence='low' must automatically set needs_review=True."""
    med = Medication(
        name="Lisinopril",
        confidence="low",
        source_document="07_blurry_rotated_note.png",
        needs_review=False,
    )
    assert med.needs_review is True


def test_conflict_note_accepted_and_trimmed() -> None:
    """Optional conflict_note is stored (with whitespace stripped) and capped at 300 chars."""
    proc = Procedure(
        name="Drug-eluting coronary stent placement (LAD)",
        date="2023-09-02",
        confidence="medium",
        source_document="11_conflicting_referral_note.txt",
        needs_review=True,
        conflict_note="  Conflicts with 2023-06-14 in 03_discharge_summary.txt  ",
    )
    assert proc.conflict_note == "Conflicts with 2023-06-14 in 03_discharge_summary.txt"

    with pytest.raises(ValidationError):
        Procedure(
            name="Coronary stent placement",
            confidence="medium",
            source_document="11_conflicting_referral_note.txt",
            conflict_note="x" * 301,
        )
