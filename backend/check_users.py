"""Diagnostic: list users and verify passwords directly against the DB."""
import asyncio
from sqlalchemy import select
from app.db.session import AsyncSessionLocal
from app.models.resources import User, UserRole
from app.services.auth_service import verify_password

CANDIDATES = {
    "admin@bulc.edu.pk":       ["Admin@BULC2026", "Admin@123456"],
    "teacher001@bulc.edu.pk":  ["Admin@123456"],
    "teacher002@bulc.edu.pk":  ["Admin@123456"],
    "BULC-1001":               ["Student@123456"],
    "BULC-1002":               ["Student@123456"],
}


async def main():
    async with AsyncSessionLocal() as db:
        total = (await db.execute(select(User))).scalars().all()
        print(f"Total users in DB: {len(total)}")
        by_role = {}
        for u in total:
            by_role.setdefault(u.role.value, []).append(u)
        for role, users in by_role.items():
            print(f"  {role}: {len(users)}")

        print("\n=== Password check ===")
        for ident, passwords in CANDIDATES.items():
            if "@" in ident:
                stmt = select(User).where(User.email == ident)
            else:
                stmt = select(User).where(User.enrollment_number == ident)
            u = (await db.execute(stmt)).scalar_one_or_none()
            if u is None:
                print(f"  {ident:30} -> NOT FOUND")
                continue
            matches = [p for p in passwords if verify_password(p, u.hashed_password)]
            print(f"  {ident:30} -> role={u.role.value:8} "
                  f"pw_matches={matches or 'none of ' + str(passwords)}")


if __name__ == "__main__":
    asyncio.run(main())