"""Phase 9 experiments: 10-seed comparison, scalability, sensitivity."""

from __future__ import annotations

import argparse
import asyncio
import csv
import statistics
import time
from pathlib import Path

from sqlalchemy import select

from app.algorithms.domain import SchedulingContext
from app.algorithms.genetic_algorithm import run_ga
from app.algorithms.greedy_constructor import construct, load_context
from app.algorithms.simulated_annealing import run_sa
from app.algorithms.soft_constraints import score
from app.algorithms.validator import validate
from app.db.session import AsyncSessionLocal
from app.models.academic import AcademicTerm

OUT = Path(__file__).resolve().parent.parent / "docs" / "algorithms"
OUT.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Context scaling — subsample sections to model smaller instances
# ---------------------------------------------------------------------------
def subsample_context(ctx: SchedulingContext, fraction: float) -> SchedulingContext:
    if fraction >= 1.0:
        return ctx
    n_keep = max(4, int(round(len(ctx.sections) * fraction)))
    ranked = sorted(
        ctx.sections.keys(),
        key=lambda k: -ctx.sections[k].student_strength,
    )
    keep = set(ranked[:n_keep])
    return SchedulingContext(
        teachers=ctx.teachers,
        rooms=ctx.rooms,
        slots=ctx.slots,
        sections={k: v for k, v in ctx.sections.items() if k in keep},
        units=tuple(u for u in ctx.units if u.section_id in keep),
        availability=ctx.availability,
        friday_prayer_slot_ids=ctx.friday_prayer_slot_ids,
    )


# ---------------------------------------------------------------------------
# Plot helper
# ---------------------------------------------------------------------------
def _try_import_matplotlib():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        return plt
    except ImportError:
        return None


# ---------------------------------------------------------------------------
# Experiment 1 — 10-seed comparison
# ---------------------------------------------------------------------------
def run_ten_seeds(ctx, base_state, base_penalty, seeds: int, sa_iters: int, ga_gens: int):
    print(f"\n[1] {seeds}-seed comparison")
    ga_vals, sa_vals = [], []
    ga_histories, sa_histories = [], []
    ga_runtime, sa_runtime = [], []

    for i in range(seeds):
        seed = 42 + i
        print(f"  seed {seed}: GA …", end=" ", flush=True)
        t0 = time.time()
        g = run_ga(ctx, base_state, generations=ga_gens, seed=seed)
        ga_runtime.append(time.time() - t0)
        ga_vals.append(g.best_penalty)
        ga_histories.append(g.history)
        print(f"{g.best_penalty} ({ga_runtime[-1]:.1f}s)", end=" | ", flush=True)

        print(f"SA …", end=" ", flush=True)
        t0 = time.time()
        s = run_sa(ctx, base_state, iterations=sa_iters, seed=seed)
        sa_runtime.append(time.time() - t0)
        sa_vals.append(s.best_penalty)
        sa_histories.append(s.history)
        print(f"{s.best_penalty} ({sa_runtime[-1]:.1f}s)")

    # CSV
    path = OUT / "ten_seeds.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["algorithm", "seed", "best_penalty", "runtime_s"])
        for i, (v, t) in enumerate(zip(ga_vals, ga_runtime)):
            w.writerow(["GA", 42 + i, v, round(t, 3)])
        for i, (v, t) in enumerate(zip(sa_vals, sa_runtime)):
            w.writerow(["SA", 42 + i, v, round(t, 3)])
    print(f"  wrote {path}")

    # Plot
    plt = _try_import_matplotlib()
    if plt is not None:
        fig, ax = plt.subplots(figsize=(10, 5.5))
        for label, histories, color in [
            ("GA", ga_histories, "steelblue"),
            ("SA", sa_histories, "darkorange"),
        ]:
            max_len = max(len(h) for h in histories)
            xs = list(range(max_len))
            mean = [statistics.mean(h[i] for h in histories) for i in xs]
            lo = [min(h[i] for h in histories) for i in xs]
            hi = [max(h[i] for h in histories) for i in xs]
            ax.plot(xs, mean, color=color, label=f"{label} mean", linewidth=2)
            ax.fill_between(xs, lo, hi, color=color, alpha=0.18, label=f"{label} range")
        ax.axhline(base_penalty, color="gray", linestyle="--", label="greedy baseline")
        ax.set_xlabel("iteration / generation")
        ax.set_ylabel("best soft penalty")
        ax.set_title(f"Convergence across {seeds} seeds")
        ax.legend(loc="upper right")
        ax.grid(alpha=0.2)
        fig.tight_layout()
        fig.savefig(OUT / "convergence.png", dpi=130)
        print(f"  wrote {OUT / 'convergence.png'}")

    # Summary
    print(f"\n  {'':8} {'mean':>8} {'std':>8} {'best':>8} {'Δ%':>7} {'time(s)':>9}")
    for name, vals, times in [
        ("Greedy", [base_penalty], [0.0]),
        ("GA", ga_vals, ga_runtime),
        ("SA", sa_vals, sa_runtime),
    ]:
        m = statistics.mean(vals)
        sd = statistics.pstdev(vals) if len(vals) > 1 else 0.0
        imp = (base_penalty - m) / base_penalty * 100
        print(f"  {name:8} {m:8.1f} {sd:8.2f} {min(vals):8d} {imp:6.1f}% {statistics.mean(times):9.2f}")


# ---------------------------------------------------------------------------
# Experiment 2 — Scalability (25 %, 50 %, 100 %)
# ---------------------------------------------------------------------------
def run_scalability(ctx, base_state, base_penalty, sa_iters: int, ga_gens: int):
    print("\n[2] Scalability (25 / 50 / 100 %)")
    scales = [0.25, 0.5, 1.0]
    rows = []
    for frac in scales:
        ctx_scaled = subsample_context(ctx, frac)
        state, unplaced = construct(ctx_scaled)
        base_pen = score(state, ctx_scaled)["weighted"]
        n_units = len(ctx_scaled.units)
        print(f"  scale={frac:.0%}  units={n_units:3d}  base_pen={base_pen}", end=" | ", flush=True)

        t0 = time.time()
        g = run_ga(ctx_scaled, state, generations=ga_gens, seed=42)
        ga_t = time.time() - t0
        t0 = time.time()
        s = run_sa(ctx_scaled, state, iterations=sa_iters, seed=42)
        sa_t = time.time() - t0
        print(f"GA={g.best_penalty} ({ga_t:.1f}s) SA={s.best_penalty} ({sa_t:.1f}s)")

        rows.append(dict(
            scale=frac, units=n_units,
            base_pen=base_pen,
            ga_pen=g.best_penalty, ga_t=ga_t,
            sa_pen=s.best_penalty, sa_t=sa_t,
        ))

    path = OUT / "scalability.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"  wrote {path}")

    plt = _try_import_matplotlib()
    if plt is not None:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))
        units = [r["units"] for r in rows]

        ax1.plot(units, [r["ga_t"] for r in rows], "o-", color="steelblue", label="GA")
        ax1.plot(units, [r["sa_t"] for r in rows], "s-", color="darkorange", label="SA")
        ax1.set_xlabel("sessions in instance")
        ax1.set_ylabel("runtime (s)")
        ax1.set_title("Runtime vs. problem size")
        ax1.grid(alpha=0.2); ax1.legend()

        ax2.plot(units, [r["ga_pen"] for r in rows], "o-", color="steelblue", label="GA")
        ax2.plot(units, [r["sa_pen"] for r in rows], "s-", color="darkorange", label="SA")
        ax2.plot(units, [r["base_pen"] for r in rows], "--", color="gray", label="greedy")
        ax2.set_xlabel("sessions in instance")
        ax2.set_ylabel("best soft penalty")
        ax2.set_title("Solution quality vs. problem size")
        ax2.grid(alpha=0.2); ax2.legend()

        fig.tight_layout()
        fig.savefig(OUT / "scalability.png", dpi=130)
        print(f"  wrote {OUT / 'scalability.png'}")


# ---------------------------------------------------------------------------
# Experiment 3 — Parameter sensitivity
# ---------------------------------------------------------------------------
def run_sensitivity(ctx, base_state, sa_iters: int, ga_gens: int):
    print("\n[3] Sensitivity")
    rows = []

    # GA — sweep mutation_rate
    for rate in [0.02, 0.05, 0.10, 0.20]:
        print(f"  GA mutation={rate:.2f} …", end=" ", flush=True)
        t0 = time.time()
        g = run_ga(ctx, base_state, generations=ga_gens,
                   mutation_rate=rate, seed=42)
        dt = time.time() - t0
        print(f"{g.best_penalty} ({dt:.1f}s)")
        rows.append(dict(algo="GA", param="mutation_rate", value=rate,
                         penalty=g.best_penalty, runtime_s=dt))

    # SA — sweep alpha
    for alpha in [0.99, 0.995, 0.999]:
        print(f"  SA alpha={alpha} …", end=" ", flush=True)
        t0 = time.time()
        s = run_sa(ctx, base_state, iterations=sa_iters,
                   alpha=alpha, seed=42)
        dt = time.time() - t0
        print(f"{s.best_penalty} ({dt:.1f}s)")
        rows.append(dict(algo="SA", param="alpha", value=alpha,
                         penalty=s.best_penalty, runtime_s=dt))

    path = OUT / "sensitivity.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"  wrote {path}")

    plt = _try_import_matplotlib()
    if plt is not None:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))
        ga_rows = [r for r in rows if r["algo"] == "GA"]
        sa_rows = [r for r in rows if r["algo"] == "SA"]

        ax1.plot([r["value"] for r in ga_rows], [r["penalty"] for r in ga_rows],
                 "o-", color="steelblue")
        ax1.set_xlabel("mutation rate")
        ax1.set_ylabel("best soft penalty")
        ax1.set_title("GA — mutation rate sensitivity")
        ax1.grid(alpha=0.2)

        ax2.plot([r["value"] for r in sa_rows], [r["penalty"] for r in sa_rows],
                 "s-", color="darkorange")
        ax2.set_xlabel("cooling α")
        ax2.set_ylabel("best soft penalty")
        ax2.set_title("SA — cooling rate sensitivity")
        ax2.grid(alpha=0.2)

        fig.tight_layout()
        fig.savefig(OUT / "sensitivity.png", dpi=130)
        print(f"  wrote {OUT / 'sensitivity.png'}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
async def main(args):
    async with AsyncSessionLocal() as db:
        term = (await db.execute(
            select(AcademicTerm).where(AcademicTerm.is_active.is_(True))
        )).scalar_one()
        ctx = await load_context(db, term.id)
        state, _ = construct(ctx)
        base_penalty = score(state, ctx)["weighted"]
        print(f"Baseline (greedy) = {base_penalty}")

        if args.quick:
            print("\nQUICK mode — running 1 seed for verification only")
            run_ten_seeds(ctx, state, base_penalty, seeds=1,
                          sa_iters=2000, ga_gens=20)
            return

        run_ten_seeds(ctx, state, base_penalty, seeds=args.seeds,
                      sa_iters=args.sa_iters, ga_gens=args.ga_gens)
        run_scalability(ctx, state, base_penalty,
                        sa_iters=args.sa_iters, ga_gens=args.ga_gens)
        run_sensitivity(ctx, state,
                        sa_iters=args.sa_iters, ga_gens=args.ga_gens)

        print("\n=== DONE ===")
        print(f"All outputs in {OUT.resolve()}/")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seeds", type=int, default=10)
    p.add_argument("--sa-iters", type=int, default=5000)
    p.add_argument("--ga-gens", type=int, default=50)
    p.add_argument("--quick", action="store_true")
    asyncio.run(main(p.parse_args()))
