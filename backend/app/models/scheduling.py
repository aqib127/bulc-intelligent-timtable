
import enum

from datetime import time

from sqlalchemy import (
    String,
    Text,
    Integer,
    Boolean,
    ForeignKey,
    Enum,
    Time,
    UniqueConstraint,
    CheckConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class WeekDay(str, enum.Enum):
    MONDAY = "MONDAY"
    TUESDAY = "TUESDAY"
    WEDNESDAY = "WEDNESDAY"
    THURSDAY = "THURSDAY"
    FRIDAY = "FRIDAY"
    SATURDAY = "SATURDAY"


class TimeSlot(Base, TimestampMixin):
    __tablename__ = "time_slots"

    id: Mapped[int] = mapped_column(primary_key=True)

    day: Mapped[WeekDay] = mapped_column(
        Enum(WeekDay, native_enum=False),
        nullable=False,
    )

    slot_number: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    start_time: Mapped[time] = mapped_column(
        Time, nullable=False
    )

    end_time: Mapped[time] = mapped_column(
        Time, nullable=False
    )

    is_break: Mapped[bool] = mapped_column(
        Boolean, default=False
    )

    break_name: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    __table_args__ = (
        UniqueConstraint(
            "day",
            "slot_number",
            name="uq_day_slot_number",
        ),
        CheckConstraint(
            "end_time > start_time",
            name="ck_timeslot_valid_time",
        ),
    )


class AvailabilityStatus(str, enum.Enum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"
    PREFERRED = "PREFERRED"


class TeacherAvailability(Base, TimestampMixin):
    __tablename__ = "teacher_availabilities"

    id: Mapped[int] = mapped_column(primary_key=True)

    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("teachers.id"),
        nullable=False,
    )

    time_slot_id: Mapped[int] = mapped_column(
        ForeignKey("time_slots.id"),
        nullable=False,
    )

    status: Mapped[AvailabilityStatus] = mapped_column(
        Enum(AvailabilityStatus, native_enum=False),
        default=AvailabilityStatus.AVAILABLE,
        nullable=False,
    )

    preference_weight: Mapped[int] = mapped_column(
        Integer, default=0
    )

    teacher: Mapped["Teacher"] = relationship(
        back_populates="availabilities"
    )

    __table_args__ = (
        UniqueConstraint(
            "teacher_id",
            "time_slot_id",
            name="uq_teacher_availability_slot",
        ),
    )


class CourseOffering(Base, TimestampMixin):
    __tablename__ = "course_offerings"

    id: Mapped[int] = mapped_column(primary_key=True)

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id"),
        nullable=False,
    )

    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id"),
        nullable=False,
    )

    academic_term_id: Mapped[int] = mapped_column(
        ForeignKey("academic_terms.id"),
        nullable=False,
    )

    teacher_id: Mapped[int | None] = mapped_column(
        ForeignKey("teachers.id"),
        nullable=True,
    )

    required_lecture_hours: Mapped[int] = mapped_column(
        Integer, default=0
    )

    required_lab_hours: Mapped[int] = mapped_column(
        Integer, default=0
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True
    )

    course: Mapped["Course"] = relationship(
        back_populates="course_offerings"
    )

    section: Mapped["Section"] = relationship(
        back_populates="course_offerings"
    )

    teacher: Mapped["Teacher | None"] = relationship(
        back_populates="course_offerings"
    )

    timetable_entries: Mapped[list["TimetableEntry"]] = relationship(
        back_populates="course_offering"
    )


class Timetable(Base, TimestampMixin):
    __tablename__ = "timetables"

    id: Mapped[int] = mapped_column(primary_key=True)

    academic_term_id: Mapped[int] = mapped_column(
        ForeignKey("academic_terms.id"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(150), nullable=False
    )

    version: Mapped[int] = mapped_column(
        Integer, default=1
    )

    algorithm_name: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )

    hard_violations: Mapped[int] = mapped_column(
        Integer, default=0
    )

    soft_penalty: Mapped[float] = mapped_column(
        default=0.0
    )

    status: Mapped[str] = mapped_column(
        String(30), default="DRAFT"
    )

    entries: Mapped[list["TimetableEntry"]] = relationship(
        back_populates="timetable",
        cascade="all, delete-orphan",
    )


class TimetableEntry(Base, TimestampMixin):
    __tablename__ = "timetable_entries"

    id: Mapped[int] = mapped_column(primary_key=True)

    timetable_id: Mapped[int] = mapped_column(
        ForeignKey("timetables.id"),
        nullable=False,
    )

    course_offering_id: Mapped[int] = mapped_column(
        ForeignKey("course_offerings.id"),
        nullable=False,
    )

    room_id: Mapped[int] = mapped_column(
        ForeignKey("rooms.id"),
        nullable=False,
    )

    time_slot_id: Mapped[int] = mapped_column(
        ForeignKey("time_slots.id"),
        nullable=False,
    )

    session_type: Mapped[str] = mapped_column(
        String(20), default="LECTURE"
    )

    timetable: Mapped["Timetable"] = relationship(
        back_populates="entries"
    )

    course_offering: Mapped["CourseOffering"] = relationship(
        back_populates="timetable_entries"
    )

    cancellations: Mapped[list["ClassCancellation"]] = relationship(
        back_populates="timetable_entry",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        UniqueConstraint(
            "timetable_id",
            "room_id",
            "time_slot_id",
            name="uq_room_slot_per_timetable",
        ),
        UniqueConstraint(
            "timetable_id",
            "course_offering_id",
            "time_slot_id",
            name="uq_offering_slot_per_timetable",
        ),
        CheckConstraint(
            "session_type IN ('LECTURE', 'LAB')",
            name="ck_entry_session_type",
        ),
    )



class CancellationScope(str, enum.Enum):
    THIS_WEEK = "THIS_WEEK"
    PERMANENT = "PERMANENT"


class ClassCancellation(Base, TimestampMixin):
    """A record of one cancelled class session.

    TimetableEntry is preserved. A cancellation row points to it and
    holds who cancelled it, why, and the scope of the cancellation.
    """

    __tablename__ = "class_cancellations"

    id: Mapped[int] = mapped_column(primary_key=True)

    timetable_entry_id: Mapped[int] = mapped_column(
        ForeignKey("timetable_entries.id"),
        nullable=False,
    )

    cancelled_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    scope: Mapped[CancellationScope] = mapped_column(
        Enum(CancellationScope, native_enum=False),
        default=CancellationScope.THIS_WEEK,
        nullable=False,
    )

    cancelled_for_date: Mapped[str | None] = mapped_column(
        String(20), nullable=True,
    )

    timetable_entry: Mapped["TimetableEntry"] = relationship(
        back_populates="cancellations",
    )


class NotificationType(str, enum.Enum):
    CLASS_CANCELLED = "CLASS_CANCELLED"
    EXTRA_CLASS = "EXTRA_CLASS"
    TIMETABLE_CHANGED = "TIMETABLE_CHANGED"
    GENERAL = "GENERAL"


class Notification(Base, TimestampMixin):
    """In-app notification for one user."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False,
    )

    type: Mapped[NotificationType] = mapped_column(
        Enum(NotificationType, native_enum=False),
        default=NotificationType.GENERAL,
        nullable=False,
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)

    related_entity: Mapped[str | None] = mapped_column(
        String(100), nullable=True,
    )

    is_read: Mapped[bool] = mapped_column(Boolean, default=False)



class ExtraClass(Base, TimestampMixin):
    """A supplementary class scheduled outside the base timetable.

    Lives in its own table so the base timetable's unique constraints
    (one session per room+slot, one session per offering+slot) are
    not violated. Rendered as an overlay on the student/teacher grid.
    """

    __tablename__ = "extra_classes"

    id: Mapped[int] = mapped_column(primary_key=True)

    course_offering_id: Mapped[int] = mapped_column(
        ForeignKey("course_offerings.id"),
        nullable=False,
    )

    room_id: Mapped[int] = mapped_column(
        ForeignKey("rooms.id"),
        nullable=False,
    )

    time_slot_id: Mapped[int] = mapped_column(
        ForeignKey("time_slots.id"),
        nullable=False,
    )

    scheduled_by_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    course_offering: Mapped["CourseOffering"] = relationship()
    room: Mapped["Room"] = relationship()
    time_slot: Mapped["TimeSlot"] = relationship()
