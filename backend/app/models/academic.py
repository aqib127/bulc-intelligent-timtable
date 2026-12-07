
from sqlalchemy import (
    String,
    Integer,
    Boolean,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class Department(Base, TimestampMixin):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(
        String(150), nullable=False, unique=True
    )

    code: Mapped[str] = mapped_column(
        String(20), nullable=False, unique=True
    )

    description: Mapped[str | None] = mapped_column(
        String(500), nullable=True
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    programs: Mapped[list["Program"]] = relationship(
        back_populates="department"
    )

    teachers: Mapped[list["Teacher"]] = relationship(
        back_populates="department"
    )


class Program(Base, TimestampMixin):
    __tablename__ = "programs"

    id: Mapped[int] = mapped_column(primary_key=True)

    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(150), nullable=False
    )

    code: Mapped[str] = mapped_column(
        String(30), nullable=False, unique=True
    )

    degree_level: Mapped[str] = mapped_column(
        String(30), default="Undergraduate"
    )

    duration_semesters: Mapped[int] = mapped_column(
        Integer, default=8
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True
    )

    department: Mapped["Department"] = relationship(
        back_populates="programs"
    )

    sections: Mapped[list["Section"]] = relationship(
        back_populates="program"
    )


class AcademicTerm(Base, TimestampMixin):
    __tablename__ = "academic_terms"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    academic_year: Mapped[str] = mapped_column(
        String(20), nullable=False
    )

    semester_type: Mapped[str] = mapped_column(
        String(30), nullable=False
    )

    start_date: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )

    end_date: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=False
    )

    __table_args__ = (
        UniqueConstraint(
            "academic_year",
            "semester_type",
            name="uq_academic_year_semester",
        ),
    )


class Section(Base, TimestampMixin):
    __tablename__ = "sections"

    id: Mapped[int] = mapped_column(primary_key=True)

    program_id: Mapped[int] = mapped_column(
        ForeignKey("programs.id"),
        nullable=False,
    )

    academic_term_id: Mapped[int] = mapped_column(
        ForeignKey("academic_terms.id"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(50), nullable=False
    )

    batch_year: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    semester_number: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    student_strength: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True
    )

    program: Mapped["Program"] = relationship(
        back_populates="sections"
    )

    students: Mapped[list["Student"]] = relationship(
        back_populates="section"
    )

    course_offerings: Mapped[list["CourseOffering"]] = relationship(
        back_populates="section"
    )

    __table_args__ = (
        CheckConstraint(
            "student_strength > 0",
            name="ck_section_strength_positive",
        ),
        CheckConstraint(
            "semester_number > 0",
            name="ck_section_semester_positive",
        ),
        UniqueConstraint(
            "program_id",
            "academic_term_id",
            "name",
            name="uq_section_program_term_name",
        ),
    )


class Course(Base, TimestampMixin):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)

    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id"),
        nullable=False,
    )

    code: Mapped[str] = mapped_column(
        String(30), nullable=False
    )

    title: Mapped[str] = mapped_column(
        String(200), nullable=False
    )

    credit_hours: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    lecture_hours: Mapped[int] = mapped_column(
        Integer, default=0
    )

    lab_hours: Mapped[int] = mapped_column(
        Integer, default=0
    )

    course_type: Mapped[str] = mapped_column(
        String(20), nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True
    )

    course_offerings: Mapped[list["CourseOffering"]] = relationship(
        back_populates="course"
    )

    __table_args__ = (
        UniqueConstraint(
            "department_id",
            "code",
            name="uq_course_department_code",
        ),
        CheckConstraint(
            "credit_hours > 0",
            name="ck_course_credit_hours",
        ),
        CheckConstraint(
            "lecture_hours >= 0 AND lab_hours >= 0",
            name="ck_course_contact_hours",
        ),
        CheckConstraint(
            "course_type IN ('LECTURE', 'LAB', 'MIXED')",
            name="ck_course_type",
        ),
    )
