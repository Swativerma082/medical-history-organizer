"""Pydantic data models for verified, ER-ready medical summaries.

Every extracted clinical fact inherits from `Fact` so it carries provenance
(which document and quote it came from), a confidence level, and a flag
indicating whether a human should double-check it.
"""

from datetime import date
import re
from typing import Annotated, Literal, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

# Regex for strict YYYY-MM-DD ISO calendar dates.
_ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate_iso_date(value: Optional[str]) -> Optional[str]:
    """Ensure a date string is YYYY-MM-DD (or None when unknown)."""
    if value is None:
        return None
    if not _ISO_DATE_PATTERN.match(value):
        raise ValueError("Date must be an ISO string in YYYY-MM-DD format or None.")
    # Also verify it is a real calendar date (e.g. reject 2023-02-30).
    date.fromisoformat(value)
    return value


# Reusable type for optional ISO dates. Missing dates stay None.
ISODate = Annotated[Optional[str], AfterValidator(_validate_iso_date)]

ConfidenceLevel = Literal["high", "medium", "low"]
ConditionStatus = Literal["active", "resolved", "unknown"]


class StrictModel(BaseModel):
    """Shared base model that rejects unknown fields and trims whitespace."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Fact(StrictModel):
    """Base model for any clinical fact extracted from a medical document."""

    confidence: ConfidenceLevel
    source_document: str = Field(..., min_length=1)
    source_quote: Optional[str] = Field(default=None, max_length=300)
    needs_review: bool = False
    conflict_note: Optional[str] = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _require_review_on_low_confidence(self) -> "Fact":
        """Always flag low-confidence facts for human review."""
        if self.confidence == "low":
            self.needs_review = True
        return self


class Condition(Fact):
    """A medical diagnosis or ongoing health condition."""

    name: str = Field(..., min_length=1)
    status: ConditionStatus = "unknown"
    diagnosed_date: ISODate = None


class Medication(Fact):
    """A medication the patient takes or was prescribed."""

    name: str = Field(..., min_length=1)
    dose: Optional[str] = None
    frequency: Optional[str] = None
    start_date: ISODate = None
    prescriber: Optional[str] = None


class Allergy(Fact):
    """A documented drug, food, or environmental allergy."""

    substance: str = Field(..., min_length=1)
    reaction: Optional[str] = None
    severity: Optional[str] = None


class Procedure(Fact):
    """A surgery, stent placement, or other medical procedure."""

    name: str = Field(..., min_length=1)
    date: ISODate = None
    notes: Optional[str] = None


class LabResult(Fact):
    """A laboratory test measurement."""

    test: str = Field(..., min_length=1)
    value: str = Field(..., min_length=1)
    unit: Optional[str] = None
    reference_range: Optional[str] = None
    date: ISODate = None
    flag: Optional[str] = None


class CriticalFlag(Fact):
    """High-priority alert an ER clinician should notice immediately."""

    label: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)
    severity: Optional[str] = None


class PatientInfo(StrictModel):
    """Basic demographics; every field stays None if not clearly stated."""

    name: Optional[str] = None
    age: Optional[int] = Field(default=None, ge=0, le=130)
    sex: Optional[str] = None


class MedicalSummary(StrictModel):
    """Top-level ER-ready structured summary for one patient."""

    demo_notice: Optional[str] = None
    patient: PatientInfo = Field(default_factory=PatientInfo)
    conditions: list[Condition] = Field(default_factory=list)
    medications: list[Medication] = Field(default_factory=list)
    allergies: list[Allergy] = Field(default_factory=list)
    procedures: list[Procedure] = Field(default_factory=list)
    lab_results: list[LabResult] = Field(default_factory=list)
    critical_flags: list[CriticalFlag] = Field(default_factory=list)
