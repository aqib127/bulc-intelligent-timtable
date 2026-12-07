"""Run the greedy constructor against the seeded database."""

import asyncio

from sqlalchemy import select

from app.algorithms.greedy_constructor import construct, load_context
from app.algorithms.soft_constraints import score
from app.algorithms.validator import validate
from app.db.session import AsyncSessionLocal
from app.models.academic import AcademicTerm


async def main() -> None:
    async with AsyncSessionLocal() as db:
        term = (await db.execute(
            select(AcademicTerm).where(AcademicTerm.is_active.is_(True))
        )).scalar_one()

        print(f"Loading context for term: {term.name} ({term.academic_year})")
        ctx = await load_context(db, term.id)
        print(f"  session units : {len(ctx.units)}")
        print(f"  teachers      : {len(ctx.teachers)}")
        print(f"  rooms         : {len(ctx.rooms)}")
        print(f"  slots         : {len(ctx.slots)}")
        print(f"  sections      : {len(ctx.sections)}")

        state, unplaced = construct(ctx)
        print(f"\nConstruction")
        print(f"  placed        : {len(state.sessions)}/{len(ctx.units)}")
        print(f"  unplaced      : {len(unplaced)}")
        for u in unplaced[:5]:
            print(f"    ✗ session {u.session_id} (offering {u.offering_id}, {u.session_type.value})")

        violations = validate(state, ctx)
        print(f"\nValidation")
        print(f"  hard violations: {len(violations)}")
        for v in violations[:10]:
            print(f"    {v.code}: {v.message}")

        s = score(state, ctx)
        print(f"\nSoft penalties (weighted = {s['weighted']})")
        for k, v in s["raw"].items():
            if v:
                print(f"  {k:<22} {v}")


if __name__ == "__main__":
    asyncio.run(main())
