
import enum

from sqlalchemy import (
    String,
    Boolean,
    Integer,
    ForeignKey,
    Enum,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class UserRole(str, enum.Enum):
    ADMIN = "ADMIN"
    TEACHER = "TEACHER"
    STUDENT = "STUDENT"


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)

    email: Mapped[str | None] = mapped_column(
        String(255), unique=True, nullable=True
    )

    enrollment_number: Mapped[str | None] = mapped_column(
        String(50), unique=True, nullable=True
    )

    full_name: Mapped[str] = mapped_column(
        String(150), nullable=False
    )

    hashed_password: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, native_enum=False),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True
    )

    teacher: Mapped["Teacher | None"] = relationship(
        back_populates="user", uselist=False
    )

    student: Mapped["Student | None"] = relationship(
        back_populates="user", uselist=False
    )


class Teacher(Base, TimestampMixin):
    __tablename__ = "teachers"

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        unique=True,
        nullable=False,
    )

    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id"),
        nullable=False,
    )

    employee_code: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False
    )

    designation: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    employment_type: Mapped[str] = mapped_column(
        String(30), default="FULL_TIME"
    )

    max_weekly_hours: Mapped[int] = mapped_column(
        Integer, default=18
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True
    )

    user: Mapped["User"] = relationship(
        back_populates="teacher"
    )

    department: Mapped["Department"] = relationship(
        back_populates="teachers"
    )

    availabilities: Mapped[list["TeacherAvailability"]] = relationship(
        back_populates="teacher"
    )

    course_offerings: Mapped[list["CourseOffering"]] = relationship(
        back_populates="teacher"
    )


class Student(Base, TimestampMixin):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        unique=True,
        nullable=False,
    )

    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id"),
        nullable=False,
    )

    enrollment_number: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False
    )

    user: Mapped["User"] = relationship(
        back_populates="student"
    )

    section: Mapped["Section"] = relationship(
        back_populates="students"
    )

    registrations: Mapped[list["StudentCourseRegistration"]] = relationship(
        back_populates="student"
    )


class RoomType(str, enum.Enum):
    LECTURE_HALL = "LECTURE_HALL"
    LABORATORY = "LABORATORY"
    MULTIPURPOSE = "MULTIPURPOSE"


class Room(Base, TimestampMixin):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(primary_key=True)

    room_code: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False
    )

    building: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    floor: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    capacity: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    room_type: Mapped[RoomType] = mapped_column(
        Enum(RoomType, native_enum=False),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True
    )
