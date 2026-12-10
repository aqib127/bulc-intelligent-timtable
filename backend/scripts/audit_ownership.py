"""Prove ownership enforcement: teacher A cannot touch teacher B's classes.

For each ownership test:
  - Log in as teacher001 and teacher002
  - Try to cancel one of teacher001's classes → expect 200/409 (allowed)
  - Try to cancel one of teacher002's classes → expect 403 (denied)
  - Try to request extra class for teacher002's offering → expect 403
  - Try to cancel a non-existent entry → expect 404 (RBAC passed)

Exit code: 0 if all checks pass, 1 otherwise.

Usage (backend must be running WITHOUT --reload):
  python scripts/audit_ownership.py
"""

import asyncio
import os
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE = "http://127.0.0.1:8000/api/v1"

T1_EMAIL = "teacher001@bulc.edu.pk"
T2_EMAIL = "teacher002@bulc.edu.pk"
PW = os.environ.get("AUDIT_TEACHER_PW", "Admin@123456")


async def login(client: httpx.AsyncClient, email: str, pw: str) -> str:
    try:
        r = await client.post(
            f"{BASE}/auth/login",
            json={"role": "TEACHER", "identifier": email, "password": pw},
        )
        if r.status_code != 200:
            return ""
        return r.json().get("access_token", "")
    except httpx.HTTPError as e:
        print(f"  login {email} failed: {e}")
        return ""


async def main():
    async with httpx.AsyncClient(timeout=20.0) as client:
        print("Logging in as teacher001 and teacher002…\n")
        t1_token = await login(client, T1_EMAIL, PW)
        t2_token = await login(client, T2_EMAIL, PW)
        if not (t1_token and t2_token):
            print("LOGIN FAILED — check both teacher accounts exist.")
            print(f"  teacher001: {len(t1_token)} chars")
            print(f"  teacher002: {len(t2_token)} chars")
            return 1
        print(f"  teacher001: {len(t1_token)} chars OK")
        print(f"  teacher002: {len(t2_token)} chars OK\n")

        # Resolve actual DB ids and find real entries to test against
        from sqlalchemy import select
        from app.db.session import AsyncSessionLocal
        from app.models.resources import Teacher, User
        from app.models.scheduling import TimetableEntry, CourseOffering

        async with AsyncSessionLocal() as db:
            t1_user = (await db.execute(
                select(User).where(User.email == T1_EMAIL)
            )).scalar_one()
            t1 = (await db.execute(
                select(Teacher).where(Teacher.user_id == t1_user.id)
            )).scalar_one()

            t2_user = (await db.execute(
                select(User).where(User.email == T2_EMAIL)
            )).scalar_one()
            t2 = (await db.execute(
                select(Teacher).where(Teacher.user_id == t2_user.id)
            )).scalar_one()

            t1_entry = (await db.execute(
                select(TimetableEntry, CourseOffering)
                .join(CourseOffering, CourseOffering.id == TimetableEntry.course_offering_id)
                .where(CourseOffering.teacher_id == t1.id)
                .limit(1)
            )).first()

            t2_entry = (await db.execute(
                select(TimetableEntry, CourseOffering)
                .join(CourseOffering, CourseOffering.id == TimetableEntry.course_offering_id)
                .where(CourseOffering.teacher_id == t2.id)
                .limit(1)
            )).first()

            t2_offering = (await db.execute(
                select(CourseOffering)
                .where(CourseOffering.teacher_id == t2.id)
                .limit(1)
            )).scalar_one_or_none()

            if not (t1_entry and t2_entry):
                print("Could not find entries for both teachers — cannot run ownership test.")
                return 1

        t1_entry_id = t1_entry[0].id
        t2_entry_id = t2_entry[0].id
        t2_off_id = t2_offering.id if t2_offering else None

        print(f"Resolved test targets:")
        print(f"  teacher001 (id={t1.id}) owns entry_id={t1_entry_id}")
        print(f"  teacher002 (id={t2.id}) owns entry_id={t2_entry_id}")
        if t2_off_id:
            print(f"  teacher002 owns offering_id={t2_off_id}")
        print()

        h1 = {"Authorization": f"Bearer {t1_token}"}
        h2 = {"Authorization": f"Bearer {t2_token}"}

        tests = []

        # 1. T1 cancels own entry — expect 200 or 409
        r = await client.post(
            f"{BASE}/cancellations/entry/{t1_entry_id}",
            headers=h1, json={"reason": "ownership-test-own"},
        )
        tests.append((
            "teacher001 cancels OWN class",
            r.status_code, {200, 409},
        ))

        # 2. T1 cancels T2's entry — MUST be 403
        r = await client.post(
            f"{BASE}/cancellations/entry/{t2_entry_id}",
            headers=h1, json={"reason": "ownership-test-cross"},
        )
        tests.append((
            "teacher001 cancels teacher002's class",
            r.status_code, {403},
        ))

        # 3. T1 requests extra class for T2's offering — MUST be 403
        if t2_off_id:
            r = await client.post(
                f"{BASE}/extra-class/suggest",
                headers=h1, json={"offering_id": t2_off_id},
            )
            tests.append((
                "teacher001 extra-class for teacher002's course",
                r.status_code, {403},
            ))

        # 4. T1 on a non-existent entry — 404 means RBAC passed
        r = await client.post(
            f"{BASE}/cancellations/entry/999999",
            headers=h1, json={"reason": "ownership-test-404"},
        )
        tests.append((
            "teacher001 cancel non-existent entry (404 = RBAC passed)",
            r.status_code, {404},
        ))

        # 5. T2 cancels own entry — should succeed (proves T2 legitimately owns it)
        r = await client.post(
            f"{BASE}/cancellations/entry/{t2_entry_id}",
            headers=h2, json={"reason": "ownership-test-t2"},
        )
        tests.append((
            "teacher002 cancels OWN class",
            r.status_code, {200, 409},
        ))

        print(f"{'':2}{'Test':<56} {'Status':<10} {'Expected':<14} {'Result'}")
        print("-" * 100)
        failures = 0
        for label, actual, expected_set in tests:
            ok = actual in expected_set
            if not ok:
                failures += 1
            exp_str = " or ".join(str(x) for x in sorted(expected_set))
            print(f"  {label:<54} {actual:<10} {exp_str:<14} "
                  f"{'PASS' if ok else 'FAIL'}")

        print()
        print("=" * 100)
        if failures == 0:
            print("✅ ALL OWNERSHIP CHECKS PASSED")
            print("Backend correctly enforces: a teacher can only cancel/schedule")
            print("for their own classes; other teachers' classes return 403.")
            return 0
        print(f"❌ {failures} ownership check(s) failed.")
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
