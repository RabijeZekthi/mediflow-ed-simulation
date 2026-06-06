"""
Patient agent.

A patient moves through a finite-state lifecycle within the ED. Each step
(one simulation minute) it updates its own clock and may deteriorate or
abandon the queue if it has been waiting too long for its acuity level.

Lifecycle:
    WAITING_TRIAGE -> IN_TRIAGE -> WAITING_BED -> IN_TREATMENT -> [BOARDING] -> DISCHARGED
                                                                  (if admitted)
"""

from __future__ import annotations

from enum import Enum

from mesa import Agent

from src.config.settings import (
    DETERIORATION_PROB,
    LWBS_BASE_PROB,
    LWBS_GRACE_MINUTES,
    WAIT_TIME_TARGET,
)


class PatientState(str, Enum):
    WAITING_TRIAGE = "waiting_triage"
    IN_TRIAGE = "in_triage"
    WAITING_BED = "waiting_bed"
    IN_TREATMENT = "in_treatment"
    BOARDING = "boarding"
    DISCHARGED = "discharged"
    LWBS = "left_without_being_seen"


class Patient(Agent):
    """An ED patient with an Emergency Severity Index (ESI) acuity level."""

    def __init__(
        self,
        unique_id: int,
        model,
        acuity: int,
        treatment_time: int,
        requires_admission: bool = False,
        boarding_time_required: int = 0,
    ):
        super().__init__(unique_id, model)
        self.acuity: int = acuity                  # 1 (most urgent) .. 5
        self.initial_acuity: int = acuity
        self.treatment_time_required: int = treatment_time
        self.treatment_time_elapsed: int = 0

        self.requires_admission: bool = requires_admission
        self.boarding_time_required: int = boarding_time_required
        self.boarding_time_elapsed: int = 0

        self.state: PatientState = PatientState.WAITING_TRIAGE
        self.arrival_minute: int = model.minute
        self.triage_start_minute: int | None = None
        self.treatment_start_minute: int | None = None
        self.boarding_start_minute: int | None = None
        self.discharge_minute: int | None = None

        # Bed assigned at treatment start; retained through BOARDING.
        self.bed_id: int | None = None

        # Aggregate wait counters
        self.wait_for_triage: int = 0
        self.wait_for_bed: int = 0
        self.deterioration_events: int = 0

    # ------------------------------------------------------------------
    # Derived properties
    # ------------------------------------------------------------------
    @property
    def total_wait(self) -> int:
        return self.wait_for_triage + self.wait_for_bed

    @property
    def length_of_stay(self) -> int | None:
        if self.discharge_minute is None:
            return None
        return self.discharge_minute - self.arrival_minute

    @property
    def is_active(self) -> bool:
        return self.state not in (PatientState.DISCHARGED, PatientState.LWBS)

    # ------------------------------------------------------------------
    # Agent step
    # ------------------------------------------------------------------
    def step(self) -> None:
        """Update internal clocks and check for deterioration / LWBS."""
        if self.state == PatientState.WAITING_TRIAGE:
            self.wait_for_triage += 1
            self._check_deterioration()
            self._check_lwbs()
        elif self.state == PatientState.WAITING_BED:
            self.wait_for_bed += 1
            self._check_deterioration()
            self._check_lwbs()
        elif self.state == PatientState.IN_TREATMENT:
            self.treatment_time_elapsed += 1
            if self.treatment_time_elapsed >= self.treatment_time_required:
                if self.requires_admission:
                    self._start_boarding()
                else:
                    self._discharge()
        elif self.state == PatientState.BOARDING:
            self.boarding_time_elapsed += 1
            if self.boarding_time_elapsed >= self.boarding_time_required:
                self._discharge()

    # ------------------------------------------------------------------
    # State transitions (called by other agents / model)
    # ------------------------------------------------------------------
    def begin_triage(self) -> None:
        self.state = PatientState.IN_TRIAGE
        self.triage_start_minute = self.model.minute

    def finish_triage(self, reassessed_acuity: int) -> None:
        self.acuity = reassessed_acuity
        self.state = PatientState.WAITING_BED

    def begin_treatment(self, bed_id: int) -> None:
        self.state = PatientState.IN_TREATMENT
        self.treatment_start_minute = self.model.minute
        self.bed_id = bed_id

    def _start_boarding(self) -> None:
        self.state = PatientState.BOARDING
        self.boarding_start_minute = self.model.minute
        self.model.notify_boarding_start(self)

    def _discharge(self) -> None:
        self.state = PatientState.DISCHARGED
        self.discharge_minute = self.model.minute
        if self.bed_id is not None:
            self.model.release_bed(self.bed_id)
            self.bed_id = None
        self.model.notify_discharge(self)

    # ------------------------------------------------------------------
    # Clinical risk events
    # ------------------------------------------------------------------
    def _check_deterioration(self) -> None:
        """Higher-acuity patients may worsen while waiting beyond target."""
        target = WAIT_TIME_TARGET[self.acuity]
        if self.total_wait <= target:
            return
        prob = DETERIORATION_PROB[self.acuity]
        if self.model.random.random() < prob and self.acuity > 1:
            self.acuity -= 1
            self.deterioration_events += 1
            self.model.notify_deterioration(self)

    def _check_lwbs(self) -> None:
        """Probability a frustrated low-acuity patient leaves grows with wait.

        We give patients a grace period beyond their ESI target before they
        start considering leaving - real patients tolerate the first chunk
        of waiting once they have been told their place in the queue.
        """
        if self.acuity <= 2:
            # Critically ill patients do not leave on their own
            return
        target = WAIT_TIME_TARGET[self.acuity]
        excess = self.total_wait - target - LWBS_GRACE_MINUTES
        if excess <= 0:
            return
        prob = LWBS_BASE_PROB * (1 + excess / 60)
        if self.model.random.random() < prob:
            self.state = PatientState.LWBS
            self.model.notify_lwbs(self)
