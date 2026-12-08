"""Check is_active on all test users AND mimic the login handler."""
import asyncio
from sqlalchemy import select
from app.db.session import AsyncSessionLocal
from app.models.resources import User
from app.services.auth_service import verify_password


async def check(ident_type, ident, password):
    async with AsyncSessionLocal() as db:
        if ident_type == "email":
            q = select(User).where(User.email == ident.lower())
        else:
            q = select(User).where(User.enrollment_number == ident)
        u = (await db.execute(q)).scalar_one_or_none()
        if u is None:
            print(f"  {ident:30} NOT FOUND (type={ident_type})")
            return
        pw_ok = verify_password(password, u.hashed_password)
        print(f"  {ident:30} role={u.role.value:8} "
              f"is_active={u.is_active}  pw_ok={pw_ok}")


async def main():
    print("=== Login diagnostics ===\n")
    await check("email", "admin@bulc.edu.pk", "Admin@BULC2026")
    await check("email", "teacher001@bulc.edu.pk", "Admin@123456")
    await check("enroll", "BULC-1001", "Student@123456")


if __name__ == "__main__":
    asyncio.run(main())
