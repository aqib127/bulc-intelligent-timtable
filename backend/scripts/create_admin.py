import sys
from pathlib import Path

# Get the backend project directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Add backend directory to Python's module search path
sys.path.insert(0, str(PROJECT_ROOT))

import asyncio
import getpass

from sqlalchemy import select

from app.db.session import AsyncSessionLocal
from app.models.resources import User, UserRole
from app.services.auth_service import hash_password

async def create_admin():
    print("\n===== IUTSOS ADMIN ACCOUNT SETUP =====\n")

    email = input("Administrator email: ").strip().lower()

    full_name = input("Administrator full name: ").strip()

    password = getpass.getpass("Administrator password: ")

    confirm_password = getpass.getpass(
        "Confirm password: "
    )

    if not email or not full_name:
        print("Email and name are required.")
        return

    if "@" not in email:
        print("Please enter a valid email address.")
        return

    if len(password) < 12:
        print("Password must contain at least 12 characters.")
        return

    if password != confirm_password:
        print("Passwords do not match.")
        return

    async with AsyncSessionLocal() as db:

        result = await db.execute(
            select(User).where(User.email == email)
        )

        existing_user = result.scalar_one_or_none()

        if existing_user:
            print("An account with this email already exists.")
            return

        admin = User(
            full_name=full_name,
            email=email,
            enrollment_number=None,
            hashed_password=hash_password(password),
            role=UserRole.ADMIN,
            is_active=True,
        )

        db.add(admin)

        await db.commit()

        print("\nAdministrator created successfully!")
        print("Email:", email)
        print("Role: ADMIN")


if __name__ == "__main__":
    asyncio.run(create_admin())
