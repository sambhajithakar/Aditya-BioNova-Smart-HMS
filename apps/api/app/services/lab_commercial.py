"""M9.3 lab helpers: reference-range matching and result flags.

Flags are decision support for the technician and the verifying doctor, not a
diagnosis: a computed flag can raise the severity a technician entered, never
lower it, and every result still goes through verify and release by people.
"""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Patient
from ..models_lab import LabReferenceRange

SEVERITY = {"normal": 0, "low": 1, "high": 1, "abnormal": 1, "critical": 2}


def age_years(dob: date | None, on: date) -> int | None:
    if dob is None:
        return None
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def match_range(ranges: list[LabReferenceRange], sex: str,
                age: int | None) -> LabReferenceRange | None:
    """Sex-specific beats 'any'; then the narrowest age band containing the age.
    Without a known age only bands covering all ages (0–150) qualify."""
    def fits(r: LabReferenceRange) -> bool:
        if not r.is_active or r.sex not in ("any", sex):
            return False
        if age is None:
            return r.age_min_years == 0 and r.age_max_years >= 150
        return r.age_min_years <= age <= r.age_max_years

    cands = [r for r in ranges if fits(r)]
    if not cands:
        return None
    return min(cands, key=lambda r: (r.sex == "any", r.age_max_years - r.age_min_years))


def flag_for(value: float | None, rng: LabReferenceRange | None) -> str:
    if value is None or rng is None:
        return "normal"
    v = Decimal(str(value))
    if (rng.critical_low is not None and v < rng.critical_low) or (
            rng.critical_high is not None and v > rng.critical_high):
        return "critical"
    if rng.low is not None and v < rng.low:
        return "low"
    if rng.high is not None and v > rng.high:
        return "high"
    return "normal"


def worse(entered: str, computed: str) -> str:
    return computed if SEVERITY[computed] > SEVERITY[entered] else entered


def _num(d: Decimal | None) -> str:
    return "" if d is None else format(d.normalize(), "f")


def range_text(rng: LabReferenceRange) -> str:
    if rng.ref_text:
        return rng.ref_text
    lo, hi = _num(rng.low), _num(rng.high)
    if lo and hi:
        return f"{lo} - {hi}"
    return f">= {lo}" if lo else (f"<= {hi}" if hi else "")


class Flagger:
    """Loads the organization's ranges for an order's patient once."""

    def __init__(self, db: Session, organization_id: uuid.UUID, patient_id: uuid.UUID,
                 test_ids: list[uuid.UUID], on: date):
        p = db.get(Patient, patient_id)
        self.sex = p.gender if p and p.gender in ("male", "female") else "any"
        self.age = age_years(p.date_of_birth if p else None, on)
        self.ranges: dict[uuid.UUID, list[LabReferenceRange]] = {}
        if test_ids:
            for r in db.scalars(select(LabReferenceRange).where(
                    LabReferenceRange.organization_id == organization_id,
                    LabReferenceRange.test_id.in_(test_ids))).all():
                self.ranges.setdefault(r.test_id, []).append(r)

    def apply(self, test_id: uuid.UUID, value: float | None, entered: str,
              default_ref: str) -> tuple[str, str]:
        """(flag, reference_range text) for a result."""
        rng = match_range(self.ranges.get(test_id, []), self.sex, self.age)
        if rng is None:
            return entered, default_ref
        return worse(entered, flag_for(value, rng)), range_text(rng) or default_ref
