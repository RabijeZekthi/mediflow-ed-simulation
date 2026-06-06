"""
Staff agents: TriageNurse and Doctor.

Both follow the same BDI-flavoured loop:
    Belief : current workload + queue state read from the model
    Desire : keep utilisation high while respecting ESI priority
    Intent : pick the next patient from the appropriate queue

We use a clear state machine rather than a real BDI engine because the goal
of the simulation is *system-level* emergent behaviour, not single-agent
deliberation.
"""

from __future__ import annotations

from enum import Enum

from mesa import Agent

from src.agents.patient import Patient, PatientState


class StaffState(str, Enum):
    IDLE = "idle"
    BUSY = "busy"


class TriageNurse(Agent):
    """Performs the ESI assessment that admits a patient into the system."""

    def __init__(self, unique_id: int, model, triage_time: int = 5):
        super().__init__(unique_id, model)
        self.state: StaffState = StaffState.IDLE
        self.triage_time: int = triage_time
        self.time_remaining: int = 0
        self.current_patient: Patient | None = None
        self.patients_triaged: int = 0
        self.busy_minutes: int = 0

    def step(self) -> None:
        if self.state == StaffState.BUSY:
            self.busy_minutes += 1
            self.time_remaining -= 1
            if self.time_remaining <= 0:
                self._finish_triage()
        else:
            self._try_pick_patient()

    # ------------------------------------------------------------------
    def _try_pick_patient(self) -> None:
        patient = self.model.next_triage_patient()
        if patient is None:
            return
        self.current_patient = patient
        patient.begin_triage()
        self.state = StaffState.BUSY
        self.time_remaining = max(
            1, int(self.model.random.gauss(self.triage_time, 1))
        )

    def _finish_triage(self) -> None:
        assert self.current_patient is not None
        reassessed = self.current_patient.acuity
        if self.model.random.random() < 0.15:
            shift = self.model.random.choice([-1, 1])
            reassessed = max(1, min(5, reassessed + shift))
        self.current_patient.finish_triage(reassessed)
        self.model.enqueue_for_bed(self.current_patient)
        self.patients_triaged += 1
        self.current_patient = None
        self.state = StaffState.IDLE
        self.time_remaining = 0


class Doctor(Agent):
    """Treats one patient at a time in an available bed.

    When treatment finishes, the doctor becomes idle immediately so it can
    pick up the next patient. The *bed* remains occupied by the patient
    until they discharge - if the patient is admitted, they will spend
    additional minutes in BOARDING, blocking that bed (the dominant cause
    of real-world ED overcrowding).
    """

    def __init__(self, unique_id: int, model):
        super().__init__(unique_id, model)
        self.state: StaffState = StaffState.IDLE
        self.current_patient: Patient | None = None
        self.patients_treated: int = 0
        self.busy_minutes: int = 0

    def step(self) -> None:
        if self.state == StaffState.BUSY:
            self.busy_minutes += 1
            # Treatment completion is driven by the patient agent itself.
            # The doctor releases as soon as the patient is no longer
            # in IN_TREATMENT (they may now be BOARDING or DISCHARGED).
            if (
                self.current_patient is not None
                and self.current_patient.state != PatientState.IN_TREATMENT
            ):
                self._release()
        else:
            self._try_pick_patient()

    # ------------------------------------------------------------------
    def _try_pick_patient(self) -> None:
        bed_id = self.model.acquire_bed()
        if bed_id is None:
            return
        patient = self.model.next_treatment_patient()
        if patient is None:
            self.model.release_bed(bed_id)
            return
        self.current_patient = patient
        patient.begin_treatment(bed_id)
        self.state = StaffState.BUSY

    def _release(self) -> None:
        # Doctor becomes available; the bed stays with the patient (the
        # patient releases it on _discharge()).
        self.patients_treated += 1
        self.current_patient = None
        self.state = StaffState.IDLE
