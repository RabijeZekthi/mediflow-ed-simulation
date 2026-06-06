# MediFlow 🏥

**Agent-Based Simulation of Emergency Department Patient Flow & Resource Allocation**

Course project for *Applied AI* — Universiteti Metropolitan Tirana, AI Program.

MediFlow simulates an Emergency Department as a system of autonomous agents
(patients with severity levels, triage nurses, doctors) competing for finite
resources (treatment beds). It runs entirely in a web browser via Streamlit
— no terminal interaction required during the demo.

> Read [`Rationale.md`](./Rationale.md) for the academic write-up: problem
> definition, model design, experiments, results discussion, and references.

---

## Demo

```bash
streamlit run app.py
```

Then open the URL Streamlit prints (typically <http://localhost:8501>).

The dashboard includes:

- **Sidebar controls** for demand, staffing, triage policy (ESI vs FIFO),
  **inpatient boarding**, surge events, simulation speed, and seed.
- **Live KPI tiles**: arrivals, discharges, LWBS, deteriorations, length
  of stay, admissions/boarders, bed/doctor/nurse utilisation.
- **Bed map** showing real-time occupancy and distinguishing
  *treating* (red) from *boarding-blocked* (purple) beds.
- **Queue composition** broken down by Emergency Severity Index.
- **Time-series charts** (queues, resources incl. boarding beds,
  cumulative events).
- **Outcome charts**: average wait by acuity, acuity mix.
- **🔬 Validation panel** — compares the model's KPIs to published
  CDC NHAMCS / ACEP / CMS benchmark ranges so you can prove the
  simulator is realistic.
- **⚖️ Scenario A vs B comparison** — save two runs and get a
  side-by-side table + chart of how every headline KPI changed.
- **Event log** for play-by-play debugging.

Use **▶ Play**, **⏸ Pause**, **⏭ Step**, **🔄 Reset** to drive the simulation.

---

## Installation

Requires **Python 3.10+**.

```bash
# 1. Create a virtual environment (recommended)
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt
```

---

## Running the experiment sweeps

The Critical Analysis section of the rationale is backed by a batch runner
that performs five parameter sweeps (demand, staffing, policy, **boarding**,
surge).

```bash
# Full sweep (~3 minutes)
python -m experiments.run_experiments

# Smoke test (1 replication, ~30 seconds)
python -m experiments.run_experiments --quick
```

Outputs are written to `experiments/results/`:

- `summary.csv` — one row per simulated scenario with all KPIs
- `demand_sensitivity.png`, `policy_comparison.png`,
  `boarding_sensitivity.png` *(if matplotlib is installed)*

To get the optional PNG charts, install matplotlib:

```bash
pip install matplotlib
```

---

## Project layout

```
appAI2/
├── app.py                    # Streamlit dashboard (entry point)
├── Rationale.md              # Academic write-up (required deliverable)
├── README.md                 # This file
├── requirements.txt
├── src/
│   ├── config/settings.py    # All tunable parameters in one place
│   ├── agents/
│   │   ├── patient.py        # Patient agent: state machine + clinical risks
│   │   └── staff.py          # TriageNurse + Doctor agents
│   ├── model/
│   │   └── hospital_ed.py    # Mesa Model: arrivals, queues, beds, datacollector
│   └── utils/
│       └── metrics.py        # KPI computation
└── experiments/
    ├── run_experiments.py    # Batch sweeps
    └── results/              # CSV + optional PNG outputs
```

---

## Model in one paragraph

Each simulation step represents one minute of ED wall-clock time. Patients
arrive as a Poisson process with a configurable hourly rate. On arrival,
each patient receives an Emergency Severity Index (ESI 1–5) drawn from the
CDC NHAMCS empirical distribution and an associated lognormal treatment
time. They queue for a triage nurse, then for a treatment bed where they
are served by a doctor. While they wait, low-acuity patients may
**abandon** (LWBS) and high-acuity patients may **deteriorate** to a
worse ESI level. After treatment, patients whose acuity warrants
admission enter a **BOARDING** state — they retain their ED bed while
waiting for an inpatient ward bed, blocking the bed for any new patient.
Either the ESI priority policy or naive FIFO can be selected at runtime
to compare their impact on outcomes.

---

## Troubleshooting

| Symptom                                  | Fix                                                                 |
|------------------------------------------|----------------------------------------------------------------------|
| `ModuleNotFoundError: No module named 'src'` when running experiments | Run from the project root: `python -m experiments.run_experiments` |
| Streamlit complains about port in use    | `streamlit run app.py --server.port 8502`                            |
| Simulation feels slow when "playing"     | Increase **Animation speed** in the sidebar (sim minutes per refresh) |
| Different runs produce different results | Reuse the same **Random seed** value in the sidebar                  |

---

## Academic integrity

This is an individual project authored by the student named in the
submission. External material (Mesa, Streamlit, Plotly) is used under
its respective open-source licence and credited in `Rationale.md`.
Clinical parameters (ESI distribution, treatment time means) are taken
from publicly cited sources listed in the references section of the rationale.
