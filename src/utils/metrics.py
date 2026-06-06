"""KPI computation helpers used by the dashboard and the experiment runner."""

from __future__ import annotations

from statistics import mean, median
from typing import Dict, List

import pandas as pd

from src.agents.patient import Patient
from src.config.settings import PUBLISHED_BENCHMARKS
from src.model.hospital_ed import HospitalEDModel


_PATIENT_COLUMNS = [
    "patient_id",
    "initial_acuity",
    "current_acuity",
    "state",
    "arrival_minute",
    "discharge_minute",
    "wait_for_triage",
    "wait_for_bed",
    "total_wait",
    "length_of_stay",
    "deteriorations",
    "treatment_required",
    "requires_admission",
    "boarding_required",
]


def patient_records(model: HospitalEDModel) -> pd.DataFrame:
    """Flatten every patient (active, discharged, LWBS) into a DataFrame."""
    rows = []
    for agent in model.schedule.agents:
        if not isinstance(agent, Patient):
            continue
        rows.append(
            {
                "patient_id": agent.unique_id,
                "initial_acuity": agent.initial_acuity,
                "current_acuity": agent.acuity,
                "state": agent.state.value,
                "arrival_minute": agent.arrival_minute,
                "discharge_minute": agent.discharge_minute,
                "wait_for_triage": agent.wait_for_triage,
                "wait_for_bed": agent.wait_for_bed,
                "total_wait": agent.total_wait,
                "length_of_stay": agent.length_of_stay,
                "deteriorations": agent.deterioration_events,
                "treatment_required": agent.treatment_time_required,
                "requires_admission": agent.requires_admission,
                "boarding_required": agent.boarding_time_required,
            }
        )
    if not rows:
        return pd.DataFrame(columns=_PATIENT_COLUMNS)
    return pd.DataFrame(rows)


def summary_kpis(model: HospitalEDModel) -> Dict[str, float]:
    """Compute the core KPIs hospital operations teams care about."""
    df = patient_records(model)
    discharged = df[df["state"] == "discharged"]
    lwbs = df[df["state"] == "left_without_being_seen"]

    los = discharged["length_of_stay"].dropna()
    wait = discharged["total_wait"].dropna()

    discharged_admitted = discharged[discharged["requires_admission"] == True]
    discharged_only = discharged[discharged["requires_admission"] == False]

    kpis: Dict[str, float] = {
        "arrivals": int(model.total_arrivals),
        "discharges": int(model.total_discharges),
        "lwbs": int(model.total_lwbs),
        "deteriorations": int(model.total_deteriorations),
        "boarders": int(model.total_boarders),
        "lwbs_rate_pct": (
            100 * model.total_lwbs / model.total_arrivals
            if model.total_arrivals
            else 0.0
        ),
        "admission_rate_pct": (
            100 * model.total_boarders / max(1, model.total_discharges)
        ),
        "avg_length_of_stay_min": float(los.mean()) if not los.empty else 0.0,
        "median_length_of_stay_min": (
            float(los.median()) if not los.empty else 0.0
        ),
        "median_los_discharged_min": (
            float(discharged_only["length_of_stay"].median())
            if not discharged_only.empty else 0.0
        ),
        "median_los_admitted_min": (
            float(discharged_admitted["length_of_stay"].median())
            if not discharged_admitted.empty else 0.0
        ),
        "avg_total_wait_min": float(wait.mean()) if not wait.empty else 0.0,
        "median_wait_min": float(wait.median()) if not wait.empty else 0.0,
        "p90_total_wait_min": (
            float(wait.quantile(0.90)) if not wait.empty else 0.0
        ),
        "doctor_utilisation_pct": _utilisation(
            [d.busy_minutes for d in model.doctors], model.minute
        ),
        "nurse_utilisation_pct": _utilisation(
            [n.busy_minutes for n in model.nurses], model.minute
        ),
        "bed_utilisation_pct": _bed_utilisation(model),
    }
    return kpis


# Metrics where being below the band is *good news* (not a failure).
_LOWER_IS_BETTER = {"lwbs_rate_pct"}


def validation_report(model: HospitalEDModel) -> pd.DataFrame:
    """Compare key model KPIs to published real-world benchmark ranges.

    Verdicts:
        'within range'       - in the healthy/published band
        'borderline'         - within 20% of the band's width
        'out of range (low)' - notably below (good for lwbs, bad for utilisation)
        'out of range (high)'- notably above (usually bad)
        'no data yet'        - no patients have completed treatment yet

    This makes the model's validity defensible during the project Q&A.
    """
    kpis = summary_kpis(model)
    rows = []
    no_completions = (
        kpis.get("discharges", 0) == 0 and kpis.get("lwbs", 0) == 0
    )
    for metric, (lo, hi) in PUBLISHED_BENCHMARKS.items():
        value = kpis.get(metric)
        if value is None or (no_completions and value == 0):
            verdict = "no data yet"
        elif lo <= value <= hi:
            verdict = "within range"
        else:
            tol = 0.20 * (hi - lo)
            if (lo - tol) <= value < lo:
                verdict = "borderline"
            elif hi < value <= (hi + tol):
                verdict = "borderline"
            elif value < lo:
                if metric in _LOWER_IS_BETTER:
                    verdict = "better than range"
                else:
                    verdict = "out of range (low)"
            else:  # value > hi
                verdict = "out of range (high)"
        rows.append(
            {
                "metric": metric,
                "model_value": round(value, 1) if value is not None else None,
                "published_low": lo,
                "published_high": hi,
                "verdict": verdict,
            }
        )
    return pd.DataFrame(rows)


def wait_by_acuity(model: HospitalEDModel) -> pd.DataFrame:
    """Average wait time grouped by initial ESI level."""
    df = patient_records(model)
    discharged = df[df["state"] == "discharged"]
    if discharged.empty:
        return pd.DataFrame(columns=["acuity", "avg_wait_min", "n_patients"])
    out = (
        discharged.groupby("initial_acuity")["total_wait"]
        .agg(["mean", "count"])
        .reset_index()
        .rename(
            columns={
                "initial_acuity": "acuity",
                "mean": "avg_wait_min",
                "count": "n_patients",
            }
        )
    )
    out["acuity"] = out["acuity"].astype(int)
    return out.sort_values("acuity")


def acuity_mix(model: HospitalEDModel) -> pd.DataFrame:
    """Distribution of patients by initial ESI level."""
    df = patient_records(model)
    if df.empty:
        return pd.DataFrame(columns=["acuity", "count"])
    out = (
        df.groupby("initial_acuity")
        .size()
        .reset_index(name="count")
        .rename(columns={"initial_acuity": "acuity"})
    )
    out["acuity"] = out["acuity"].astype(int)
    return out.sort_values("acuity")


def time_series(model: HospitalEDModel) -> pd.DataFrame:
    """Mesa DataCollector output as a tidy DataFrame."""
    df = model.datacollector.get_model_vars_dataframe().reset_index(drop=True)
    if "minute" not in df.columns:
        df["minute"] = df.index
    return df


# ----------------------------------------------------------------------
def _utilisation(busy_minutes: List[int], total_minutes: int) -> float:
    if not busy_minutes or total_minutes == 0:
        return 0.0
    return 100 * sum(busy_minutes) / (len(busy_minutes) * total_minutes)


def _bed_utilisation(model: HospitalEDModel) -> float:
    ts = time_series(model)
    if ts.empty or "beds_occupied" not in ts.columns:
        return 0.0
    return 100 * ts["beds_occupied"].mean() / max(1, len(model.beds))
