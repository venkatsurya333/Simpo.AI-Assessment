"""Deterministic technician matching, Haversine distance, and window checks."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

from app.models import CandidateEvaluation, MatchResult, TechnicianProfile, ZipCentroid

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in km between two coordinates using Haversine."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return round(EARTH_RADIUS_KM * c, 3)


def compute_job_window(preferred_start_iso: str, duration_minutes: int) -> tuple[datetime, datetime]:
    """Compute naive local start and end datetimes for a normalized ISO timestamp."""
    start_dt = datetime.fromisoformat(preferred_start_iso)
    end_dt = start_dt + timedelta(minutes=duration_minutes)
    return start_dt, end_dt


def is_within_availability(
    tech: TechnicianProfile,
    start_dt: datetime,
    end_dt: datetime,
) -> bool:
    """Return True if the full [start_dt, end_dt] interval fits in one recurring shift."""
    if end_dt.date() != start_dt.date():
        return False

    day_of_week = start_dt.weekday()
    req_start_hms = start_dt.strftime("%H:%M:%S")
    req_end_hms = end_dt.strftime("%H:%M:%S")

    for window in tech.availability:
        if window.day_of_week != day_of_week:
            continue
        if f"{window.start_time}:00" <= req_start_hms and req_end_hms <= f"{window.end_time}:00":
            return True
    return False


def evaluate_technicians(
    required_skill: str,
    customer_zip: str,
    start_dt: datetime,
    end_dt: datetime,
    technicians: list[TechnicianProfile],
    zip_centroids: dict[str, ZipCentroid],
    overlapping_jobs_by_tech: dict[int, list[int]],
) -> MatchResult:
    """Filter, score, and rank eligible technicians for a repair request."""
    normalized_skill = required_skill.strip().lower()
    customer_centroid = zip_centroids.get(customer_zip)
    if customer_centroid is None:
        return MatchResult(
            selected=None,
            candidates=[],
            failure_reason=(
                f"Customer ZIP '{customer_zip}' is not in the zip_centroids lookup table; "
                "cannot compute proximity automatically."
            ),
        )

    candidates: list[CandidateEvaluation] = []
    eligible_candidates: list[CandidateEvaluation] = []

    skilled_count = 0
    available_count = 0
    overlap_excluded_count = 0

    for tech in technicians:
        tech_centroid = zip_centroids.get(tech.home_zip)
        distance_km = (
            haversine_km(
                customer_centroid.latitude,
                customer_centroid.longitude,
                tech_centroid.latitude,
                tech_centroid.longitude,
            )
            if tech_centroid is not None
            else None
        )

        if not tech.active:
            candidates.append(
                CandidateEvaluation(
                    technician_id=tech.id,
                    technician_name=tech.name,
                    home_zip=tech.home_zip,
                    distance_km=distance_km,
                    active_workload=tech.active_workload,
                    eligible=False,
                    exclusion_reason="Technician is inactive",
                )
            )
            continue

        if normalized_skill not in tech.skills:
            candidates.append(
                CandidateEvaluation(
                    technician_id=tech.id,
                    technician_name=tech.name,
                    home_zip=tech.home_zip,
                    distance_km=distance_km,
                    active_workload=tech.active_workload,
                    eligible=False,
                    exclusion_reason=f"Missing required skill '{normalized_skill}'",
                )
            )
            continue
        skilled_count += 1

        if not is_within_availability(tech, start_dt, end_dt):
            candidates.append(
                CandidateEvaluation(
                    technician_id=tech.id,
                    technician_name=tech.name,
                    home_zip=tech.home_zip,
                    distance_km=distance_km,
                    active_workload=tech.active_workload,
                    eligible=False,
                    exclusion_reason=(
                        f"Unavailable on {start_dt.strftime('%A')} "
                        f"{start_dt.strftime('%H:%M')}-{end_dt.strftime('%H:%M')}"
                    ),
                )
            )
            continue
        available_count += 1

        overlapping_ids = overlapping_jobs_by_tech.get(tech.id, [])
        if overlapping_ids:
            overlap_excluded_count += 1
            job_refs = ", ".join(f"#{jid}" for jid in overlapping_ids)
            candidates.append(
                CandidateEvaluation(
                    technician_id=tech.id,
                    technician_name=tech.name,
                    home_zip=tech.home_zip,
                    distance_km=distance_km,
                    active_workload=tech.active_workload,
                    eligible=False,
                    exclusion_reason=f"Overlapping assigned job(s): {job_refs}",
                )
            )
            continue

        if distance_km is None:
            candidates.append(
                CandidateEvaluation(
                    technician_id=tech.id,
                    technician_name=tech.name,
                    home_zip=tech.home_zip,
                    distance_km=None,
                    active_workload=tech.active_workload,
                    eligible=False,
                    exclusion_reason=f"Technician home ZIP '{tech.home_zip}' missing from zip_centroids",
                )
            )
            continue

        evaluation = CandidateEvaluation(
            technician_id=tech.id,
            technician_name=tech.name,
            home_zip=tech.home_zip,
            distance_km=distance_km,
            active_workload=tech.active_workload,
            eligible=True,
            exclusion_reason=None,
        )
        candidates.append(evaluation)
        eligible_candidates.append(evaluation)

    if eligible_candidates:
        eligible_candidates.sort(
            key=lambda c: (
                c.distance_km if c.distance_km is not None else float("inf"),
                c.active_workload,
                c.technician_id,
            )
        )
        return MatchResult(
            selected=eligible_candidates[0],
            candidates=candidates,
            failure_reason=None,
        )

    if skilled_count == 0:
        failure_reason = f"No active technician possesses required skill '{normalized_skill}'."
    elif available_count == 0:
        failure_reason = (
            f"{skilled_count} technician(s) have skill '{normalized_skill}', "
            f"but 0 are scheduled on {start_dt.strftime('%A')} "
            f"{start_dt.strftime('%H:%M')}-{end_dt.strftime('%H:%M')}."
        )
    else:
        failure_reason = (
            f"{available_count} skilled and scheduled technician(s) found for "
            f"'{normalized_skill}', but {overlap_excluded_count} already have "
            "overlapping assigned jobs in this slot."
        )

    return MatchResult(
        selected=None,
        candidates=candidates,
        failure_reason=failure_reason,
    )
