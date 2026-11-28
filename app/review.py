"""The 'check these facts' step.

Facts marked needs_review are shown to a person, who can confirm, correct
(medicine dose only) or remove them before the final summary is built.
Pending reviews live in memory for 30 minutes and are never written to disk.
"""

import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Optional

from app.models import MedicalSummary
from app.summary import _label as fact_label
from app.summary import _reason as fact_reason

FACT_GROUPS = {
    "conditions": "Condition",
    "medications": "Medication",
    "allergies": "Allergy",
    "procedures": "Procedure",
    "lab_results": "Lab result",
}
VALID_DECISIONS = {"keep", "confirm", "remove"}
MAX_DOSE_LENGTH = 60
MAX_PENDING = 20
PENDING_SECONDS = 30 * 60


@dataclass(frozen=True)
class ReviewItem:
    """One flagged fact, ready to show on the review page."""

    key: str  # for example "medications-0": the group and position of the fact
    kind: str
    label: str
    reason: str
    source: str
    quote: Optional[str]
    is_medication: bool


@dataclass
class PendingReview:
    """A merged record waiting for a person to check it."""

    merged: MedicalSummary
    duplicate_warnings: list[str]
    failures: list[Any]
    created: float


_pending: dict[str, PendingReview] = {}
_lock = threading.Lock()


def list_review_items(summary: MedicalSummary) -> list[ReviewItem]:
    """List every fact that needs a human check."""
    items: list[ReviewItem] = []
    for group, kind in FACT_GROUPS.items():
        for index, fact in enumerate(getattr(summary, group)):
            if fact.needs_review:
                items.append(
                    ReviewItem(
                        key=f"{group}-{index}",
                        kind=kind,
                        label=fact_label(fact),
                        reason=fact_reason(fact),
                        source=fact.source_document,
                        quote=fact.source_quote,
                        is_medication=(group == "medications"),
                    )
                )
    return items


def apply_decisions(
    summary: MedicalSummary,
    decisions: dict[str, str],
    dose_edits: dict[str, str],
) -> tuple[MedicalSummary, int, int]:
    """Apply a person's choices and return (new summary, confirmed, removed).

    Unknown or missing choices count as "keep", so a fact stays flagged
    unless a person explicitly confirms it.
    """
    result = summary.model_copy(deep=True)
    confirmed = 0
    removed = 0
    for group in FACT_GROUPS:
        kept = []
        for index, fact in enumerate(getattr(result, group)):
            key = f"{group}-{index}"
            if not fact.needs_review:
                kept.append(fact)
                continue

            decision = decisions.get(key, "keep")
            if decision not in VALID_DECISIONS:
                decision = "keep"
            if decision == "remove":
                removed += 1
                continue

            if group == "medications":
                dose = (dose_edits.get(key) or "").strip()
                if dose:
                    fact.dose = dose[:MAX_DOSE_LENGTH]
            if decision == "confirm":
                fact.needs_review = False
                confirmed += 1
            kept.append(fact)
        setattr(result, group, kept)
    return result, confirmed, removed


def _purge_expired(now: float) -> None:
    """Forget old reviews. The caller must hold the lock."""
    for token in [t for t, p in _pending.items() if now - p.created > PENDING_SECONDS]:
        del _pending[token]


def store_pending(
    merged: MedicalSummary, duplicate_warnings: list[str], failures: list[Any]
) -> str:
    """Keep a record in memory and return a random, hard-to-guess token."""
    token = secrets.token_urlsafe(16)
    now = time.time()
    with _lock:
        _purge_expired(now)
        while len(_pending) >= MAX_PENDING:
            del _pending[next(iter(_pending))]  # drop the oldest
        _pending[token] = PendingReview(merged, duplicate_warnings, failures, now)
    return token


def get_pending(token: str) -> Optional[PendingReview]:
    """Return the pending review for a token, or None if unknown or expired."""
    with _lock:
        _purge_expired(time.time())
        return _pending.get(token)


def discard_pending(token: str) -> None:
    """Delete a pending review (each one can be used only once)."""
    with _lock:
        _pending.pop(token, None)