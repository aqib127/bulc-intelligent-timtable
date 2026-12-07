"""Run the Genetic Algorithm on the seeded dataset."""

import argparse
import asyncio
import time

from sqlalchemy import select

from app.algorithms.genetic_algorithm import run_ga
from app.algorithms.greedy_constructor import construct, load_context
from app.algorithms.soft_constraints import score
from app.algorithms.validator import validate
from app.db.session import AsyncSessionLocal
from app.models.academic import AcademicTerm


async def main(args) -> None:
    async with AsyncSessionLocal() as db:
        term = (await db.execute(
            select(AcademicTerm).where(AcademicTerm.is_active.is_(True))
        )).scalar_one()
        ctx = await load_context(db, term.id)

        base, _ = construct(ctx)
        base_penalty = score(base, ctx)["weighted"]
        print(f"Baseline (greedy): {base_penalty}")

        print(f"\nRunning GA: pop={args.population} gens={args.generations} "
              f"rate={args.mutation_rate} seed={args.seed}")
        t0 = time.time()
        result = run_ga(
            ctx, base,
            population_size=args.population,
            generations=args.generations,
            mutation_rate=args.mutation_rate,
            seed=args.seed,
            verbose=True,
        )
        elapsed = time.time() - t0

        violations = validate(result.best_state, ctx)
        improvement = (base_penalty - result.best_penalty) / base_penalty * 100

        print(f"\n=== GA result ===")
        print(f"  best soft penalty : {result.best_penalty}")
        print(f"  improvement       : {improvement:.2f}%")
        print(f"  runtime           : {elapsed:.2f}s")
        print(f"  hard violations   : {len(violations)}")
        print(f"  history length    : {len(result.history)}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--population", type=int, default=100)
    p.add_argument("--generations", type=int, default=100)
    p.add_argument("--mutation-rate", type=float, default=0.05)
    p.add_argument("--seed", type=int, default=42)
    asyncio.run(main(p.parse_args()))
