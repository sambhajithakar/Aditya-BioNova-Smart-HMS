"""M9.4 / M9.5 hospital clinical models (migration 0025): emergency, operation
theatre, medication administration record, intake/output and care plans."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, \
    SmallInteger, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql.functions import now

from .db import Base


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
                         server_default=text("gen_random_uuid()"))


def _org():
    return mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"),
                         nullable=False)


def _fk(table: str, nullable: bool = False, ondelete: str = "RESTRICT"):
    return mapped_column(UUID(as_uuid=True), ForeignKey(f"{table}.id", ondelete=ondelete),
                         nullable=nullable)


def _user():
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"),
                         nullable=True)


def _ts(nullable: bool = False):
    if nullable:
        return mapped_column(DateTime(timezone=True), nullable=True)
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=now())


def _s(n: int, default: str = ""):
    return mapped_column(String(n), nullable=False, server_default=default, default=default)


class ErVisit(Base):
    __tablename__ = "er_visits"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    branch_id: Mapped[uuid.UUID] = _fk("branches")
    patient_id: Mapped[uuid.UUID | None] = _fk("patients", nullable=True)
    er_number: Mapped[str] = mapped_column(String(20), nullable=False)
    unidentified_label: Mapped[str] = _s(120)
    arrival_mode: Mapped[str] = _s(20, "walk_in")
    arrived_at: Mapped[datetime] = _ts()
    triage_level: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    triaged_by: Mapped[uuid.UUID | None] = _user()
    triaged_at: Mapped[datetime | None] = _ts(nullable=True)
    chief_complaint: Mapped[str] = _s(300)
    vitals: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}",
                                         default=dict)
    is_mlc: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false",
                                         default=False)
    mlc_number: Mapped[str] = _s(40)
    police_station: Mapped[str] = _s(120)
    mlc_details: Mapped[str] = _s(1000)
    status: Mapped[str] = _s(20, "waiting")
    disposition_at: Mapped[datetime | None] = _ts(nullable=True)
    disposition_note: Mapped[str] = _s(1000)
    admission_id: Mapped[uuid.UUID | None] = _fk("admissions", nullable=True)
    attending_user_id: Mapped[uuid.UUID | None] = _user()
    created_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()
    __table_args__ = (
        UniqueConstraint("organization_id", "er_number", name="uq_er_number"),
        Index("ix_er_open", "organization_id", "status"),
        CheckConstraint("triage_level IS NULL OR triage_level BETWEEN 1 AND 5",
                        name="ck_er_triage"),
    )


class ErEvent(Base):
    __tablename__ = "er_events"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    visit_id: Mapped[uuid.UUID] = _fk("er_visits")
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = _s(2000)
    created_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()


class OtRoom(Base):
    __tablename__ = "ot_rooms"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    branch_id: Mapped[uuid.UUID] = _fk("branches")
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true",
                                            default=True)
    created_at: Mapped[datetime] = _ts()
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_ot_room_code"),)


class OtBooking(Base):
    __tablename__ = "ot_bookings"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    branch_id: Mapped[uuid.UUID] = _fk("branches")
    room_id: Mapped[uuid.UUID] = _fk("ot_rooms")
    patient_id: Mapped[uuid.UUID] = _fk("patients")
    admission_id: Mapped[uuid.UUID | None] = _fk("admissions", nullable=True)
    procedure_name: Mapped[str] = mapped_column(String(200), nullable=False)
    surgeon_user_id: Mapped[uuid.UUID | None] = _user()
    surgeon_name: Mapped[str] = _s(120)
    anaesthetist_name: Mapped[str] = _s(120)
    anaesthesia_type: Mapped[str] = _s(20, "general")
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actual_start: Mapped[datetime | None] = _ts(nullable=True)
    actual_end: Mapped[datetime | None] = _ts(nullable=True)
    status: Mapped[str] = _s(20, "scheduled")
    cancel_reason: Mapped[str] = _s(300)
    notes: Mapped[str] = _s(500)
    created_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()
    __table_args__ = (Index("ix_ot_room_time", "room_id", "scheduled_start"),)


class OtChecklist(Base):
    __tablename__ = "ot_checklists"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    booking_id: Mapped[uuid.UUID] = _fk("ot_bookings")
    phase: Mapped[str] = mapped_column(String(10), nullable=False)
    items: Mapped[dict] = mapped_column(JSONB, nullable=False)
    note: Mapped[str] = _s(500)
    completed_by: Mapped[uuid.UUID | None] = _user()
    completed_at: Mapped[datetime] = _ts()
    __table_args__ = (UniqueConstraint("booking_id", "phase", name="uq_ot_checklist_phase"),)


class OtNote(Base):
    __tablename__ = "ot_notes"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    booking_id: Mapped[uuid.UUID] = _fk("ot_bookings")
    note_type: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(String(8000), nullable=False)
    created_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()


class MarOrder(Base):
    __tablename__ = "mar_orders"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    admission_id: Mapped[uuid.UUID] = _fk("admissions")
    drug_id: Mapped[uuid.UUID | None] = _fk("drug_catalog", nullable=True)
    drug_name: Mapped[str] = mapped_column(String(200), nullable=False)
    dose: Mapped[str] = mapped_column(String(60), nullable=False)
    route: Mapped[str] = mapped_column(String(20), nullable=False)
    frequency: Mapped[str] = mapped_column(String(40), nullable=False)
    prn: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false",
                                      default=False)
    instructions: Mapped[str] = _s(500)
    start_at: Mapped[datetime] = _ts()
    stop_at: Mapped[datetime | None] = _ts(nullable=True)
    status: Mapped[str] = _s(10, "active")
    stop_reason: Mapped[str] = _s(300)
    prescribed_by: Mapped[uuid.UUID | None] = _user()
    stopped_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()


class MarAdministration(Base):
    __tablename__ = "mar_administrations"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    order_id: Mapped[uuid.UUID] = _fk("mar_orders")
    admission_id: Mapped[uuid.UUID] = _fk("admissions")
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    dose_given: Mapped[str] = _s(60)
    administered_at: Mapped[datetime] = _ts()
    note: Mapped[str] = _s(500)
    administered_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    __table_args__ = (Index("ix_mar_admin_order", "order_id", "administered_at"),)


class IoEntry(Base):
    __tablename__ = "io_entries"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    admission_id: Mapped[uuid.UUID] = _fk("admissions")
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    route: Mapped[str] = mapped_column(String(20), nullable=False)
    volume_ml: Mapped[int] = mapped_column(Integer, nullable=False)
    recorded_at: Mapped[datetime] = _ts()
    note: Mapped[str] = _s(300)
    recorded_by: Mapped[uuid.UUID | None] = _user()
    status: Mapped[str] = _s(10, "active")
    void_reason: Mapped[str] = _s(300)
    voided_by: Mapped[uuid.UUID | None] = _user()
    voided_at: Mapped[datetime | None] = _ts(nullable=True)
    created_at: Mapped[datetime] = _ts()
    __table_args__ = (Index("ix_io_admission", "admission_id", "recorded_at"),)


class CarePlan(Base):
    __tablename__ = "care_plans"
    id: Mapped[uuid.UUID] = _pk()
    organization_id: Mapped[uuid.UUID] = _org()
    admission_id: Mapped[uuid.UUID] = _fk("admissions")
    problem: Mapped[str] = mapped_column(String(300), nullable=False)
    goal: Mapped[str] = mapped_column(String(500), nullable=False)
    interventions: Mapped[str] = mapped_column(String(2000), nullable=False)
    evaluation: Mapped[str] = _s(2000)
    status: Mapped[str] = _s(10, "active")
    created_by: Mapped[uuid.UUID | None] = _user()
    updated_by: Mapped[uuid.UUID | None] = _user()
    created_at: Mapped[datetime] = _ts()
    updated_at: Mapped[datetime] = _ts()
    resolved_at: Mapped[datetime | None] = _ts(nullable=True)
