"""
MediFlow - Streamlit dashboard for the Hospital ED Simulator.

Run with:
    streamlit run app.py
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config.settings import ScenarioConfig
from src.model.hospital_ed import HospitalEDModel
from src.utils.metrics import (
    acuity_mix,
    summary_kpis,
    time_series,
    validation_report,
    wait_by_acuity,
)


# ======================================================================
# Page setup
# ======================================================================
st.set_page_config(
    page_title="MediFlow - Hospital ED Simulator",
    page_icon="🏥",
    layout="wide",
)

ACUITY_COLORS = {
    1: "#d62728",  # red - resuscitation
    2: "#ff7f0e",  # orange - emergent
    3: "#f1c40f",  # yellow - urgent
    4: "#2ca02c",  # green - less urgent
    5: "#1f77b4",  # blue - non-urgent
}


# ======================================================================
# Sidebar - scenario configuration
# ======================================================================
def render_sidebar() -> tuple[ScenarioConfig, dict]:
    st.sidebar.title("⚙️ Scenario")

    with st.sidebar.expander("Demand", expanded=True):
        arrival_rate = st.slider(
            "Patient arrivals per hour",
            min_value=1.0,
            max_value=30.0,
            value=8.0,
            step=0.5,
        )
        duration_hours = st.slider(
            "Simulation horizon (hours)",
            min_value=1,
            max_value=72,
            value=24,
        )

    with st.sidebar.expander("Staffing", expanded=True):
        n_nurses = st.slider("Triage nurses", 1, 8, 2)
        n_doctors = st.slider("Doctors", 1, 20, 4)
        n_beds = st.slider("Treatment beds", 2, 40, 12)

    with st.sidebar.expander("Policy"):
        use_priority = st.toggle(
            "Use ESI priority (vs. FIFO)",
            value=True,
            help="Priority queue based on Emergency Severity Index.",
        )
        triage_time = st.slider("Mean triage time (min)", 2, 15, 5)

    with st.sidebar.expander("Inpatient boarding", expanded=True):
        enable_boarding = st.toggle(
            "Enable boarding",
            value=True,
            help=(
                "After treatment, admitted patients continue to occupy "
                "an ED bed while waiting for an inpatient ward bed. "
                "This is the dominant cause of real-world ED overcrowding."
            ),
        )
        boarding_delay = st.slider(
            "Mean boarding delay (min)",
            min_value=15,
            max_value=300,
            value=90,
            step=15,
            disabled=not enable_boarding,
        )

    with st.sidebar.expander("Surge event"):
        surge_on = st.toggle("Enable surge", value=False)
        if surge_on:
            surge_mult = st.slider("Surge multiplier", 1.5, 6.0, 3.0, 0.5)
            surge_start_h = st.slider("Surge starts at hour", 0, duration_hours - 1, 4)
            surge_dur_h = st.slider("Surge duration (hours)", 1, 12, 2)
        else:
            surge_mult = 1.0
            surge_start_h = 0
            surge_dur_h = 0

    with st.sidebar.expander("Run controls"):
        seed = st.number_input("Random seed", value=42, step=1)
        speed = st.select_slider(
            "Animation speed (sim minutes / refresh)",
            options=[5, 15, 30, 60, 120, 240],
            value=30,
        )

    config = ScenarioConfig(
        duration_minutes=duration_hours * 60,
        arrival_rate_per_hour=arrival_rate,
        num_triage_nurses=n_nurses,
        num_doctors=n_doctors,
        num_beds=n_beds,
        triage_time_mean=triage_time,
        use_esi_priority=use_priority,
        enable_boarding=enable_boarding,
        boarding_delay_mean=float(boarding_delay),
        seed=int(seed),
        surge_multiplier=surge_mult,
        surge_start_minute=surge_start_h * 60,
        surge_end_minute=(surge_start_h + surge_dur_h) * 60,
    )
    ui = {"speed": speed}
    return config, ui


# ======================================================================
# Helpers
# ======================================================================
def kpi_row(model: HospitalEDModel) -> None:
    kpis = summary_kpis(model)
    cols = st.columns(6)
    cols[0].metric("Arrivals", int(kpis["arrivals"]))
    cols[1].metric("Discharges", int(kpis["discharges"]))
    cols[2].metric(
        "LWBS",
        int(kpis["lwbs"]),
        f"{kpis['lwbs_rate_pct']:.1f}% of arrivals",
        delta_color="inverse",
    )
    cols[3].metric(
        "Avg LOS (min)", f"{kpis['avg_length_of_stay_min']:.0f}"
    )
    cols[4].metric(
        "Avg wait (min)", f"{kpis['avg_total_wait_min']:.0f}"
    )
    cols[5].metric(
        "Deteriorations",
        int(kpis["deteriorations"]),
        delta_color="inverse",
    )

    cols = st.columns(5)
    cols[0].metric(
        "Bed utilisation", f"{kpis['bed_utilisation_pct']:.0f}%"
    )
    cols[1].metric(
        "Doctor utilisation", f"{kpis['doctor_utilisation_pct']:.0f}%"
    )
    cols[2].metric(
        "Triage utilisation", f"{kpis['nurse_utilisation_pct']:.0f}%"
    )
    cols[3].metric(
        "Admissions (boarders)",
        int(kpis["boarders"]),
        f"{kpis['admission_rate_pct']:.0f}% of discharges",
    )
    cols[4].metric(
        "Median wait (min)",
        f"{kpis['median_wait_min']:.0f}",
        help="ACEP / CMS ED-1 benchmark: 15-45 min in a healthy ED.",
    )


def _snapshot_for_comparison(
    model: HospitalEDModel, config: ScenarioConfig, label: str
) -> dict:
    """Capture a compact KPI snapshot the comparison panel can replay."""
    kpis = summary_kpis(model)
    return {
        "label": label,
        "scenario": config.label(),
        "minute": model.minute,
        "duration": config.duration_minutes,
        "kpis": kpis,
    }


_COMPARISON_KEY_METRICS = [
    ("arrivals", "Arrivals", 0),
    ("discharges", "Discharges", 0),
    ("lwbs", "LWBS", 0),
    ("lwbs_rate_pct", "LWBS rate (%)", 1),
    ("avg_total_wait_min", "Avg wait (min)", 0),
    ("median_wait_min", "Median wait (min)", 0),
    ("avg_length_of_stay_min", "Avg LOS (min)", 0),
    ("median_los_discharged_min", "Median LOS - discharged (min)", 0),
    ("median_los_admitted_min", "Median LOS - admitted (min)", 0),
    ("deteriorations", "Deteriorations", 0),
    ("boarders", "Admissions (boarders)", 0),
    ("bed_utilisation_pct", "Bed utilisation (%)", 0),
    ("doctor_utilisation_pct", "Doctor utilisation (%)", 0),
]


def scenario_comparison_panel(
    model: HospitalEDModel, config: ScenarioConfig
) -> None:
    """Save the current run as 'A' or 'B' and compare two saved scenarios."""
    st.subheader("⚖️ Scenario comparison (A vs B)")
    st.caption(
        "Run a scenario, save it as A, change sliders, run another, save "
        "as B. The table below quantifies the difference - perfect for "
        "before/after slides."
    )

    cols = st.columns([1, 1, 1, 3])
    if cols[0].button("💾 Save current as A", use_container_width=True):
        st.session_state.scenario_a = _snapshot_for_comparison(
            model, config, "A"
        )
    if cols[1].button("💾 Save current as B", use_container_width=True):
        st.session_state.scenario_b = _snapshot_for_comparison(
            model, config, "B"
        )
    if cols[2].button("🗑️ Clear saved", use_container_width=True):
        st.session_state.pop("scenario_a", None)
        st.session_state.pop("scenario_b", None)

    a = st.session_state.get("scenario_a")
    b = st.session_state.get("scenario_b")

    if not a and not b:
        st.info(
            "No saved scenarios yet. Run the simulation, then click "
            "**Save current as A**. Change sliders, rerun, **Save as B**, "
            "and a comparison table will appear here."
        )
        return

    if a:
        st.markdown(f"**Scenario A** — _{a['scenario']}_  ·  "
                    f"ran {a['minute']}/{a['duration']} min")
    if b:
        st.markdown(f"**Scenario B** — _{b['scenario']}_  ·  "
                    f"ran {b['minute']}/{b['duration']} min")

    if not (a and b):
        st.warning("Save both A and B to see the comparison table.")
        return

    rows = []
    for key, label, decimals in _COMPARISON_KEY_METRICS:
        va = a["kpis"].get(key, 0)
        vb = b["kpis"].get(key, 0)
        delta = vb - va
        pct = (delta / va * 100) if va not in (0, None) else None
        rows.append(
            {
                "Metric": label,
                "Scenario A": round(va, decimals) if decimals else int(va) if isinstance(va, (int, float)) else va,
                "Scenario B": round(vb, decimals) if decimals else int(vb) if isinstance(vb, (int, float)) else vb,
                "Δ (B − A)": round(delta, decimals) if decimals else int(delta) if isinstance(delta, (int, float)) else delta,
                "Δ %": f"{pct:+.1f}%" if pct is not None else "—",
            }
        )
    cmp_df = pd.DataFrame(rows)

    # KPIs where lower = better, so a negative Δ should be shown as good
    BAD_WHEN_UP = {
        "LWBS", "LWBS rate (%)", "Avg wait (min)", "Median wait (min)",
        "Avg LOS (min)", "Median LOS - discharged (min)",
        "Median LOS - admitted (min)", "Deteriorations",
    }

    def color_delta(row: pd.Series):
        try:
            delta_val = float(row["Δ (B − A)"])
        except (TypeError, ValueError):
            return [""] * len(row)
        if row["Metric"] in BAD_WHEN_UP:
            bad = delta_val > 0
        else:
            bad = delta_val < 0
        color = "background-color: #f8d7da;" if bad else "background-color: #d4edda;"
        styles = [""] * len(row)
        styles[row.index.get_loc("Δ (B − A)")] = color
        styles[row.index.get_loc("Δ %")] = color
        return styles

    st.dataframe(
        cmp_df.style.apply(color_delta, axis=1),
        use_container_width=True,
        hide_index=True,
    )

    # Quick visual: side-by-side bars of the headline KPIs
    headline = ["avg_total_wait_min", "lwbs_rate_pct", "deteriorations",
                "bed_utilisation_pct", "doctor_utilisation_pct"]
    headline_labels = ["Avg wait (min)", "LWBS %", "Deteriorations",
                       "Bed util %", "Doctor util %"]
    chart_df = pd.DataFrame({
        "Metric": headline_labels * 2,
        "Scenario": ["A"] * len(headline) + ["B"] * len(headline),
        "Value": [a["kpis"].get(k, 0) for k in headline]
                 + [b["kpis"].get(k, 0) for k in headline],
    })
    fig = px.bar(
        chart_df,
        x="Metric",
        y="Value",
        color="Scenario",
        barmode="group",
        title="Headline KPIs - A vs B",
    )
    st.plotly_chart(fig, use_container_width=True)


def validation_panel(model: HospitalEDModel) -> None:
    """Compare model KPIs against published real-world benchmark ranges."""
    st.subheader("🔬 Model validation vs published benchmarks")
    st.caption(
        "Compares the simulator's output to published healthy/operational "
        "ranges from CDC NHAMCS 2019, ACEP, and CMS ED-1. A scenario "
        "intentionally pushed into crisis (high arrivals, low staffing) "
        "should show many metrics out of range - that is the point."
    )
    df = validation_report(model)

    def color_verdict(val: str) -> str:
        if val in ("within range", "better than range"):
            return "background-color: #d4edda; color: #155724;"
        if val == "borderline":
            return "background-color: #fff3cd; color: #856404;"
        if val.startswith("out of range"):
            return "background-color: #f8d7da; color: #721c24;"
        return ""

    display = df.copy()
    display["published range"] = display.apply(
        lambda r: f"{r['published_low']} - {r['published_high']}", axis=1
    )
    display = display[["metric", "model_value", "published range", "verdict"]]
    display.columns = ["KPI", "Model value", "Published range", "Verdict"]
    st.dataframe(
        display.style.applymap(color_verdict, subset=["Verdict"]),
        use_container_width=True,
        hide_index=True,
    )


def live_state_panel(model: HospitalEDModel) -> None:
    snap = model.snapshot()
    hours = snap["minute"] // 60
    minutes = snap["minute"] % 60

    col_a, col_b = st.columns([2, 3])

    with col_a:
        st.subheader("🕐 Current state")
        st.markdown(
            f"**Sim time:** day +{snap['minute'] // 1440}, "
            f"{hours % 24:02d}:{minutes:02d}"
        )

        # Bed occupancy grid - distinguish treating vs boarding
        # Build {bed_id: 'treating' | 'boarding' | 'free'}
        from src.agents.patient import PatientState as _PS
        boarding_beds = {
            a.bed_id for a in model.schedule.agents
            if hasattr(a, "state") and getattr(a, "state", None) == _PS.BOARDING
            and getattr(a, "bed_id", None) is not None
        }
        n = len(model.beds)
        bed_status = []
        for i, occ in enumerate(model.beds):
            if not occ:
                status = "Free"
            elif i in boarding_beds:
                status = "Boarding"
            else:
                status = "Treating"
            bed_status.append({"bed": i + 1, "status": status})
        bed_df = pd.DataFrame(bed_status)
        cols_per_row = min(6, n)
        rows = (n + cols_per_row - 1) // cols_per_row
        color_map = {"Free": "#2ca02c", "Treating": "#d62728", "Boarding": "#9467bd"}
        fig = go.Figure()
        for idx, row in bed_df.iterrows():
            r = idx // cols_per_row
            c = idx % cols_per_row
            fig.add_trace(
                go.Scatter(
                    x=[c],
                    y=[rows - r],
                    mode="markers+text",
                    marker=dict(
                        size=46,
                        color=color_map[row["status"]],
                        line=dict(width=2, color="#222"),
                        symbol="square",
                    ),
                    text=[str(row["bed"])],
                    textposition="middle center",
                    textfont=dict(color="white", size=14),
                    hovertext=[f"Bed {row['bed']} - {row['status']}"],
                    hoverinfo="text",
                    showlegend=False,
                )
            )
        fig.update_layout(
            title="Bed map  (🟩 free  🟥 treating  🟪 boarding/blocked)",
            xaxis=dict(visible=False, range=[-1, cols_per_row]),
            yaxis=dict(visible=False, range=[0, rows + 1]),
            height=200 + 60 * rows,
            margin=dict(l=10, r=10, t=40, b=10),
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig, use_container_width=True)

    with col_b:
        st.subheader("👥 Queue composition")
        # Show patients in triage queue by acuity
        triage_acuity = pd.Series(
            [p.acuity for p in model.triage_queue], dtype=int
        ).value_counts().sort_index()
        treatment_acuity = pd.Series(
            [p.acuity for _, _, p in model._treatment_heap], dtype=int
        ).value_counts().sort_index()

        rows = []
        for a in [1, 2, 3, 4, 5]:
            rows.append(
                {
                    "ESI": f"ESI {a}",
                    "Triage queue": int(triage_acuity.get(a, 0)),
                    "Treatment queue": int(treatment_acuity.get(a, 0)),
                }
            )
        qdf = pd.DataFrame(rows).set_index("ESI")
        st.bar_chart(qdf, height=260, color=["#1f77b4", "#ff7f0e"])

        boarding_now = snap.get("boarding_now", 0)
        st.caption(
            f"Triage queue: **{snap['triage_queue']}** • "
            f"Treatment queue: **{snap['treatment_queue']}** • "
            f"Beds {snap['beds_occupied']}/{snap['beds_total']} occupied "
            f"(**{boarding_now}** boarding) • "
            f"Doctors busy {snap['doctors_busy']}/{len(model.doctors)} • "
            f"Triage nurses busy {snap['nurses_busy']}/{len(model.nurses)}"
        )


def time_series_panel(model: HospitalEDModel) -> None:
    ts = time_series(model)
    if ts.empty:
        return
    st.subheader("📈 Time series")
    tab1, tab2, tab3 = st.tabs(["Queues", "Resources", "Cumulative"])

    with tab1:
        fig = px.line(
            ts,
            x="minute",
            y=["triage_queue_len", "treatment_queue_len", "wip"],
            labels={"value": "Patients", "minute": "Sim minute", "variable": "Series"},
            title="Queue length over time",
        )
        st.plotly_chart(fig, use_container_width=True)

    with tab2:
        cols_to_show = ["beds_occupied", "doctors_busy", "nurses_busy"]
        if "boarding_now" in ts.columns:
            cols_to_show.append("boarding_now")
        fig = px.line(
            ts,
            x="minute",
            y=cols_to_show,
            labels={"value": "Count", "minute": "Sim minute", "variable": "Resource"},
            title="Resource utilisation over time (incl. beds blocked by boarders)",
        )
        st.plotly_chart(fig, use_container_width=True)

    with tab3:
        fig = px.line(
            ts,
            x="minute",
            y=["arrivals_cum", "discharges_cum", "lwbs_cum", "deteriorations_cum"],
            labels={"value": "Cumulative count", "minute": "Sim minute", "variable": "Event"},
            title="Cumulative events over time",
        )
        st.plotly_chart(fig, use_container_width=True)


def outcomes_panel(model: HospitalEDModel) -> None:
    st.subheader("🩺 Patient outcomes")
    col1, col2 = st.columns(2)
    with col1:
        df = wait_by_acuity(model)
        if not df.empty:
            fig = px.bar(
                df,
                x="acuity",
                y="avg_wait_min",
                color="acuity",
                color_discrete_map={k: v for k, v in ACUITY_COLORS.items()},
                title="Average total wait by initial ESI (discharged patients)",
                labels={"acuity": "ESI", "avg_wait_min": "Avg wait (min)"},
            )
            fig.update_xaxes(type="category")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No discharged patients yet.")
    with col2:
        mix = acuity_mix(model)
        if not mix.empty:
            fig = px.pie(
                mix,
                names="acuity",
                values="count",
                color="acuity",
                color_discrete_map={k: v for k, v in ACUITY_COLORS.items()},
                title="Acuity mix (all arrivals)",
            )
            st.plotly_chart(fig, use_container_width=True)


def event_log_panel(model: HospitalEDModel) -> None:
    with st.expander("📋 Event log (latest 50)", expanded=False):
        if not model.events:
            st.write("No events yet.")
            return
        recent = list(reversed(model.events[-50:]))
        for ev in recent:
            st.text(f"[t={ev['minute']:>5}] {ev['message']}")


# ======================================================================
# Simulation runner driven by Streamlit session state
# ======================================================================
def get_or_create_model(config: ScenarioConfig) -> HospitalEDModel:
    sig = (
        config.arrival_rate_per_hour,
        config.num_triage_nurses,
        config.num_doctors,
        config.num_beds,
        config.triage_time_mean,
        config.use_esi_priority,
        config.enable_boarding,
        config.boarding_delay_mean,
        config.seed,
        config.surge_multiplier,
        config.surge_start_minute,
        config.surge_end_minute,
        config.duration_minutes,
    )
    if (
        "model" not in st.session_state
        or st.session_state.get("config_sig") != sig
    ):
        st.session_state.model = HospitalEDModel(config)
        st.session_state.config_sig = sig
        st.session_state.running = False
    return st.session_state.model


def run_controls(config: ScenarioConfig, speed: int) -> None:
    cols = st.columns([1, 1, 1, 1, 4])
    if cols[0].button("▶️ Play", use_container_width=True):
        st.session_state.running = True
    if cols[1].button("⏸ Pause", use_container_width=True):
        st.session_state.running = False
    if cols[2].button("⏭ Step", use_container_width=True):
        model = st.session_state.model
        for _ in range(speed):
            if model.minute >= config.duration_minutes:
                break
            model.step()
    if cols[3].button("🔄 Reset", use_container_width=True):
        st.session_state.model = HospitalEDModel(config)
        st.session_state.running = False
        st.rerun()
    cols[4].progress(
        min(1.0, st.session_state.model.minute / config.duration_minutes),
        text=(
            f"Progress: {st.session_state.model.minute} / "
            f"{config.duration_minutes} sim minutes"
        ),
    )


# ======================================================================
# Main
# ======================================================================
def main() -> None:
    config, ui = render_sidebar()
    model = get_or_create_model(config)

    st.title("🏥 MediFlow")
    st.caption(
        "Agent-Based Simulation of Emergency Department Patient Flow "
        "and Resource Allocation"
    )
    st.markdown(f"**Scenario:** _{config.label()}_")

    run_controls(config, ui["speed"])

    if st.session_state.get("running"):
        speed = ui["speed"]
        if model.minute < config.duration_minutes:
            for _ in range(speed):
                model.step()
                if model.minute >= config.duration_minutes:
                    st.session_state.running = False
                    break
        else:
            st.session_state.running = False

    # Status banner
    if model.minute >= config.duration_minutes:
        hours = config.duration_minutes // 60
        st.success(
            f"✅ **Simulation complete.** "
            f"Simulated {hours} hours of ED activity "
            f"({model.total_arrivals} arrivals, "
            f"{model.total_discharges} discharged, "
            f"{model.total_lwbs} left without being seen). "
            f"Press 🔄 Reset to run a new scenario."
        )
    elif st.session_state.get("running"):
        st.info(
            f"▶️ **Running…** sim minute "
            f"{model.minute} / {config.duration_minutes}"
        )
    elif model.minute > 0:
        st.warning(
            f"⏸ **Paused** at sim minute "
            f"{model.minute} / {config.duration_minutes}. "
            f"Press ▶️ Play to continue."
        )

    kpi_row(model)
    st.divider()
    live_state_panel(model)
    st.divider()
    time_series_panel(model)
    st.divider()
    outcomes_panel(model)
    st.divider()
    validation_panel(model)
    st.divider()
    scenario_comparison_panel(model, config)
    st.divider()
    event_log_panel(model)

    # Auto-refresh while playing
    if st.session_state.get("running"):
        time.sleep(0.05)
        st.rerun()

    st.divider()
    with st.expander("ℹ️ About this simulator"):
        about_path = Path("Rationale.md")
        if about_path.exists():
            st.markdown(about_path.read_text(encoding="utf-8"))
        else:
            st.markdown(
                "Open `Rationale.md` for the academic rationale, model design, "
                "and references."
            )


if __name__ == "__main__":
    main()
