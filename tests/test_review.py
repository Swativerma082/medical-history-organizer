"""Tests for the 'check these facts' step."""

import pytest

from app import review
from app.models import Allergy, MedicalSummary, Medication
from app.summary import finalize_summary


@pytest.fixture(autouse=True)
def _clean_store():
    review._pending.clear()
    yield
    review._pending.clear()


def _med(name, dose, needs_review=True):
    return Medication(
        name=name, dose=dose, confidence="high", source_document="a.txt", needs_review=needs_review
    )


def _summary():
    return MedicalSummary(
        medications=[_med("Warfarin", None), _med("Metformin", "500 mg", needs_review=False)],
        # Low confidence automatically sets needs_review to True.
        allergies=[Allergy(substance="Penicillin", confidence="low", source_document="a.txt")],
    )


def test_only_flagged_facts_are_listed():
    keys = [item.key for item in review.list_review_items(_summary())]
    assert keys == ["medications-0", "allergies-0"]


def test_confirm_clears_flag_and_leaves_original_untouched():
    original = _summary()
    result, confirmed, removed = review.apply_decisions(original, {"allergies-0": "confirm"}, {})
    assert result.allergies[0].needs_review is False
    assert (confirmed, removed) == (1, 0)
    assert original.allergies[0].needs_review is True


def test_remove_drops_the_item():
    result, confirmed, removed = review.apply_decisions(_summary(), {"allergies-0": "remove"}, {})
    assert result.allergies == []
    assert (confirmed, removed) == (0, 1)


def test_default_and_unknown_choices_keep_the_flag():
    result, confirmed, _ = review.apply_decisions(
        _summary(), {"allergies-0": "delete-everything"}, {}
    )
    assert result.allergies[0].needs_review is True
    assert result.medications[0].needs_review is True
    assert confirmed == 0


def test_dose_edit_is_applied_and_trimmed():
    result, _, _ = review.apply_decisions(
        _summary(), {"medications-0": "confirm"}, {"medications-0": "  5 mg  "}
    )
    assert result.medications[0].dose == "5 mg"
    assert result.medications[0].needs_review is False


def test_dose_is_length_limited():
    result, _, _ = review.apply_decisions(_summary(), {}, {"medications-0": "x" * 500})
    assert len(result.medications[0].dose) == review.MAX_DOSE_LENGTH


def test_confirming_a_medicine_without_a_dose_still_flags_it():
    result, _, _ = review.apply_decisions(_summary(), {"medications-0": "confirm"}, {})
    er = finalize_summary(result, [])
    assert any("dose not stated" in item for item in er.review_items)


def test_pending_round_trip():
    token = review.store_pending(_summary(), ["warning"], [])
    assert review.get_pending(token).duplicate_warnings == ["warning"]
    review.discard_pending(token)
    assert review.get_pending(token) is None


def test_pending_expires(monkeypatch):
    token = review.store_pending(_summary(), [], [])
    monkeypatch.setattr(review, "PENDING_SECONDS", -1)
    assert review.get_pending(token) is None


def test_store_is_capped(monkeypatch):
    monkeypatch.setattr(review, "MAX_PENDING", 2)
    first = review.store_pending(_summary(), [], [])
    review.store_pending(_summary(), [], [])
    third = review.store_pending(_summary(), [], [])
    assert review.get_pending(first) is None
    assert review.get_pending(third) is not None