"""Tests for critical flags and interaction checks."""

from app.flags import build_critical_flags, check_interactions
from app.models import Allergy, Condition, MedicalSummary, Medication, Procedure


def _med(name, dose="5 mg"):
    return Medication(name=name, dose=dose, confidence="high", source_document="a.txt")


def test_warfarin_creates_blood_thinner_flag():
    flags = build_critical_flags(MedicalSummary(medications=[_med("Warfarin")]))
    assert any("Blood thinner" in f.label for f in flags)


def test_brand_name_is_recognised():
    flags = build_critical_flags(MedicalSummary(medications=[_med("Coumadin 5mg")]))
    assert any("Blood thinner" in f.label for f in flags)


def test_allergy_implant_and_diabetes_flags():
    summary = MedicalSummary(
        conditions=[Condition(name="Type 2 diabetes", confidence="high", source_document="a.txt")],
        procedures=[
            Procedure(name="Coronary stent placement", confidence="high", source_document="a.txt")
        ],
        allergies=[
            Allergy(substance="Penicillin", reaction="rash", confidence="high", source_document="a.txt")
        ],
    )
    labels = [f.label for f in build_critical_flags(summary)]
    assert "Allergy: Penicillin" in labels
    assert any(label.startswith("Implant") for label in labels)
    assert "Diabetes" in labels


def test_warfarin_plus_aspirin_gives_high_interaction():
    summary = MedicalSummary(medications=[_med("Warfarin"), _med("Aspirin 75 mg")])
    findings = check_interactions(summary)
    assert len(findings) == 1
    assert findings[0].kind == "drug_drug"
    assert findings[0].severity == "high"


def test_penicillin_allergy_with_amoxicillin_gives_allergy_finding():
    summary = MedicalSummary(
        medications=[_med("Amoxicillin 500 mg")],
        allergies=[Allergy(substance="Penicillin", confidence="high", source_document="a.txt")],
    )
    findings = check_interactions(summary)
    assert [f.kind for f in findings] == ["drug_allergy"]


def test_healthy_summary_gets_no_false_flags():
    summary = MedicalSummary(
        conditions=[Condition(name="Seasonal rhinitis", confidence="high", source_document="a.txt")],
        medications=[_med("Paracetamol")],
    )
    assert build_critical_flags(summary) == []
    assert check_interactions(summary) == []