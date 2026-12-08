"""Database orchestration, transaction-safe dispatch, reconciliation, and dashboard queries."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.database import get_connection, immediate_transaction
from app.matching import (
    compute_job_window,
    evaluate_technicians,
    haversine_km,
    is_within_availability,
)
from app.models import AvailabilityWindow, TechnicianProfile, ZipCentroid
from app.schemas import ManualAssignRequest, RepairRequestInput, WebhookResponse

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
REQUIRED_TABLES = (
    "technicians",
    "technician_skills",
    "technician_availability",
    "jobs",
    "request_events",
    "manager_alerts",
    "zip_centroids",
)


class JobNotFoundError(Exception):
    """Raised when a target job ID does not exist."""


class TechnicianNotFoundError(Exception):
    """Raised when a target technician ID does not exist or is inactive."""


class ConflictError(Exception):
    """Raised when a state transition or time slot conflicts with existing bookings."""


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted with millisecond precision."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _elapsed_ms(start_perf: float) -> float:
    return round((time.perf_counter() - start_perf) * 1000.0, 3)


def _format_validation_errors(exc: ValidationError) -> str:
    parts: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(item) for item in err.get("loc", ())) or "payload"
        parts.append(f"{loc}: {err.get('msg', 'invalid value')}")
    return "; ".join(parts)


def _load_zip_centroids(conn: sqlite3.Connection) -> dict[str, ZipCentroid]:
    rows = conn.execute(
        "SELECT zip_code, city, state, latitude, longitude, is_mock FROM zip_centroids;"
    ).fetchall()
    return {
        row["zip_code"]: ZipCentroid(
            zip_code=row["zip_code"],
            city=row["city"],
            state=row["state"],
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            is_mock=bool(row["is_mock"]),
        )
        for row in rows
    }


def _load_technician_profiles(conn: sqlite3.Connection) -> list[TechnicianProfile]:
    tech_rows = conn.execute(
        """
        SELECT
            t.id,
            t.name,
            t.home_zip,
            t.active,
            COALESCE(w.active_workload, 0) AS active_workload
        FROM technicians t
        LEFT JOIN (
            SELECT assigned_technician_id, COUNT(*) AS active_workload
            FROM jobs
            WHERE status = 'ASSIGNED' AND assigned_technician_id IS NOT NULL
            GROUP BY assigned_technician_id
        ) w ON w.assigned_technician_id = t.id
        ORDER BY t.id ASC;
        """
    ).fetchall()

    skills_by_tech: dict[int, list[str]] = {}
    for row in conn.execute(
        "SELECT technician_id, skill FROM technician_skills ORDER BY skill ASC;"
    ).fetchall():
        skills_by_tech.setdefault(row["technician_id"], []).append(row["skill"].strip().lower())

    avail_by_tech: dict[int, list[AvailabilityWindow]] = {}
    for row in conn.execute(
        """
        SELECT technician_id, day_of_week, start_time, end_time
        FROM technician_availability
        ORDER BY day_of_week ASC, start_time ASC;
        """
    ).fetchall():
        avail_by_tech.setdefault(row["technician_id"], []).append(
            AvailabilityWindow(
                day_of_week=int(row["day_of_week"]),
                start_time=row["start_time"],
                end_time=row["end_time"],
            )
        )

    return [
        TechnicianProfile(
            id=int(row["id"]),
            name=row["name"],
            home_zip=row["home_zip"],
            active=bool(row["active"]),
            skills=tuple(skills_by_tech.get(int(row["id"]), ())),
            availability=tuple(avail_by_tech.get(int(row["id"]), ())),
            active_workload=int(row["active_workload"]),
        )
        for row in tech_rows
    ]


def _load_overlapping_jobs(
    conn: sqlite3.Connection,
    requested_start: str,
    requested_end: str,
) -> dict[int, list[int]]:
    rows = conn.execute(
        """
        SELECT id, assigned_technician_id
        FROM jobs
        WHERE status = 'ASSIGNED'
          AND assigned_technician_id IS NOT NULL
          AND requested_start < ?
          AND requested_end > ?
        ORDER BY id ASC;
        """,
        (requested_end, requested_start),
    ).fetchall()
    overlaps: dict[int, list[int]] = {}
    for row in rows:
        overlaps.setdefault(int(row["assigned_technician_id"]), []).append(int(row["id"]))
    return overlaps


def _insert_request_event(
    conn: sqlite3.Connection,
    *,
    receipt_id: str,
    external_request_id: str | None,
    job_id: int | None,
    initial_outcome: str,
    final_outcome: str,
    outcome_reason: str,
    raw_payload: str,
    received_at: str,
    processed_at: str,
    processing_ms: float,
) -> None:
    conn.execute(
        """
        INSERT INTO request_events (
            request_receipt_id,
            external_request_id,
            job_id,
            initial_outcome,
            final_outcome,
            outcome_reason,
            raw_payload,
            received_at,
            processed_at,
            processing_ms
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (
            receipt_id,
            external_request_id,
            job_id,
            initial_outcome,
            final_outcome,
            outcome_reason,
            raw_payload,
            received_at,
            processed_at,
            processing_ms,
        ),
    )


def _record_rejection(
    raw_body: str,
    external_request_id: str | None,
    reason: str,
    receipt_id: str,
    received_at: str,
    start_perf: float,
    db_path: str | Path | None = None,
) -> tuple[int, WebhookResponse]:
    conn = get_connection(db_path)
    try:
        with immediate_transaction(conn):
            processed_at = utc_now_iso()
            ms = _elapsed_ms(start_perf)
            _insert_request_event(
                conn,
                receipt_id=receipt_id,
                external_request_id=external_request_id,
                job_id=None,
                initial_outcome="REJECTED",
                final_outcome="REJECTED",
                outcome_reason=reason,
                raw_payload=raw_body,
                received_at=received_at,
                processed_at=processed_at,
                processing_ms=ms,
            )
    finally:
        conn.close()

    return 422, WebhookResponse(
        request_receipt_id=receipt_id,
        external_request_id=external_request_id,
        outcome="REJECTED",
        reason=reason,
        processing_ms=ms,
    )


def process_repair_request(
    raw_body: str,
    db_path: str | Path | None = None,
) -> tuple[int, WebhookResponse]:
    """Validate, deduplicate, match, and persist an incoming repair request webhook."""
    received_at = utc_now_iso()
    start_perf = time.perf_counter()
    receipt_id = str(uuid.uuid4())
    extracted_external_id: str | None = None

    try:
        parsed_json = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        return _record_rejection(
            raw_body=raw_body,
            external_request_id=None,
            reason=f"Malformed JSON payload: {exc.msg}",
            receipt_id=receipt_id,
            received_at=received_at,
            start_perf=start_perf,
            db_path=db_path,
        )

    if not isinstance(parsed_json, dict):
        return _record_rejection(
            raw_body=raw_body,
            external_request_id=None,
            reason="Payload must be a JSON object.",
            receipt_id=receipt_id,
            received_at=received_at,
            start_perf=start_perf,
            db_path=db_path,
        )

    raw_ext = parsed_json.get("external_request_id")
    if isinstance(raw_ext, str) and raw_ext.strip():
        extracted_external_id = raw_ext.strip()[:100]

    try:
        req = RepairRequestInput.model_validate(parsed_json)
    except ValidationError as exc:
        return _record_rejection(
            raw_body=raw_body,
            external_request_id=extracted_external_id,
            reason=f"Validation error: {_format_validation_errors(exc)}",
            receipt_id=receipt_id,
            received_at=received_at,
            start_perf=start_perf,
            db_path=db_path,
        )

    start_dt, end_dt = compute_job_window(req.preferred_start_time, req.duration_minutes)
    requested_start_str = start_dt.strftime("%Y-%m-%dT%H:%M:%S")
    requested_end_str = end_dt.strftime("%Y-%m-%dT%H:%M:%S")

    conn = get_connection(db_path)
    try:
        with immediate_transaction(conn):
            existing = conn.execute(
                """
                SELECT j.id, j.status, j.assigned_technician_id, j.distance_km, t.name AS tech_name
                FROM jobs j
                LEFT JOIN technicians t ON t.id = j.assigned_technician_id
                WHERE j.external_request_id = ?;
                """,
                (req.external_request_id,),
            ).fetchone()

            if existing is not None:
                processed_at = utc_now_iso()
                ms = _elapsed_ms(start_perf)
                dup_reason = (
                    f"Duplicate external_request_id '{req.external_request_id}' merged with "
                    f"original job #{existing['id']} (current status: {existing['status']})."
                )
                _insert_request_event(
                    conn,
                    receipt_id=receipt_id,
                    external_request_id=req.external_request_id,
                    job_id=int(existing["id"]),
                    initial_outcome="MERGED_DUPLICATE",
                    final_outcome="MERGED_DUPLICATE",
                    outcome_reason=dup_reason,
                    raw_payload=raw_body,
                    received_at=received_at,
                    processed_at=processed_at,
                    processing_ms=ms,
                )
                return 200, WebhookResponse(
                    request_receipt_id=receipt_id,
                    external_request_id=req.external_request_id,
                    outcome="MERGED_DUPLICATE",
                    job_id=int(existing["id"]),
                    assigned_technician_id=(
                        int(existing["assigned_technician_id"])
                        if existing["assigned_technician_id"] is not None
                        else None
                    ),
                    assigned_technician_name=existing["tech_name"],
                    distance_km=existing["distance_km"],
                    reason=dup_reason,
                    duplicate_of_job_id=int(existing["id"]),
                    processing_ms=ms,
                )

            zip_centroids = _load_zip_centroids(conn)
            technicians = _load_technician_profiles(conn)
            overlaps = _load_overlapping_jobs(conn, requested_start_str, requested_end_str)

            match = evaluate_technicians(
                required_skill=req.required_skill,
                customer_zip=req.customer_zip,
                start_dt=start_dt,
                end_dt=end_dt,
                technicians=technicians,
                zip_centroids=zip_centroids,
                overlapping_jobs_by_tech=overlaps,
            )

            if match.selected is not None:
                sel = match.selected
                eligible_total = sum(1 for c in match.candidates if c.eligible)
                assigned_at = utc_now_iso()
                reason = (
                    f"Auto-assigned to {sel.technician_name} (ID #{sel.technician_id}): "
                    f"{sel.distance_km:.2f} km synthetic ZIP proximity ({sel.home_zip}->{req.customer_zip}), "
                    f"prior active workload={sel.active_workload}, {eligible_total} eligible candidate(s)."
                )
                cursor = conn.execute(
                    """
                    INSERT INTO jobs (
                        external_request_id,
                        customer_name,
                        appliance_type,
                        required_skill,
                        customer_zip,
                        requested_start,
                        requested_end,
                        duration_minutes,
                        status,
                        assigned_technician_id,
                        assignment_method,
                        distance_km,
                        decision_reason,
                        created_at,
                        assigned_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ASSIGNED', ?, 'AUTO', ?, ?, ?, ?);
                    """,
                    (
                        req.external_request_id,
                        req.customer_name,
                        req.appliance_type,
                        req.required_skill,
                        req.customer_zip,
                        requested_start_str,
                        requested_end_str,
                        req.duration_minutes,
                        sel.technician_id,
                        sel.distance_km,
                        reason,
                        received_at,
                        assigned_at,
                    ),
                )
                job_id = int(cursor.lastrowid)
                ms = _elapsed_ms(start_perf)
                _insert_request_event(
                    conn,
                    receipt_id=receipt_id,
                    external_request_id=req.external_request_id,
                    job_id=job_id,
                    initial_outcome="ASSIGNED",
                    final_outcome="ASSIGNED",
                    outcome_reason=reason,
                    raw_payload=raw_body,
                    received_at=received_at,
                    processed_at=assigned_at,
                    processing_ms=ms,
                )
                return 201, WebhookResponse(
                    request_receipt_id=receipt_id,
                    external_request_id=req.external_request_id,
                    outcome="ASSIGNED",
                    job_id=job_id,
                    assigned_technician_id=sel.technician_id,
                    assigned_technician_name=sel.technician_name,
                    distance_km=sel.distance_km,
                    reason=reason,
                    processing_ms=ms,
                )

            failure_reason = match.failure_reason or "No eligible technician found."
            processed_at = utc_now_iso()
            cursor = conn.execute(
                """
                INSERT INTO jobs (
                    external_request_id,
                    customer_name,
                    appliance_type,
                    required_skill,
                    customer_zip,
                    requested_start,
                    requested_end,
                    duration_minutes,
                    status,
                    assigned_technician_id,
                    assignment_method,
                    distance_km,
                    decision_reason,
                    created_at,
                    assigned_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'UNASSIGNED', NULL, NULL, NULL, ?, ?, NULL);
                """,
                (
                    req.external_request_id,
                    req.customer_name,
                    req.appliance_type,
                    req.required_skill,
                    req.customer_zip,
                    requested_start_str,
                    requested_end_str,
                    req.duration_minutes,
                    failure_reason,
                    received_at,
                ),
            )
            job_id = int(cursor.lastrowid)
            conn.execute(
                """
                INSERT INTO manager_alerts (job_id, alert_type, reason, status, created_at)
                VALUES (?, 'NO_ELIGIBLE_TECHNICIAN', ?, 'OPEN', ?);
                """,
                (job_id, failure_reason, processed_at),
            )
            ms = _elapsed_ms(start_perf)
            _insert_request_event(
                conn,
                receipt_id=receipt_id,
                external_request_id=req.external_request_id,
                job_id=job_id,
                initial_outcome="UNASSIGNED",
                final_outcome="UNASSIGNED",
                outcome_reason=failure_reason,
                raw_payload=raw_body,
                received_at=received_at,
                processed_at=processed_at,
                processing_ms=ms,
            )
            return 201, WebhookResponse(
                request_receipt_id=receipt_id,
                external_request_id=req.external_request_id,
                outcome="UNASSIGNED",
                job_id=job_id,
                reason=failure_reason,
                processing_ms=ms,
            )
    finally:
        conn.close()


def assign_job_manually(
    job_id: int,
    payload: ManualAssignRequest,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Manually assign an UNASSIGNED job to a technician inside a BEGIN IMMEDIATE transaction."""
    conn = get_connection(db_path)
    try:
        with immediate_transaction(conn):
            job = conn.execute("SELECT * FROM jobs WHERE id = ?;", (job_id,)).fetchone()
            if job is None:
                raise JobNotFoundError(f"Job #{job_id} was not found.")
            if job["status"] != "UNASSIGNED":
                raise ConflictError(
                    f"Job #{job_id} is already '{job['status']}' and cannot be reassigned from the exception queue."
                )

            profiles = {t.id: t for t in _load_technician_profiles(conn)}
            tech = profiles.get(payload.technician_id)
            if tech is None or not tech.active:
                raise TechnicianNotFoundError(
                    f"Active technician #{payload.technician_id} was not found."
                )

            overlaps = _load_overlapping_jobs(
                conn,
                job["requested_start"],
                job["requested_end"],
            ).get(tech.id, [])
            if overlaps:
                refs = ", ".join(f"#{jid}" for jid in overlaps)
                raise ConflictError(
                    f"Technician {tech.name} (#{tech.id}) already has overlapping assigned job(s): {refs}."
                )

            zip_centroids = _load_zip_centroids(conn)
            cust_z = zip_centroids.get(job["customer_zip"])
            tech_z = zip_centroids.get(tech.home_zip)
            distance_km = (
                haversine_km(cust_z.latitude, cust_z.longitude, tech_z.latitude, tech_z.longitude)
                if cust_z is not None and tech_z is not None
                else None
            )

            start_dt, end_dt = compute_job_window(job["requested_start"], int(job["duration_minutes"]))
            notes: list[str] = []
            if job["required_skill"].lower() not in tech.skills:
                notes.append(f"skill override ('{job['required_skill']}')")
            if not is_within_availability(tech, start_dt, end_dt):
                notes.append("off-shift override")
            if distance_km is None:
                notes.append("ZIP outside mock centroid table")

            override_suffix = f" [{' | '.join(notes)}]" if notes else ""
            manager_note = payload.reason.strip() if payload.reason and payload.reason.strip() else "Manual manager dispatch"
            decision_reason = (
                f"Manually assigned by {payload.resolved_by} to {tech.name} (ID #{tech.id}): "
                f"{manager_note}.{override_suffix}"
            )
            now_iso = utc_now_iso()

            conn.execute(
                """
                UPDATE jobs
                SET status = 'ASSIGNED',
                    assigned_technician_id = ?,
                    assignment_method = 'MANUAL',
                    distance_km = ?,
                    decision_reason = ?,
                    assigned_at = ?
                WHERE id = ?;
                """,
                (tech.id, distance_km, decision_reason, now_iso, job_id),
            )
            conn.execute(
                """
                UPDATE manager_alerts
                SET status = 'RESOLVED',
                    resolved_at = ?,
                    resolved_by = ?,
                    resolution_note = ?
                WHERE job_id = ?;
                """,
                (now_iso, payload.resolved_by, decision_reason, job_id),
            )
            conn.execute(
                """
                UPDATE request_events
                SET final_outcome = 'ASSIGNED'
                WHERE job_id = ? AND initial_outcome = 'UNASSIGNED';
                """,
                (job_id,),
            )

            updated = conn.execute(
                """
                SELECT j.*, t.name AS assigned_technician_name, t.home_zip AS technician_home_zip
                FROM jobs j
                LEFT JOIN technicians t ON t.id = j.assigned_technician_id
                WHERE j.id = ?;
                """,
                (job_id,),
            ).fetchone()
            return dict(updated)
    finally:
        conn.close()


def list_jobs(
    status: str | None = None,
    technician_id: int | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Return jobs joined with technician details and optional filters."""
    conn = get_connection(db_path)
    try:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("j.status = ?")
            params.append(status.upper())
        if technician_id is not None:
            clauses.append("j.assigned_technician_id = ?")
            params.append(technician_id)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"""
            SELECT
                j.*,
                t.name AS assigned_technician_name,
                t.home_zip AS technician_home_zip,
                zc.city AS customer_city,
                zc.state AS customer_state
            FROM jobs j
            LEFT JOIN technicians t ON t.id = j.assigned_technician_id
            LEFT JOIN zip_centroids zc ON zc.zip_code = j.customer_zip
            {where_sql}
            ORDER BY j.id DESC;
            """,
            params,
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def list_technicians(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return all technicians with skills, availability windows, and assigned jobs."""
    conn = get_connection(db_path)
    try:
        profiles = _load_technician_profiles(conn)
        centroids = _load_zip_centroids(conn)
        job_rows = conn.execute(
            """
            SELECT id, external_request_id, customer_name, appliance_type, required_skill,
                   customer_zip, requested_start, requested_end, assigned_technician_id
            FROM jobs
            WHERE status = 'ASSIGNED' AND assigned_technician_id IS NOT NULL
            ORDER BY requested_start ASC, id ASC;
            """
        ).fetchall()
        jobs_by_tech: dict[int, list[dict[str, Any]]] = {}
        for row in job_rows:
            jobs_by_tech.setdefault(int(row["assigned_technician_id"]), []).append(dict(row))

        result: list[dict[str, Any]] = []
        for tech in profiles:
            centroid = centroids.get(tech.home_zip)
            result.append(
                {
                    "id": tech.id,
                    "name": tech.name,
                    "home_zip": tech.home_zip,
                    "home_city": centroid.city if centroid else None,
                    "active": tech.active,
                    "skills": list(tech.skills),
                    "active_workload": tech.active_workload,
                    "availability": [
                        {
                            "day_of_week": w.day_of_week,
                            "day_name": WEEKDAY_NAMES[w.day_of_week],
                            "start_time": w.start_time,
                            "end_time": w.end_time,
                        }
                        for w in tech.availability
                    ],
                    "assigned_jobs": jobs_by_tech.get(tech.id, []),
                }
            )
        return result
    finally:
        conn.close()


def get_manager_queue(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return UNASSIGNED jobs with open alerts and per-technician diagnostic options."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT
                j.*,
                ma.id AS alert_id,
                ma.alert_type,
                ma.reason AS alert_reason,
                ma.status AS alert_status,
                ma.created_at AS alert_created_at,
                zc.city AS customer_city,
                zc.state AS customer_state
            FROM jobs j
            JOIN manager_alerts ma ON ma.job_id = j.id
            LEFT JOIN zip_centroids zc ON zc.zip_code = j.customer_zip
            WHERE j.status = 'UNASSIGNED' AND ma.status = 'OPEN'
            ORDER BY j.id ASC;
            """
        ).fetchall()

        profiles = _load_technician_profiles(conn)
        centroids = _load_zip_centroids(conn)
        queue: list[dict[str, Any]] = []

        for row in rows:
            item = dict(row)
            start_dt, end_dt = compute_job_window(
                row["requested_start"], int(row["duration_minutes"])
            )
            overlaps = _load_overlapping_jobs(conn, row["requested_start"], row["requested_end"])
            eval_result = evaluate_technicians(
                required_skill=row["required_skill"],
                customer_zip=row["customer_zip"],
                start_dt=start_dt,
                end_dt=end_dt,
                technicians=profiles,
                zip_centroids=centroids,
                overlapping_jobs_by_tech=overlaps,
            )
            item["candidate_diagnostics"] = [
                {
                    "technician_id": c.technician_id,
                    "technician_name": c.technician_name,
                    "home_zip": c.home_zip,
                    "distance_km": c.distance_km,
                    "active_workload": c.active_workload,
                    "eligible": c.eligible,
                    "has_time_overlap": c.technician_id in overlaps,
                    "exclusion_reason": c.exclusion_reason,
                }
                for c in eval_result.candidates
            ]
            queue.append(item)
        return queue
    finally:
        conn.close()


def get_metrics(db_path: str | Path | None = None) -> dict[str, Any]:
    """Return SQL-backed input reconciliation, job metrics, pilot timing, and recent events."""
    conn = get_connection(db_path)
    try:
        rec_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_incoming_requests,
                COALESCE(SUM(CASE WHEN final_outcome = 'ASSIGNED' THEN 1 ELSE 0 END), 0) AS assigned,
                COALESCE(SUM(CASE WHEN final_outcome = 'UNASSIGNED' THEN 1 ELSE 0 END), 0) AS unassigned,
                COALESCE(SUM(CASE WHEN final_outcome = 'REJECTED' THEN 1 ELSE 0 END), 0) AS rejected,
                COALESCE(SUM(CASE WHEN final_outcome = 'MERGED_DUPLICATE' THEN 1 ELSE 0 END), 0) AS merged_duplicates,
                COALESCE(SUM(CASE WHEN initial_outcome = 'ASSIGNED' THEN 1 ELSE 0 END), 0) AS initial_auto_assigned,
                COALESCE(SUM(CASE WHEN initial_outcome = 'UNASSIGNED' THEN 1 ELSE 0 END), 0) AS initial_unassigned
            FROM request_events;
            """
        ).fetchone()

        jobs_row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_jobs,
                COALESCE(SUM(CASE WHEN status = 'ASSIGNED' THEN 1 ELSE 0 END), 0) AS assigned_jobs,
                COALESCE(SUM(CASE WHEN status = 'UNASSIGNED' THEN 1 ELSE 0 END), 0) AS unassigned_jobs,
                COALESCE(SUM(CASE WHEN status = 'ASSIGNED' AND assignment_method = 'AUTO' THEN 1 ELSE 0 END), 0) AS auto_assigned_jobs,
                COALESCE(SUM(CASE WHEN status = 'ASSIGNED' AND assignment_method = 'MANUAL' THEN 1 ELSE 0 END), 0) AS manual_assigned_jobs
            FROM jobs;
            """
        ).fetchone()

        alerts_row = conn.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN status = 'OPEN' THEN 1 ELSE 0 END), 0) AS open_alerts,
                COALESCE(SUM(CASE WHEN status = 'RESOLVED' THEN 1 ELSE 0 END), 0) AS resolved_alerts
            FROM manager_alerts;
            """
        ).fetchone()

        timing_row = conn.execute(
            """
            SELECT
                COUNT(*) AS measured_assignments,
                ROUND(AVG((julianday(j.assigned_at) - julianday(re.received_at)) * 86400.0), 3) AS avg_seconds_to_assignment
            FROM jobs j
            JOIN request_events re
              ON re.job_id = j.id
             AND re.initial_outcome IN ('ASSIGNED', 'UNASSIGNED')
            WHERE j.status = 'ASSIGNED'
              AND j.assigned_at IS NOT NULL;
            """
        ).fetchone()

        recent_events = conn.execute(
            """
            SELECT
                id,
                request_receipt_id,
                external_request_id,
                job_id,
                initial_outcome,
                final_outcome,
                outcome_reason,
                received_at,
                processed_at,
                processing_ms
            FROM request_events
            ORDER BY id DESC
            LIMIT 25;
            """
        ).fetchall()

        total = int(rec_row["total_incoming_requests"])
        assigned = int(rec_row["assigned"])
        unassigned = int(rec_row["unassigned"])
        rejected = int(rec_row["rejected"])
        merged_duplicates = int(rec_row["merged_duplicates"])
        outcome_sum = assigned + unassigned + rejected + merged_duplicates

        avg_sec = timing_row["avg_seconds_to_assignment"]
        avg_min = round(float(avg_sec) / 60.0, 4) if avg_sec is not None else None

        return {
            "reconciliation": {
                "total_incoming_requests": total,
                "assigned": assigned,
                "unassigned": unassigned,
                "rejected": rejected,
                "merged_duplicates": merged_duplicates,
                "outcome_sum": outcome_sum,
                "is_reconciled": total == outcome_sum,
                "initial_auto_assigned": int(rec_row["initial_auto_assigned"]),
                "initial_unassigned": int(rec_row["initial_unassigned"]),
            },
            "jobs": dict(jobs_row),
            "alerts": dict(alerts_row),
            "pilot_metric": {
                "metric_name": "Average time from request receipt to assignment",
                "measured_assignments": int(timing_row["measured_assignments"]),
                "avg_seconds_to_assignment": avg_sec,
                "avg_minutes_to_assignment": avg_min,
                "assumed_baseline_minutes": 240,
                "target_30_day_minutes": 5,
            },
            "recent_events": [dict(row) for row in recent_events],
        }
    finally:
        conn.close()


def get_health(db_path: str | Path | None = None) -> dict[str, Any]:
    """Verify SQLite connectivity and schema readiness."""
    conn = get_connection(db_path)
    try:
        conn.execute("SELECT 1;").fetchone()
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table';"
            ).fetchall()
        }
        missing = [name for name in REQUIRED_TABLES if name not in tables]
        tech_count = (
            int(conn.execute("SELECT COUNT(*) FROM technicians WHERE active = 1;").fetchone()[0])
            if "technicians" in tables
            else 0
        )
        return {
            "status": "ok" if not missing else "degraded",
            "database": "connected",
            "missing_tables": missing,
            "active_technicians": tech_count,
        }
    finally:
        conn.close()
