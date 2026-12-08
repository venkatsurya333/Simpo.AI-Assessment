"""Internal domain models for technician profiles and dispatch matching."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ZipCentroid:
    """Mock ZIP centroid coordinates used for Haversine proximity ranking."""

    zip_code: str
    city: str
    state: str
    latitude: float
    longitude: float
    is_mock: bool


@dataclass(frozen=True)
class AvailabilityWindow:
    """Recurring weekly technician availability slot in business local time."""

    day_of_week: int
    start_time: str
    end_time: str


@dataclass(frozen=True)
class TechnicianProfile:
    """Technician snapshot loaded inside a transaction for matching."""

    id: int
    name: str
    home_zip: str
    active: bool
    skills: tuple[str, ...]
    availability: tuple[AvailabilityWindow, ...]
    active_workload: int


@dataclass(frozen=True)
class CandidateEvaluation:
    """Per-technician eligibility and ranking outcome for a repair request."""

    technician_id: int
    technician_name: str
    home_zip: str
    distance_km: float | None
    active_workload: int
    eligible: bool
    exclusion_reason: str | None


@dataclass(frozen=True)
class MatchResult:
    """Full matching evaluation result across all technicians."""

    selected: CandidateEvaluation | None
    candidates: list[CandidateEvaluation]
    failure_reason: str | None
