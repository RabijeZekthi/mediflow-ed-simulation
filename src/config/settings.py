"""
Configuration for the MediFlow ED Simulator.

All timings are expressed in simulation minutes. One simulation step = 1 minute.

The Emergency Severity Index (ESI) is a 5-level triage algorithm widely used
in US emergency departments (Gilboy et al., 2020):
    ESI 1 - Resuscitation (immediate, life-threatening)
    ESI 2 - Emergent      (high risk, severe pain/distress)
    ESI 3 - Urgent        (multiple resources required)
    ESI 4 - Less Urgent   (one resource required)
    ESI 5 - Non-Urgent    (no resources required)
"""

from dataclasses import dataclass, field


# ESI acuity distribution observed in a typical US ED
# Source: CDC NHAMCS 2019 Emergency Department Summary Tables
ESI_DISTRIBUTION = {
    1: 0.02,
    2: 0.18,
    3: 0.45,
    4: 0.27,
    5: 0.08,
}

# Mean treatment time (minutes) by ESI level
# Higher acuity = longer, more complex care
TREATMENT_TIME_MEAN = {
    1: 180,
    2: 120,
    3: 75,
    4: 40,
    5: 20,
}

# Maximum tolerable wait time (minutes) before clinical deterioration risk
# Aligns with national triage benchmarks (ACEP recommendations)
WAIT_TIME_TARGET = {
    1: 0,
    2: 10,
    3: 30,
    4: 60,
    5: 120,
}

# Probability per minute of acuity deterioration once wait exceeds target
DETERIORATION_PROB = {
    1: 0.05,
    2: 0.02,
    3: 0.005,
    4: 0.001,
    5: 0.0005,
}

# Probability per minute a waiting patient leaves without being seen (LWBS).
# Grows with wait time beyond ESI target. Patients also tolerate the first
# bit of waiting; we only roll once their excess wait exceeds GRACE.
# Calibrated so healthy EDs produce ~1-3% LWBS (per ACEP benchmarks).
LWBS_BASE_PROB = 0.00003
LWBS_GRACE_MINUTES = 30


# Probability a treated patient requires admission to an inpatient ward by ESI.
# Source: CDC NHAMCS 2019 - higher-acuity patients are far more likely to
# be admitted to the hospital after their ED stay.
ADMISSION_PROBABILITY = {
    1: 0.80,
    2: 0.55,
    3: 0.20,
    4: 0.05,
    5: 0.01,
}


# Published benchmark KPI ranges used for the model-validation panel.
# Sources cited in Rationale.md.
PUBLISHED_BENCHMARKS = {
    "median_los_discharged_min": (120, 200),   # CDC NHAMCS 2019
    "median_los_admitted_min": (240, 360),     # CDC NHAMCS 2019
    "median_wait_min": (15, 45),               # ACEP / CMS ED-1 benchmark
    "lwbs_rate_pct": (1.0, 3.0),               # Healthy ED range
    "bed_utilisation_pct": (65.0, 85.0),       # Healthy operating band
    "doctor_utilisation_pct": (60.0, 85.0),    # Sustainable workload
}


@dataclass
class ScenarioConfig:
    """Tunable parameters for a single simulation run."""

    # Simulation horizon (minutes)
    duration_minutes: int = 60 * 24  # one full day

    # Patient arrivals follow a Poisson process; lambda = arrivals per hour
    arrival_rate_per_hour: float = 8.0

    # Staffing
    num_triage_nurses: int = 2
    num_doctors: int = 4
    num_beds: int = 12

    # Triage assessment time per patient (minutes)
    triage_time_mean: float = 5.0

    # Whether to enforce ESI priority (vs. naive FIFO)
    use_esi_priority: bool = True

    # Inpatient boarding - the dominant real-world cause of ED overcrowding.
    # After treatment, a fraction of patients require admission and continue
    # to occupy the ED bed for `boarding_delay_mean` minutes while waiting
    # for an inpatient bed upstairs.
    enable_boarding: bool = True
    boarding_delay_mean: float = 90.0       # minutes, lognormal mean
    boarding_capacity_limit: int = 0        # 0 = unbounded inpatient capacity

    # Random seed
    seed: int = 42

    # Surge scenario: multiplier applied to arrival rate during surge window
    surge_multiplier: float = 1.0
    surge_start_minute: int = 0
    surge_end_minute: int = 0

    def label(self) -> str:
        boarding = "on" if self.enable_boarding else "off"
        return (
            f"arrivals={self.arrival_rate_per_hour}/h, "
            f"nurses={self.num_triage_nurses}, "
            f"doctors={self.num_doctors}, "
            f"beds={self.num_beds}, "
            f"policy={'ESI' if self.use_esi_priority else 'FIFO'}, "
            f"boarding={boarding}"
        )
