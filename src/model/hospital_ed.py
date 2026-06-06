"""
HospitalEDModel - the Mesa Model that orchestrates the simulation.

Time resolution: 1 step = 1 minute of wall-clock ED time.
"""

from __future__ import annotations

import heapq
import itertools
import random
from typing import List, Optional

import numpy as np
from mesa import Model
from mesa.time import RandomActivation
from mesa.datacollection import DataCollector

from src.agents.patient import Patient, PatientState
from src.agents.staff import Doctor, TriageNurse
from src.config.settings import (
    ADMISSION_PROBABILITY,
    ESI_DISTRIBUTION,
    TREATMENT_TIME_MEAN,
    ScenarioConfig,
)


class HospitalEDModel(Model):
    """Emergency Department simulation.

    Resources:
        - Triage nurses (perform ESI assessment)
        - Doctors (deliver treatment)
        - Beds (consumable capacity for treatment)
    Queues:
        - Triage queue (FIFO by arrival)
        - Treatment queue (priority by ESI if enabled, else FIFO)
    """

    def __init__(self, config: ScenarioConfig | None = None):
        super().__init__()
        self.config = config or ScenarioConfig()
        self.random = random.Random(self.config.seed)
        self._np_random = np.random.default_rng(self.config.seed)

        self.schedule = RandomActivation(self)
        self.minute: int = 0
        self._id_counter = itertools.count(1)

        # Queues
        self.triage_queue: List[Patient] = []
        self._treatment_heap: list = []   # (priority_key, seq, patient)
        self._treatment_seq = itertools.count()

        # Beds: 0 = free, 1 = occupied
        self.beds: list[bool] = [False] * self.config.num_beds

        # Staff
        self.nurses: List[TriageNurse] = []
        for _ in range(self.config.num_triage_nurses):
            nurse = TriageNurse(
                next(self._id_counter),
                self,
                triage_time=int(self.config.triage_time_mean),
            )
            self.nurses.append(nurse)
            self.schedule.add(nurse)

        self.doctors: List[Doctor] = []
        for _ in range(self.config.num_doctors):
            doc = Doctor(next(self._id_counter), self)
            self.doctors.append(doc)
            self.schedule.add(doc)

        # Aggregate counters
        self.total_arrivals: int = 0
        self.total_discharges: int = 0
        self.total_lwbs: int = 0
        self.total_deteriorations: int = 0
        self.total_boarders: int = 0
        self.discharged_patients: List[Patient] = []
        self.lwbs_patients: List[Patient] = []

        # Event log for the UI (rolling)
        self.events: list[dict] = []

        # Data collector
        self.datacollector = DataCollector(
            model_reporters={
                "minute": "minute",
                "triage_queue_len": lambda m: len(m.triage_queue),
                "treatment_queue_len": lambda m: len(m._treatment_heap),
                "beds_occupied": lambda m: sum(m.beds),
                "beds_total": lambda m: len(m.beds),
                "boarding_now": lambda m: sum(
                    1 for a in m.schedule.agents
                    if isinstance(a, Patient)
                    and a.state == PatientState.BOARDING
                ),
                "doctors_busy": lambda m: sum(
                    1 for d in m.doctors if d.state.value == "busy"
                ),
                "nurses_busy": lambda m: sum(
                    1 for n in m.nurses if n.state.value == "busy"
                ),
                "arrivals_cum": "total_arrivals",
                "discharges_cum": "total_discharges",
                "lwbs_cum": "total_lwbs",
                "deteriorations_cum": "total_deteriorations",
                "boarders_cum": "total_boarders",
                "wip": lambda m: sum(
                    1 for a in m.schedule.agents
                    if isinstance(a, Patient) and a.is_active
                ),
            }
        )

    # ==================================================================
    # Public scheduling API (called by staff agents)
    # ==================================================================
    def next_triage_patient(self) -> Patient | None:
        if not self.triage_queue:
            return None
        return self.triage_queue.pop(0)

    def enqueue_for_bed(self, patient: Patient) -> None:
        seq = next(self._treatment_seq)
        if self.config.use_esi_priority:
            priority_key = (patient.acuity, patient.arrival_minute)
        else:
            priority_key = (0, patient.arrival_minute)  # FIFO
        heapq.heappush(self._treatment_heap, (priority_key, seq, patient))

    def next_treatment_patient(self) -> Patient | None:
        while self._treatment_heap:
            _, _, patient = heapq.heappop(self._treatment_heap)
            if patient.state == PatientState.WAITING_BED:
                return patient
            # Skip patients that have left without being seen
        return None

    def acquire_bed(self) -> Optional[int]:
        for idx, occupied in enumerate(self.beds):
            if not occupied:
                self.beds[idx] = True
                return idx
        return None

    def release_bed(self, idx: int) -> None:
        self.beds[idx] = False

    # ==================================================================
    # Notifications (from agents)
    # ==================================================================
    def notify_discharge(self, patient: Patient) -> None:
        self.total_discharges += 1
        self.discharged_patients.append(patient)
        self._log_event(
            f"Patient {patient.unique_id} (ESI {patient.initial_acuity}) "
            f"discharged. LOS={patient.length_of_stay} min."
        )

    def notify_lwbs(self, patient: Patient) -> None:
        self.total_lwbs += 1
        self.lwbs_patients.append(patient)
        self._log_event(
            f"Patient {patient.unique_id} left without being seen "
            f"after {patient.total_wait} min."
        )

    def notify_deterioration(self, patient: Patient) -> None:
        self.total_deteriorations += 1
        self._log_event(
            f"Patient {patient.unique_id} deteriorated to ESI {patient.acuity}!"
        )

    def notify_boarding_start(self, patient: Patient) -> None:
        self.total_boarders += 1
        self._log_event(
            f"Patient {patient.unique_id} admitted - now BOARDING in ED bed "
            f"(est. {patient.boarding_time_required} min waiting for ward)."
        )

    # ==================================================================
    # Arrival generation
    # ==================================================================
    def _current_arrival_rate(self) -> float:
        """Per-minute Poisson rate, optionally scaled during surge window."""
        rate = self.config.arrival_rate_per_hour / 60.0
        if (
            self.config.surge_multiplier != 1.0
            and self.config.surge_start_minute
            <= self.minute
            < self.config.surge_end_minute
        ):
            rate *= self.config.surge_multiplier
        return rate

    def _sample_acuity(self) -> int:
        r = self.random.random()
        cum = 0.0
        for acuity, p in ESI_DISTRIBUTION.items():
            cum += p
            if r <= cum:
                return acuity
        return 5

    def _sample_treatment_time(self, acuity: int) -> int:
        mean = TREATMENT_TIME_MEAN[acuity]
        # Lognormal mimics observed treatment time distributions in EDs
        sigma = 0.4
        mu = np.log(mean) - sigma ** 2 / 2
        sample = self._np_random.lognormal(mu, sigma)
        return max(5, int(sample))

    def _sample_boarding_time(self) -> int:
        mean = self.config.boarding_delay_mean
        sigma = 0.6  # boarding times have a fat right tail
        mu = np.log(mean) - sigma ** 2 / 2
        sample = self._np_random.lognormal(mu, sigma)
        return max(5, int(sample))

    def _generate_arrivals(self) -> None:
        rate = self._current_arrival_rate()
        n_arrivals = self._np_random.poisson(rate)
        for _ in range(n_arrivals):
            acuity = self._sample_acuity()
            treatment_time = self._sample_treatment_time(acuity)
            # Decide admission now based on initial acuity; if boarding is
            # disabled in the scenario, no patient ever boards.
            if self.config.enable_boarding:
                admit_prob = ADMISSION_PROBABILITY[acuity]
                requires_admission = self.random.random() < admit_prob
            else:
                requires_admission = False
            boarding_time = (
                self._sample_boarding_time() if requires_admission else 0
            )
            patient = Patient(
                unique_id=next(self._id_counter),
                model=self,
                acuity=acuity,
                treatment_time=treatment_time,
                requires_admission=requires_admission,
                boarding_time_required=boarding_time,
            )
            self.schedule.add(patient)
            self.triage_queue.append(patient)
            self.total_arrivals += 1
            tail = " [will be admitted]" if requires_admission else ""
            self._log_event(
                f"Patient {patient.unique_id} arrived (ESI {acuity}, "
                f"est. treatment {treatment_time} min){tail}."
            )

    # ==================================================================
    # Main step
    # ==================================================================
    def step(self) -> None:
        self._generate_arrivals()
        self.schedule.step()
        self.datacollector.collect(self)
        self.minute += 1

    def run(self, minutes: int | None = None) -> None:
        target = minutes or self.config.duration_minutes
        for _ in range(target):
            self.step()

    # ==================================================================
    # Helpers
    # ==================================================================
    def _log_event(self, msg: str) -> None:
        self.events.append({"minute": self.minute, "message": msg})
        # Keep only the most recent 200 events to control memory
        if len(self.events) > 200:
            self.events = self.events[-200:]

    # ------------------------------------------------------------------
    def snapshot(self) -> dict:
        """Convenience snapshot used by the Streamlit UI for the live view."""
        boarding_now = sum(
            1 for a in self.schedule.agents
            if isinstance(a, Patient) and a.state == PatientState.BOARDING
        )
        return {
            "minute": self.minute,
            "triage_queue": len(self.triage_queue),
            "treatment_queue": len(self._treatment_heap),
            "beds_occupied": sum(self.beds),
            "beds_total": len(self.beds),
            "boarding_now": boarding_now,
            "doctors_busy": sum(
                1 for d in self.doctors if d.state.value == "busy"
            ),
            "nurses_busy": sum(
                1 for n in self.nurses if n.state.value == "busy"
            ),
            "arrivals": self.total_arrivals,
            "discharges": self.total_discharges,
            "lwbs": self.total_lwbs,
            "deteriorations": self.total_deteriorations,
            "boarders": self.total_boarders,
        }
