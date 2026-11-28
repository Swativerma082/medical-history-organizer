"""Tests for merging per-document summaries."""

from app.merge import merge_summaries
from app.models import Condition, MedicalSummary, Medication, Procedure


def _med(name, source, dose="5 mg", confidence="high"):
    return Medication(name=name, dose=dose, confidence=confidence, source_document=source)


def test_duplicate_medications_merge_and_keep_best_confidence():
    a = MedicalSummary(medications=[_med("Warfarin", "a.txt", confidence="low")])
    b = MedicalSummary(medications=[_med("warfarin 5mg", "b.txt", confidence="high")])
    merged = merge_summaries([a, b])
    assert len(merged.medications) == 1
    assert merged.medications[0].confidence == "high"
    assert merged.medications[0].needs_review is False


def test_conflicting_procedure_dates_are_flagged():
    def stent(date, source):
        return MedicalSummary(
            procedures=[
                Procedure(name="Heart stent", date=date, confidence="high", source_document=source)
            ]
        )

    merged = merge_summaries([stent("2019-03-02", "a.txt"), stent("2019-03-20", "b.txt")])
    procedure = merged.procedures[0]
    assert procedure.date is None
    assert procedure.needs_review is True
    assert "2019-03-02" in procedure.conflict_note
    assert "2019-03-20" in procedure.conflict_note


def test_medication_without_dose_needs_review():
    merged = merge_summaries([MedicalSummary(medications=[_med("Metformin", "a.txt", dose=None)])])
    assert merged.medications[0].needs_review is True


def test_missing_date_is_filled_from_other_document():
    a = Condition(name="Diabetes", confidence="high", source_document="a.txt")
    b = Condition(
        name="diabetes", diagnosed_date="2015-06-01", confidence="medium", source_document="b.txt"
    )
    merged = merge_summaries([MedicalSummary(conditions=[a]), MedicalSummary(conditions=[b])])
    assert len(merged.conditions) == 1
    assert merged.conditions[0].diagnosed_date == "2015-06-01"