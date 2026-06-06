"""
Batch experiment runner for the MediFlow ED Simulator.

Generates the dataset and plots used in the Critical Analysis section
of the project rationale. Two sweeps are performed:

    1. Demand sensitivity   - vary arrival rate while staffing is fixed
    2. Staffing sensitivity - vary doctors/beds at a high arrival rate
    3. Policy comparison    - ESI priority vs. FIFO across arrival rates
    4. Surge response       - mass-casualty incident with and without surge staffing

Outputs:
    experiments/results/summary.csv
    experiments/results/*.png (charts)
"""

from __future__ import annotations

import argparse
import sys
from itertools import product
from pathlib import Path

import pandas as pd

# Allow running directly without `pip install -e .`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config.settings import ScenarioConfig                  # noqa: E402
from src.model.hospital_ed import HospitalEDModel               # noqa: E402
from src.utils.metrics import summary_kpis                       # noqa: E402


RESULTS_DIR = Path(__file__).resolve().parent / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)


# ----------------------------------------------------------------------
def run_one(label: str, config: ScenarioConfig) -> dict:
    model = HospitalEDModel(config)
    model.run()
    kpis = summary_kpis(model)
    return {
        "scenario": label,
        "arrival_rate_per_hour": config.arrival_rate_per_hour,
        "num_doctors": config.num_doctors,
        "num_beds": config.num_beds,
        "num_nurses": config.num_triage_nurses,
        "policy": "ESI" if config.use_esi_priority else "FIFO",
        "enable_boarding": config.enable_boarding,
        "boarding_delay_mean": config.boarding_delay_mean,
        "surge_multiplier": config.surge_multiplier,
        **kpis,
    }


# ----------------------------------------------------------------------
def sweep_demand(replications: int = 3) -> pd.DataFrame:
    rows = []
    for rate in [4, 6, 8, 10, 12, 14, 16]:
        for rep in range(replications):
            cfg = ScenarioConfig(
                arrival_rate_per_hour=rate,
                seed=42 + rep,
            )
            rows.append(run_one(f"demand_{rate}_rep{rep}", cfg))
    return pd.DataFrame(rows)


def sweep_staffing(replications: int = 3) -> pd.DataFrame:
    rows = []
    for n_doctors, n_beds in product([3, 4, 5, 6, 8], [8, 12, 16, 20]):
        for rep in range(replications):
            cfg = ScenarioConfig(
                arrival_rate_per_hour=12,
                num_doctors=n_doctors,
                num_beds=n_beds,
                seed=42 + rep,
            )
            rows.append(
                run_one(f"staff_d{n_doctors}_b{n_beds}_rep{rep}", cfg)
            )
    return pd.DataFrame(rows)


def sweep_policy(replications: int = 3) -> pd.DataFrame:
    rows = []
    for rate in [6, 10, 14]:
        for policy in (True, False):
            for rep in range(replications):
                cfg = ScenarioConfig(
                    arrival_rate_per_hour=rate,
                    use_esi_priority=policy,
                    seed=42 + rep,
                )
                rows.append(
                    run_one(
                        f"policy_{'ESI' if policy else 'FIFO'}_rate{rate}_rep{rep}",
                        cfg,
                    )
                )
    return pd.DataFrame(rows)


def sweep_boarding(replications: int = 3) -> pd.DataFrame:
    """Quantify the impact of inpatient boarding on ED performance.

    Compares boarding-off (idealised) vs boarding-on at three delay levels.
    Demonstrates that boarding is the dominant cause of ED throughput
    collapse, even when staffing is held constant.
    """
    rows = []
    for label_suffix, enable, delay in [
        ("no_boarding", False, 0),
        ("boarding_60min", True, 60),
        ("boarding_120min", True, 120),
        ("boarding_240min", True, 240),
    ]:
        for rep in range(replications):
            cfg = ScenarioConfig(
                arrival_rate_per_hour=10,
                enable_boarding=enable,
                boarding_delay_mean=float(delay) if delay else 0.0,
                seed=42 + rep,
            )
            rows.append(run_one(f"board_{label_suffix}_rep{rep}", cfg))
    return pd.DataFrame(rows)


def sweep_surge() -> pd.DataFrame:
    rows = []
    for label, doctors, beds in [
        ("baseline_staff", 4, 12),
        ("surge_staffed", 8, 20),
    ]:
        cfg = ScenarioConfig(
            arrival_rate_per_hour=6,
            num_doctors=doctors,
            num_beds=beds,
            surge_multiplier=4.0,
            surge_start_minute=4 * 60,
            surge_end_minute=6 * 60,
        )
        rows.append(run_one(label, cfg))
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------
def maybe_plot(summary: pd.DataFrame) -> None:
    """Render PNG charts if matplotlib is available."""
    try:
        import matplotlib.pyplot as plt
    except ModuleNotFoundError:
        print("matplotlib not installed - skipping PNG plots.")
        return

    demand = summary[summary["scenario"].str.startswith("demand_")]
    if not demand.empty:
        agg = (
            demand.groupby("arrival_rate_per_hour")[
                ["avg_total_wait_min", "lwbs_rate_pct", "bed_utilisation_pct"]
            ]
            .mean()
            .reset_index()
        )
        fig, ax1 = plt.subplots(figsize=(7, 4))
        ax2 = ax1.twinx()
        ax1.plot(
            agg["arrival_rate_per_hour"],
            agg["avg_total_wait_min"],
            marker="o",
            label="Avg wait (min)",
            color="tab:blue",
        )
        ax2.plot(
            agg["arrival_rate_per_hour"],
            agg["lwbs_rate_pct"],
            marker="s",
            label="LWBS rate (%)",
            color="tab:red",
        )
        ax1.set_xlabel("Arrival rate (patients / hour)")
        ax1.set_ylabel("Avg wait (min)", color="tab:blue")
        ax2.set_ylabel("LWBS rate (%)", color="tab:red")
        ax1.set_title("Demand sensitivity")
        fig.tight_layout()
        fig.savefig(RESULTS_DIR / "demand_sensitivity.png", dpi=140)
        plt.close(fig)

    board = summary[summary["scenario"].str.startswith("board_")]
    if not board.empty:
        agg = (
            board.groupby("boarding_delay_mean")[
                ["avg_total_wait_min", "lwbs_rate_pct", "bed_utilisation_pct"]
            ]
            .mean()
            .reset_index()
        )
        fig, ax1 = plt.subplots(figsize=(7, 4))
        ax2 = ax1.twinx()
        ax1.plot(agg["boarding_delay_mean"], agg["avg_total_wait_min"],
                 marker="o", color="tab:blue", label="Avg wait (min)")
        ax2.plot(agg["boarding_delay_mean"], agg["lwbs_rate_pct"],
                 marker="s", color="tab:red", label="LWBS rate (%)")
        ax1.set_xlabel("Mean boarding delay (min, 0 = boarding off)")
        ax1.set_ylabel("Avg wait (min)", color="tab:blue")
        ax2.set_ylabel("LWBS rate (%)", color="tab:red")
        ax1.set_title("Boarding sensitivity (inpatient-flow impact on ED)")
        fig.tight_layout()
        fig.savefig(RESULTS_DIR / "boarding_sensitivity.png", dpi=140)
        plt.close(fig)

    policy = summary[summary["scenario"].str.startswith("policy_")]
    if not policy.empty:
        agg = (
            policy.groupby(["arrival_rate_per_hour", "policy"])[
                "avg_total_wait_min"
            ]
            .mean()
            .reset_index()
        )
        fig, ax = plt.subplots(figsize=(7, 4))
        for policy_name, group in agg.groupby("policy"):
            ax.plot(
                group["arrival_rate_per_hour"],
                group["avg_total_wait_min"],
                marker="o",
                label=policy_name,
            )
        ax.set_xlabel("Arrival rate (patients / hour)")
        ax.set_ylabel("Avg wait (min)")
        ax.set_title("Triage policy comparison")
        ax.legend(title="Policy")
        fig.tight_layout()
        fig.savefig(RESULTS_DIR / "policy_comparison.png", dpi=140)
        plt.close(fig)


# ----------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Run MediFlow experiments")
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Run with 1 replication instead of 3 (faster smoke test).",
    )
    args = parser.parse_args()
    reps = 1 if args.quick else 3

    print("Running demand sweep...")
    demand = sweep_demand(reps)
    print("Running staffing sweep...")
    staffing = sweep_staffing(reps)
    print("Running policy sweep...")
    policy = sweep_policy(reps)
    print("Running boarding sweep...")
    boarding = sweep_boarding(reps)
    print("Running surge sweep...")
    surge = sweep_surge()

    summary = pd.concat(
        [demand, staffing, policy, boarding, surge], ignore_index=True
    )
    summary_path = RESULTS_DIR / "summary.csv"
    summary.to_csv(summary_path, index=False)
    print(f"Wrote {len(summary)} rows to {summary_path}")

    maybe_plot(summary)
    print("Done.")


if __name__ == "__main__":
    main()
