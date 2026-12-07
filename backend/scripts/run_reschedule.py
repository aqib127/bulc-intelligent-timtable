"""Test the rescheduling feature against synthetic disruptions."""

import asyncio
import time

from sqlalchemy import select

from app.algorithms.greedy_constructor import construct, load_context
from app.algorithms.reschedule import Disruption, reschedule
from app.algorithms.simulated_annealing import run_sa
from app.algorithms.soft_constraints import score
from app.algorithms.validator import validate
from app.db.session import AsyncSessionLocal
from app.models.academic import AcademicTerm


async def main() -> None:
    async with AsyncSessionLocal() as db:
        term = (await db.execute(
            select(AcademicTerm).where(AcademicTerm.is_active.is_(True))
        )).scalar_one()
        ctx = await load_context(db, term.id)

        # 1. Produce a realistic baseline timetable
        base, _ = construct(ctx)
        print("Running SA to produce baseline (this is the 'approved' timetable) …")
        sa = run_sa(ctx, base, iterations=5000, seed=42)
        baseline = sa.best_state
        print(f"  baseline penalty: {sa.best_penalty}")
        print(f"  baseline violations: {len(validate(baseline, ctx))}")

        # 2. Build three disruptions of increasing severity
        sample_slots = list(ctx.slots.keys())[:6]
        sample_teachers = list(ctx.teachers.keys())[:3]
        sample_rooms = list(ctx.rooms.keys())[:1]

        disruptions = [
            ("teacher T1 unavailable (3 slots)",
             Disruption(teacher_unavailable={
                 (sample_teachers[0], s) for s in sample_slots[:3]
             })),
            ("teacher T1+T2 unavailable (6 slots)",
             Disruption(teacher_unavailable={
                 (sample_teachers[0], s) for s in sample_slots[:3]
             } | {
                 (sample_teachers[1], s) for s in sample_slots[3:6]
             })),
            ("room LH-01 closed for whole week",
             Disruption(room_closed=set(sample_rooms))),
        ]

        print("\n=== Reschedule results ===")
        print(f"{'disruption':<40} {'affected':>9} {'repaired':>9} "
              f"{'Δ penalty':>10} {'runtime':>8}")
        for label, disruption in disruptions:
            t0 = time.time()
            result = reschedule(ctx, baseline, disruption)
            elapsed = time.time() - t0

            violations = validate(result.new_state, ctx)
            delta = result.penalty_after - result.penalty_before
            print(f"{label:<40} {len(result.removed):>9} "
                  f"{len(result.repaired):>9} {delta:>+10} "
                  f"{elapsed * 1000:>6.1f}ms")
            print(f"  violations after repair: {len(violations)}")
            print(f"  failed to place         : {len(result.failed)}")


if __name__ == "__main__":
    asyncio.run(main())
