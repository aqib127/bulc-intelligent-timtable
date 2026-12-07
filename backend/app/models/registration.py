
from sqlalchemy import (
    ForeignKey,
    UniqueConstraint,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class StudentCourseRegistration(Base, TimestampMixin):
    __tablename__ = "student_course_registrations"

    id: Mapped[int] = mapped_column(primary_key=True)

    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id"),
        nullable=False,
    )

    course_offering_id: Mapped[int] = mapped_column(
        ForeignKey("course_offerings.id"),
        nullable=False,
    )

    registration_type: Mapped[str] = mapped_column(
        String(30),
        default="REGULAR",
    )

    student: Mapped["Student"] = relationship(
        back_populates="registrations"
    )

    __table_args__ = (
        UniqueConstraint(
            "student_id",
            "course_offering_id",
            name="uq_student_course_registration",
        ),
    )
