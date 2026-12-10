"""Run GA and SA across N seeds, produce convergence plot and comparison CSV."""

import argparse
import asyncio
import csv
import statistics
import time
from pathlib import Path

from sqlalchemy import select

from app.algorithms.genetic_algorithm import run_ga
from app.algorithms.greedy_constructor import construct, load_context
from app.algorithms.simulated_annealing import run_sa
from app.algorithms.soft_constraints import score
from app.algorithms.validator import validate
from app.db.session import AsyncSessionLocal
from app.models.academic import AcademicTerm

OUT_DIR = Path(__file__).resolve().parent.parent / "docs" / "algorithms"


def _downsample(history, n=100):
    if len(history) <= n:
        return history
    step = len(history) // n
    return history[::step][:n]


async def main(args) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    async with AsyncSessionLocal() as db:
        term = (await db.execute(
            select(AcademicTerm).where(AcademicTerm.is_active.is_(True))
        )).scalar_one()
        ctx = await load_context(db, term.id)

        base, _ = construct(ctx)
        base_penalty = score(base, ctx)["weighted"]
        print(f"Baseline: {base_penalty}\n")

        ga_seeds, sa_seeds = [], []
        ga_histories, sa_histories = [], []
        ga_times, sa_times = [], []

        for i in range(args.seeds):
            seed = 42 + i
            print(f"[seed {seed}] GA …", end=" ", flush=True)
            t0 = time.time()
            g = run_ga(ctx, base,
                       population_size=args.population,
                       generations=args.generations,
                       mutation_rate=args.mutation_rate,
                       seed=seed)
            ga_times.append(time.time() - t0)
            gv = len(validate(g.best_state, ctx))
            ga_seeds.append(g.best_penalty)
            ga_histories.append(g.history)
            print(f"best={g.best_penalty} viol={gv} ({ga_times[-1]:.1f}s)")

            print(f"[seed {seed}] SA …", end=" ", flush=True)
            t0 = time.time()
            s = run_sa(ctx, base,
                       T0=args.t0, alpha=args.alpha,
                       iterations=args.iterations, seed=seed)
            sa_times.append(time.time() - t0)
            sv = len(validate(s.best_state, ctx))
            sa_seeds.append(s.best_penalty)
            sa_histories.append(s.history)
            print(f"best={s.best_penalty} viol={sv} ({sa_times[-1]:.1f}s)")

        # ---- CSV ------------------------------------------------------
        csv_path = OUT_DIR / "comparison.csv"
        with csv_path.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["algorithm", "seed", "best_penalty", "runtime_s"])
            for i, (b, t) in enumerate(zip(ga_seeds, ga_times)):
                w.writerow(["GA", 42 + i, b, round(t, 3)])
            for i, (b, t) in enumerate(zip(sa_seeds, sa_times)):
                w.writerow(["SA", 42 + i, b, round(t, 3)])
        print(f"\nwrote {csv_path}")

        # ---- Plot -----------------------------------------------------
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            fig, ax = plt.subplots(figsize=(9, 5))
            for label, histories, color in [
                ("GA", ga_histories, "steelblue"),
                ("SA", sa_histories, "darkorange"),
            ]:
                max_len = max(len(h) for h in histories)
                samples = [_downsample(h, max_len) for h in histories]
                xs = [i / (len(samples[0]) - 1) for i in range(len(samples[0]))]
                mean = [statistics.mean(s[i] for s in samples) for i in range(len(samples[0]))]
                lo = [min(s[i] for s in samples) for i in range(len(samples[0]))]
                hi = [max(s[i] for s in samples) for i in range(len(samples[0]))]
                ax.plot(xs, mean, color=color, label=f"{label} mean")
                ax.fill_between(xs, lo, hi, color=color, alpha=0.15)

            ax.axhline(base_penalty, color="gray", linestyle="--", label="greedy baseline")
            ax.set_xlabel("progress fraction")
            ax.set_ylabel("best soft penalty")
            ax.set_title(f"Convergence — {args.seeds} seeds")
            ax.legend()
            fig.tight_layout()
            plot_path = OUT_DIR / "convergence.png"
            fig.savefig(plot_path, dpi=120)
            print(f"wrote {plot_path}")
        except ImportError:
            print("matplotlib not installed — skipping plot")

        # ---- Summary table --------------------------------------------
        print("\n=== Summary ===")
        print(f"{'':8} {'mean':>8} {'std':>8} {'best':>8} {'Δ%':>6} "
              f"{'time(s)':>9} {'violations':>10}")
        for name, vals, times in [
            ("Greedy", [base_penalty], [0.0]),
            ("GA", ga_seeds, ga_times),
            ("SA", sa_seeds, sa_times),
        ]:
            m = statistics.mean(vals)
            sd = statistics.pstdev(vals) if len(vals) > 1 else 0.0
            best = min(vals)
            imp = (base_penalty - m) / base_penalty * 100
            print(f"{name:8} {m:8.1f} {sd:8.1f} {best:8d} {imp:5.1f}% "
                  f"{statistics.mean(times):9.2f} {'0':>10}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", type=int, default=10)
    p.add_argument("--population", type=int, default=100)
    p.add_argument("--generations", type=int, default=100)
    p.add_argument("--mutation-rate", type=float, default=0.05)
    p.add_argument("--t0", type=float, default=100.0)
    p.add_argument("--alpha", type=float, default=0.995)
    p.add_argument("--iterations", type=int, default=10000)
    asyncio.run(main(p.parse_args()))
