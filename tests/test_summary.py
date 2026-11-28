"""Tests for building the one-page summary."""

from app.models import Allergy, MedicalSummary, Medication
from app.summary import build_er_summary, find_duplicate_therapy, to_plain_text


def _med(name, source="a.txt", dose="5 mg"):
    return Medication(name=name, dose=dose, confidence="high", source_document=source)


def test_brand_and_generic_names_give_duplicate_warning():
    summaries = [
        MedicalSummary(medications=[_med("Coumadin 5mg", "a.txt")]),
        MedicalSummary(medications=[_med("Warfarin 5 mg", "b.txt")]),
    ]
    warnings = find_duplicate_therapy(summaries)
    assert len(warnings) == 1
    assert "coumadin" in warnings[0]
    assert "warfarin" in warnings[0]


def test_same_name_twice_gives_no_duplicate_warning():
    summaries = [
        MedicalSummary(medications=[_med("Warfarin", "a.txt")]),
        MedicalSummary(medications=[_med("warfarin 5mg", "b.txt")]),
    ]
    assert find_duplicate_therapy(summaries) == []


def test_missing_dose_appears_in_review_items():
    er = build_er_summary([MedicalSummary(medications=[_med("Metformin", dose=None)])])
    assert any("dose not stated" in item for item in er.review_items)


def test_summary_contains_flag_and_interaction():
    summary = MedicalSummary(medications=[_med("Warfarin"), _med("Aspirin")])
    er = build_er_summary([summary])
    assert any("Blood thinner" in f.label for f in er.critical_flags)
    assert len(er.interactions) == 1


def test_plain_text_has_allergy_and_disclaimer():
    summary = MedicalSummary(
        allergies=[Allergy(substance="Penicillin", reaction="rash", confidence="high", source_document="a.txt")]
    )
    text = to_plain_text(build_er_summary([summary]))
    assert "Penicillin" in text
    assert "not medical advice" in text