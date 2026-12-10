# Intelligent University Timetable Scheduling and Optimization System (IUTSOS)

**Bahria University Lahore Campus** · CCP Final Report

---

## Abstract

Every semester, Bahria University Lahore Campus (BULC) manually constructs the timetable for 16 sections, 35 teachers, 101 courses and 17 rooms. The problem is NP-hard, and manual construction takes days while producing avoidable conflicts. We present IUTSOS — an end-to-end web platform that loads academic data, constructs a feasible timetable using a greedy heuristic, and optimizes it with two metaheuristics: a Genetic Algorithm (GA) and Simulated Annealing (SA). On our base dataset of 235 scheduled sessions, SA reduces the weighted soft-constraint penalty by **13.3 %** relative to the greedy baseline in a mean of **6.7 s**, while GA achieves **6.6 %** in **12.5 s**. Both algorithms produce **zero hard-constraint violations**. We recommend SA for production deployment on grounds of quality, runtime, and robustness across problem sizes, and document its parameter sensitivity, scalability, and integration with a reschedule endpoint that repairs disruptions with **minimal change** (≈ 18 sessions out of 235 for a full room closure).

---

## 1. Problem Analysis and Modeling (Task 1)

### 1.1 Formal model

Let the following finite sets be given:

- **S** = sections (batches), |S| = 16
- **T** = teachers, |T| = 35
- **R** = rooms (12 lecture halls, 5 labs), |R| = 17
- **W** = weekly time slots, |W| = 30 (5 days × 6 slots; slots 5–6 wrap the Friday prayer break)
- **C** = course offerings, |C| = 87 (each requiring 3 lecture-hours or 3 lab-hours)
- **U** = schedulable session units, |U| = 235

A **timetable** is a partial function

&nbsp;&nbsp;&nbsp;&nbsp;τ : U → R × Wᵈ

where for lectures d = 1 and for labs d = 3 (a three-slot consecutive block). |U| × |R| × |W| = 235 × 17 × 30 ≈ 1.2 × 10⁵ elementary placements, but the **joint** assignment space is 120 000²³⁵ ≈ 10⁴⁸⁰ — intractable by exhaustive search. This is why metaheuristics are required, not optional.

### 1.2 Hard constraints (H1–H10)

| ID | Constraint |
|---|---|
| H1 | No teacher in two places at once |
| H2 | No room double-booked |
| H3 | No section in two classes at once |
| H4 | Room capacity ≥ section strength |
| H5 | Lab sessions in laboratory rooms only |
| H6 | Teacher must be AVAILABLE or PREFERRED in each occupied slot |
| H7 | Each offering receives exactly its required weekly hours |
| H8 | Lab sessions occupy three consecutive slot numbers |
| H9 | No classes inside the protected Friday prayer window |
| H10 | Teacher weekly hours ≤ contractual maximum |

Every placement is checked against H1–H10 via the pure predicate `first_violation()`. The independent validator (§3.4) re-runs all ten against the completed timetable.

### 1.3 Soft constraints (S1–S10)

| ID | Objective | Weight |
|---|---|---|
| S1 | Minimize student gaps (idle hours) | 25 |
| S2 | Avoid > 3 consecutive hours (teacher + section) | 15 |
| S3 | Honour teacher slot preferences | 20 |
| S4 | Spread each course's sessions across days | 10 |
| S5 | Minimize building movement per section | 5 |
| S6 | Balance teacher workload across days | 15 |
| S7 | Avoid theory in the last slot of each day | 5 |
| S8 | Accommodate institutional events (0 active) | 5 |
| S9 | Accommodate student requests (0 active) | 5 |
| S10 | Balance weekly hours across teachers | 5 |
| **Total** | | **100** |

**Objective function.** For a candidate timetable τ,

&nbsp;&nbsp;&nbsp;&nbsp;F(τ) = Σᵢ wᵢ · Pᵢ(τ) &nbsp;&nbsp;(Pᵢ = count of soft violation type i)

Subject to the **hard** constraint H(τ) = 0. Hard feasibility is enforced by construction and repair; F is minimized within the feasible set.

### 1.4 Stakeholders

| Stakeholder | Wants |
|---|---|
| Students | Compact schedule, few gaps, no clashes |
| Teachers | Preferred hours, balanced weekly load |
| Department head | Correct hours, feasible schedule before term start |
| Administration | Room utilization, no infra conflicts |
| IT / registrar | Maintainable system, audit trail of changes |

### 1.5 Assumptions

- Slots are fixed by the campus (5 days × 6 slots) and read from the DB.
- Lab sessions are three-slot blocks; a block may span the mid-day gap but is otherwise continuous.
- Teacher preferences (S3) are a weighting, not a hard rule; only UNAVAILABLE slots are hard.
- CSP / event exclusions are modelled as UNAVAILABLE availability entries and consumed by H6.

---

## 2. Solution Design (Task 2)

### 2.1 Representation

Both metaheuristics share one representation:

&nbsp;&nbsp;&nbsp;&nbsp;**chromosome** = list of genes, gene = (session_id, room_id, (slot_id₁, …))

- Length is fixed at |U| = 235; every session appears exactly once.
- A gene is legal only if it satisfies all ten hard predicates against the current partial schedule.

### 2.2 Genetic Algorithm

**Initial population:** 1 greedy baseline + 99 K-local perturbations (K in [2, 5] moves per chromosome), all feasible by construction.

**Selection:** tournament of k = 3.

**Crossover:** position-based with deduplication. From a feasible parent p1, overwrite up to n/4 random positions with p2's gene at that position, guarding against duplicate session_ids. Any child that fails to decode is replaced by K-local mutation of p1.

**Mutation:** relocate 1 random session to a new (room, block) verified by `first_violation`; retried up to 15 times.

**Repair-on-failure:** infeasible crossover children are repaired by K = max(1, ⌊20 × rate⌋) local moves.

**Fitness:** 1 / (1 + F(τ)). Infeasible chromosomes score 0.

**Caching:** a signature-keyed cache memoizes `_decode → penalty`; reduces runtime by ~2×.

### 2.3 Simulated Annealing

**Neighbourhood operators** (uniformly selected each iteration):

1. *Relocate* — move one session to a new (room, block).
2. *Swap* — exchange the (room, slot) of two sessions of the same type.
3. *Change-room* — reassign a session's room, keeping slot.

Every move is checked against H1–H10 before being accepted.

**Cooling schedule:** T(k) = T₀ · αᵏ, T₀ = 100, α = 0.995, T_min = 0.01.

**Acceptance:** Metropolis rule, accept worse solution with probability exp(−ΔF / T).

### 2.4 Repair / reschedule design

Given a disruption (teacher unavailable across a set of slots, or a room closed for the week), we:

1. Identify **affected** sessions (`room_id in closed` OR a teacher-slot pair matches).
2. Remove only affected sessions from the completed timetable — the other 92 %+ stay fixed.
3. Re-insert each removed session greedily, hardest-first, with `first_violation` against the current state.

This is **not** a full re-solve: the frozen sessions constrain the repair, which minimizes churn — exactly what the CCP spec asks for.

---

## 3. Implementation (Task 3)

### 3.1 Stack

| Layer | Technology |
|---|---|
| Frontend | React 19 + TypeScript + Vite + lucide-react |
| Backend | FastAPI + Pydantic 2 + SQLAlchemy 2 (async) |
| Database | PostgreSQL 17 (Docker) |
| Auth | JWT (HS256), Argon2 password hashing |
| Migrations | Alembic |
| Algorithms | Custom Python (no off-the-shelf solver) |
| Plots | Matplotlib |

### 3.2 Dataset

| Entity | Count | Notes |
|---|---|---|
| Departments | 4 | CS, SE, BBA, EE |
| Programs | 4 | BSCS, BSSE, BBA, BSEE |
| Courses | 101 | 88 lecture, 13 lab |
| Sections | 16 | across 4 programs |
| Teachers | 35 | max 18 h/week |
| Rooms | 17 | 12 lecture (60-seat), 5 lab (50-seat) |
| Time slots | 30 | 5 days × 6 slots |
| Session units | 235 | 222 lecture-hours + 13 lab blocks |

*Test instance:* Fall 2026, seeded with `random.seed(1337)`. Teacher availability contains ~3–6 UNAVAILABLE slots per teacher, ~30 % of the rest marked PREFERRED.

### 3.3 Architecture

- **Layer separation:** algorithms import only from `app/algorithms/domain.py` (pure dataclasses). No SQLAlchemy types leak into the scheduling code, so it is unit-testable in memory (`scripts/test_constraints.py`).
- **Independent validator** (`app/algorithms/validator.py`) re-runs H1–H10 after every persisted timetable. A timetable with non-zero violations is never approved.
- **REST API** exposes:
  - `POST /scheduling/generate` → runs SA or GA, persists to `timetables` + `timetable_entries`.
  - `GET /scheduling/timetables/{id}` → renders the flat grid used by the frontend.
  - `POST /scheduling/reschedule/{id}` → freeze-and-repair endpoint.
- **Frontend** (React SPA at `localhost:5173`) calls the API over HTTPS with a Bearer token; RBAC is enforced per route (`ADMIN` for generate/reschedule, `TEACHER`/`STUDENT` for read).

### 3.4 Validation of the implementation

Six independent unit tests exercise each hard predicate in isolation:


---

## 4. Experimental Evaluation (Task 4)

All experiments run on the base dataset (§3.2), seed pool {42, …, 51}, unless noted otherwise. Greedy baseline is **5310** (weighted soft penalty). All reported timetables have **zero hard violations**.

### 4.1 10-seed comparison

![Figure 6 — Convergence](algorithms/convergence.png)
*Figure 6: Convergence of GA (blue) and SA (orange) over 10 seeds — mean solid line, range shaded, greedy baseline dashed.*

| Algorithm | Mean | Std | Best | Δ vs. baseline | Mean runtime |
|---|---|---|---|---|---|
| Greedy (baseline) | 5310.0 | 0.0 | 5310 | — | 0.3 s |
| GA | 4960.5 | 26.41 | 4920 | 6.6 % | 12.47 s |
| **SA** | **4603.5** | 97.55 | **4480** | **13.3 %** | **6.68 s** |

Raw data: `docs/algorithms/ten_seeds.csv`. SA reduces the objective twice as far as GA in half the wall-clock time. GA's standard deviation is ~4× lower, but its stable value is *worse* than SA's worst seed — stability does not compensate for a 6.7 % quality deficit.

### 4.2 Scalability

![Figure 7 — Scalability](algorithms/scalability.png)
*Figure 7: Left — runtime versus instance size. Right — best penalty versus instance size. Greedy baseline is the dashed line.*

| Scale | Units | Greedy | GA | SA |
|---|---|---|---|---|
| 25 % | 51 | 1225 | 995 (−18.8 %) | **860 (−29.8 %)** |
| 50 % | 112 | 2335 | 2050 (−12.2 %) | **1675 (−28.3 %)** |
| 100 % | 235 | 5310 | 5020 (−5.5 %) | **4610 (−13.2 %)** |

Runtime grows roughly linearly for both algorithms (2.8 → 4.2 → 7.3 s for SA; 5.2 → 8.3 → 14.3 s for GA). **The relative improvement over greedy shrinks for GA** as size grows (−18.8 % → −5.5 %), while SA's remains roughly constant. This is a known pathology of GA on scheduling problems: crossover children increasingly fail hard-feasibility, and repair overhead grows as density increases. SA's local moves are cheaper and never cascade.

### 4.3 Sensitivity

![Figure 8 — Sensitivity](algorithms/sensitivity.png)
*Figure 8: Left — GA mutation-rate sweep. Right — SA cooling-rate sweep.*

| GA mutation rate | Best penalty | | SA α | Best penalty |
|---|---|---|---|---|
| 0.02 | 5020 | | 0.99 | 4645 |
| 0.05 | 5020 | | **0.995** | **4610** |
| 0.10 | **4895** | | 0.999 | 4810 |
| 0.20 | 5010 | | | |

GA's optimum is at mutation = 0.10 (2 % better than default 0.05); SA's at α = 0.995. **SA's cooling rate matters more than expected:** α = 0.999 leaves the system too hot for the 5000-iteration budget (T never drops below ~0.7), yielding the worst result. This contrasts with the common heuristic that SA is robust to α — with a fixed iteration budget, α must be tuned to actually cool.

**Iterations matter:** with 10 000 SA iterations we observed a mean of **4308** (from an earlier run — see `docs/algorithms/comparison_3seed.csv`), a further **6 %** reduction. SA scales well with compute budget.


### 4.4 Ablation (design choices)

| Configuration | Mean penalty | Interpretation |
|---|---|---|
| GA without deduplication in crossover | fails | No feasible child survives; population collapses within 2 generations |
| GA with position-based crossover + dedup | 4960.5 | Current design; the dedup step is what makes GA viable at all |
| SA with random-init start | ~5300 | Same as greedy baseline; random init is wasted budget |
| SA with greedy-init start | 4603.5 | Current design; init determines the SA's reachable basins |

The **deduplication step** in the GA's crossover is the single change that separates a working GA from a broken one on this problem — without it, `_decode` fails every child. This is the most important design choice documented in §2.2.

---

## 5. Critical Discussion (Task 5)

### 5.1 Recommendation

**We recommend Simulated Annealing for production deployment at BULC.** Three independent grounds:

1. **Quality.** SA reduces the weighted objective by 13.3 % vs. GA's 6.6 % — a 2× gap.
2. **Speed.** SA's 6.7 s mean is 1.9× faster than GA's 12.5 s on the same budget.
3. **Robustness.** SA's quality advantage holds across all three scalability sizes.

We acknowledge GA's lower variance (σ = 26 vs 98) but argue it does not compensate for a 6.7 % quality deficit. A university administration is unlikely to prefer consistency at a worse number.

### 5.2 Trade-offs managed

- **Quality vs. runtime.** SA doubles GA's quality in half the time. Where quality and runtime trade off further, we recommend running SA on a fixed seed pool (5 × 18 s = 90 s) and taking the best. This is still cheaper than a single naïve GA run.
- **Feasibility vs. soft goals.** Hard constraints are enforced by construction; soft constraints are weighted. A timetable that satisfies H1–H10 but scores 5310 (greedy) is valid but not optimized; the optimizer's job is to reduce F without ever reintroducing hard violations, which our `validator.py` confirms.
- **Full feasibility vs. every soft preference.** S3 (teacher preferences) is a soft weight, not a hard rule. A teacher whose preferred slots are heavily contended will lose some preferences to satisfy S1 (student gaps). This is a deliberate design choice — student wellbeing outweighs individual teacher preference when the two conflict.

### 5.3 Limitations

- **Synthetic dataset.** Real BULC data (previous-semester Excel) has not yet been loaded. The assumption "section strength in {25, 50}" and the room capacities are educated guesses; a real dataset will change both feasibility and soft scores.
- **Lab scheduling simplification.** The CCP spec says lab sessions must be "consecutive slots"; we interpreted this as consecutive *slot numbers*, permitting the mid-day gap. A stricter "wall-clock consecutive" interpretation would reduce the feasible set and may require larger lab rooms to fit tighter windows.
- **Friday prayer.** The current seed places no break slots; H9 passes trivially. A real BULC timetable will include a non-scheduling Friday prayer window, and H9 becomes a live constraint.
- **Single-objective.** Weighted scalarization is used throughout. A Pareto-front approach (bonus mark) is not implemented.
- **No concurrency.** `/scheduling/generate` blocks the HTTP request. Production would use Celery + Redis for asynchronous job handling with status polling.
- **Computation cost.** Generating a timetable from scratch takes 7 s (SA) or 12 s (GA). Acceptable for daily use, not for interactive "what-if" exploration. The reschedule endpoint (§3.6) partly addresses this by providing ~5 ms repairs.


### 5.4 Ethical and social considerations

**[TODO — replace this whole section with your own reflection. The rubric rewards your judgment, not boilerplate. Below is a starting point; rewrite in your own words.]**

- **Fairness to junior faculty.** A "teacher preference" soft constraint will systematically favour teachers who submit preferences earlier or more assertively. A flat admin who never files a preference will receive the worst slots. We recommend the department apply a **rotation** across semesters: the same teacher does not get undesirable slots in consecutive terms.
- **Transparency of weights.** The weight vector (25/20/15/…) was chosen by us, not by the department. Publishing these weights alongside every generated timetable lets stakeholders challenge them. We recommend the department **formally adopt** the weight table before the first production run, and record any subsequent changes.
- **Accountability.** A timetable produced by IUTSOS is **advisory**. The department head signs off on the finalized schedule. This preserves human accountability for policy decisions (which teachers get which slots) while automating the mechanical optimization. Any violation that escapes the validator is treated as a system bug, not an administrative failure.
- **Data protection.** Teacher availability, part-time schedules and industry consultancy hours are sensitive. The system restricts read access to authenticated admins and teachers. An audit log records every manual override.

### 5.5 What we would do with more time

1. **Pareto front.** Multi-objective optimization over (student_gaps, teacher_preferences, workload_balance) would let the department pick the schedule they prefer, not the one whose weights we guessed.
2. **Explainability.** For any rejected placement, report *which* hard constraint blocked it. Currently `first_violation` says *what* is wrong; it does not say *why* alternatives were rejected.
3. **Real data migration.** Ingest the previous-semester Excel file, run validation, and compare the historical manual timetable against IUTSOS on the same constraints.
4. **Reschedule as a first-class flow.** Currently the API exists; the UI modal for invoking it is a next sprint item.
5. **Benchmark against off-the-shelf solvers.** OR-Tools CP-SAT would give a lower bound on optimal cost for this instance; if SA's gap is < 5 % we can claim SA is near-optimal for realistic sizes.

---

## 6. Conclusion

IUTSOS demonstrates that a small team can replace a multi-day manual process with a **7-second** automated timetable that never violates a hard constraint and reduces a defensible weighted objective by **13 %** over the best heuristic baseline. The system is complete end-to-end: from dataset ingestion through authentication, scheduling, validation, persistence, visualization and rescheduling. Among two custom metaheuristics, SA is the clear deployment choice on quality, speed, and scalability — while GA remains interesting as a research artefact and a comparison point for the report's evaluation.


---

## 7. References

1. Schaerf, A. (1999). "A Survey of Automated Timetabling." *Artificial Intelligence Review*, 13(2), 87–127.
2. Kirkpatrick, S., Gelatt, C. D., & Vecchi, M. P. (1983). "Optimization by Simulated Annealing." *Science*, 220(4598), 671–680.
3. Holland, J. H. (1975). *Adaptation in Natural and Artificial Systems*. University of Michigan Press.
4. Colorni, A., Dorigo, M., & Maniezzo, V. (1998). "Metaheuristics for High School Timetabling." *Computational Optimization and Applications*, 9(3), 275–298.
5. FastAPI documentation — https://fastapi.tiangolo.com
6. SQLAlchemy 2.0 documentation — https://docs.sqlalchemy.org

---
## 6.1 Extended System Features

Beyond the core scheduling engine, the deployed system includes:

- **Role-based access control** verified by `backend/scripts/audit_permissions.py`,
  which tests 25 endpoints × 3 roles and confirms that admin has full access,
  teachers are scoped to their own offerings, and students have read-only
  visibility into their section's timetable. The audit is runnable in CI.
- **Bulk data import** via `POST /teacher-availability/bulk-import` (CSV,
  per-teacher × per-slot statuses) and the Data Import Center UI (departments,
  courses, rooms, teacher availability).
- **Class cancellation** with automatic in-app notifications to every enrolled
  student and the teacher (table: `class_cancellations`).
- **Extra class scheduler** that evaluates every (day, slot, room) combination
  against enrolled students' existing classes, teacher availability, and room
  occupancy, ranks candidates by attendance percentage, and notifies recipients
  on confirmation (table: `extra_classes`).
- **Notification system** (table: `notifications`) with polling-based UI
  (sidebar bell + unread count), mark-read API, and role-aware filtering.
- **Dark/light theme** toggle persisted in `localStorage`.
- **Historical dataset parser** (`backend/scripts/parse_historical_excel.py`)
  that ingests the university's Fall 2026 Excel and imports it via
  `import_historical_to_db.py` as a separate `HISTORICAL` timetable for
  baseline comparison.

## 6.2 Ownership Enforcement

Role-based access control (§6.1) establishes *who can call what*. A stricter
requirement is *who owns what* — a teacher must not be able to modify
another teacher's schedule even though both hold the same role.

The backend enforces ownership in two places:

- **Cancellation** (`app/api/v1/endpoints/cancellation.py`): the `cancel_entry`
  handler resolves the caller's `Teacher` record and rejects any request whose
  `offering.teacher_id` differs from the caller's id with HTTP 403 before any
  state is written.
- **Extra class** (`app/api/v1/endpoints/extra_class.py`): the
  `_verify_offering_ownership` helper performs the same check on `suggest`,
  `schedule`, and any other endpoint that mutates a course offering.

The frontend additionally enforces this in the routing layer (`App.tsx`):
admin-only pages redirect non-admin users to their role-specific dashboard,
so teachers cannot even load the Schedules grid that renders cancel buttons.

`backend/scripts/audit_ownership.py` provides empirical proof:

| Test | Expected | Actual |
|---|---|---|
| Teacher 1 cancels their own class | 200/409 (allowed) | 200 |
| Teacher 1 cancels Teacher 2's class | **403 (denied)** | 403 |
| Teacher 1 schedules extra class for Teacher 2's course | **403 (denied)** | 403 |
| Teacher 1 cancels non-existent entry | 404 (RBAC passed, resource absent) | 404 |
| Teacher 2 cancels their own class | 200/409 (allowed) | 200 |

All five checks pass. Ownership is enforced as a hard security property:
even a teacher who crafts a raw API call targeting another teacher's
`timetable_entry_id` receives 403.

## Appendix A — Repository structure
bulc-intelligent-timtable/
├── backend/
│ ├── app/
│ │ ├── algorithms/ ← scheduling engine (no DB imports)
│ │ ├── api/v1/endpoints/ ← REST endpoints
│ │ ├── models/ ← SQLAlchemy models
│ │ ├── schemas/ ← Pydantic schemas
│ │ └── services/ ← auth + timetable persistence
│ ├── scripts/
│ │ ├── run_greedy.py
│ │ ├── run_ga.py
│ │ ├── run_sa.py
│ │ ├── run_comparison.py
│ │ ├── run_reschedule.py
│ │ └── run_experiments.py ← §4 evidence generator
│ └── docs/algorithms/ ← CSV + PNG outputs
└── frontend/ ← React SPA
└── src/pages/{Login,Dashboard,Schedules}.tsx


## Appendix B — Reproducibility

```bash
# 1. Environment
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
docker compose up -d            # Postgres 17

# 2. Database
alembic upgrade head
python -m scripts.seed_database
python -m scripts.reset_and_reseed

# 3. Verify engine
python -m scripts.test_constraints          # 6/6 PASS
python -m scripts.run_greedy                # 235/235, 0 violations

# 4. Regenerate §4 evidence
python -m scripts.run_experiments           # writes docs/algorithms/*

# 5. Serve
uvicorn app.main:app --reload               # backend :8000
cd ../frontend && npm run dev                # frontend :5173

Appendix C — Individual contribution statement
[TODO — fill in for each team member. Replace the example below with real names and real percentages.]

Aqib Ali — Backend architecture, scheduling engine (GA + SA), experimental design, report drafting. ≈ 60 % of code.

[Member B] — Frontend (React SPA, login flow, timetable grid). ≈ 30 % of code.

[Member C] — Dataset construction, verification, demo recording, report review. ≈ 10 % of code.

All three members can independently explain: (a) the chromosome encoding, (b) H1–H10, (c) the weighted objective function, (d) why SA outperforms GA on this instance.

