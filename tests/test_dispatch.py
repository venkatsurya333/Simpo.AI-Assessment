"""Automated test suite covering matching, exception cases, concurrency, and SQL reconciliation."""

from __future__ import annotations

import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from app.database import get_connection
from app.main import create_app


def _make_payload(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "external_request_id": "REQ-TEST-001",
        "customer_name": "Alice Thornton",
        "appliance_type": "French Door Refrigerator",
        "required_skill": "refrigeration",
        "customer_zip": "78704",
        "preferred_start_time": "2026-12-10T10:00:00",  # Thursday
        "duration_minutes": 90,
    }
    base.update(overrides)
    return base


def test_health_and_seeded_technicians(client: TestClient) -> None:
    """Startup initializes all 7 tables and seeds 10 technicians."""
    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["missing_tables"] == []
    assert body["active_technicians"] == 10

    techs = client.get("/api/technicians")
    assert techs.status_code == 200
    assert len(techs.json()) == 10


def test_1_successful_job_assignment_and_tie_breakers(client: TestClient) -> None:
    """Test 1: Successful assignment respects proximity, workload, and lowest tech ID."""
    # Tech 2 (Carlos Mendez) lives in 78704 (0.0 km) with refrigeration and Thu 08:00-17:00
    resp = client.post("/api/webhooks/repair-requests", json=_make_payload())
    assert resp.status_code == 201
    data = resp.json()
    assert data["outcome"] == "ASSIGNED"
    assert data["assigned_technician_id"] == 2
    assert data["assigned_technician_name"] == "Carlos Mendez"
    assert data["distance_km"] == 0.0

    # Tie-breaker verification: Tech 1 (Maya Lin) and Tech 3 (Priya Patel) both live in 78701
    # and both have 'dishwasher' Mon-Fri 08:00-17:00. Lowest ID (#1) wins first.
    dw1 = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-DW-1",
            appliance_type="Dishwasher",
            required_skill="dishwasher",
            customer_zip="78701",
            preferred_start_time="2026-12-10T09:00:00",
            duration_minutes=60,
        ),
    )
    assert dw1.status_code == 201
    assert dw1.json()["assigned_technician_id"] == 1

    # Second non-overlapping dishwasher job in 78701: Tech 3 has workload 0 < Tech 1 workload 1 -> Tech 3 wins.
    dw2 = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-DW-2",
            appliance_type="Dishwasher",
            required_skill="dishwasher",
            customer_zip="78701",
            preferred_start_time="2026-12-10T13:00:00",
            duration_minutes=60,
        ),
    )
    assert dw2.status_code == 201
    assert dw2.json()["assigned_technician_id"] == 3


def test_2_no_matching_technician_creates_unassigned_and_alert(client: TestClient) -> None:
    """Test 2: No matching technician saves UNASSIGNED job, reason, and manager alert."""
    # Sunday 10:00 for hvac_heat_pump: Tech 5 and Tech 9 have the skill but neither works Sunday.
    resp = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-NOMATCH-1",
            customer_name="David Alvarez",
            appliance_type="HVAC Heat Pump",
            required_skill="hvac_heat_pump",
            customer_zip="78723",
            preferred_start_time="2026-12-13T10:00:00",  # Sunday
            duration_minutes=90,
        ),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["outcome"] == "UNASSIGNED"
    assert data["assigned_technician_id"] is None
    assert "hvac_heat_pump" in data["reason"]

    queue = client.get("/api/manager/queue").json()
    assert len(queue) == 1
    assert queue[0]["id"] == data["job_id"]
    assert queue[0]["alert_status"] == "OPEN"


def test_3_technician_skill_mismatch(client: TestClient) -> None:
    """Test 3: Unknown/unsupported required skill results in UNASSIGNED with skill mismatch reason."""
    resp = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-SKILL-MISMATCH",
            appliance_type="Commercial Walk-In Cooler",
            required_skill="commercial_ammonia_chiller",
            customer_zip="78701",
            preferred_start_time="2026-12-10T10:00:00",
        ),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["outcome"] == "UNASSIGNED"
    assert "No active technician possesses required skill" in data["reason"]


def test_4_unavailable_technician_outside_shift_hours(client: TestClient) -> None:
    """Test 4: Late-evening request outside all technician shifts results in UNASSIGNED."""
    resp = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-OFFSHIFT-1",
            required_skill="dishwasher",
            customer_zip="78701",
            preferred_start_time="2026-12-10T21:00:00",
            duration_minutes=60,
        ),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["outcome"] == "UNASSIGNED"
    assert "0 are scheduled" in data["reason"]

    # Boundary check: Tech 5 ends at 16:00 and Tech 9 ends at 16:30.
    # A 60-minute hvac_heat_pump job starting at 15:45 (ends 16:45) fails both shifts.
    boundary = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-OFFSHIFT-BOUNDARY",
            appliance_type="HVAC Heat Pump",
            required_skill="hvac_heat_pump",
            customer_zip="78723",
            preferred_start_time="2026-12-10T15:45:00",
            duration_minutes=60,
        ),
    )
    assert boundary.status_code == 201
    assert boundary.json()["outcome"] == "UNASSIGNED"


def test_5_overlapping_appointments_exclude_busy_tech_and_allow_adjacent(client: TestClient) -> None:
    """Test 5: Overlapping slot excludes busy tech; back-to-back non-overlapping slot is allowed."""
    # Only Tech 8 (Devon Brooks, 78745) has refrigeration on Sunday 08:00-17:00.
    first = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-SUN-1",
            customer_zip="78745",
            preferred_start_time="2026-12-13T10:00:00",
            duration_minutes=60,
        ),
    )
    assert first.status_code == 201
    assert first.json()["outcome"] == "ASSIGNED"
    assert first.json()["assigned_technician_id"] == 8

    # Overlapping 10:30-11:30 must NOT double-book Tech 8 -> UNASSIGNED
    overlapping = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-SUN-OVERLAP",
            customer_zip="78745",
            preferred_start_time="2026-12-13T10:30:00",
            duration_minutes=60,
        ),
    )
    assert overlapping.status_code == 201
    assert overlapping.json()["outcome"] == "UNASSIGNED"
    assert "overlapping assigned jobs" in overlapping.json()["reason"].lower()

    # Exact back-to-back 11:00-12:00 does NOT overlap [10:00, 11:00) -> ASSIGNED to Tech 8
    adjacent = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-SUN-ADJACENT",
            customer_zip="78745",
            preferred_start_time="2026-12-13T11:00:00",
            duration_minutes=60,
        ),
    )
    assert adjacent.status_code == 201
    assert adjacent.json()["outcome"] == "ASSIGNED"
    assert adjacent.json()["assigned_technician_id"] == 8


def test_6_duplicate_request_handling(client: TestClient) -> None:
    """Test 6: Resending external_request_id logs MERGED_DUPLICATE linked to original job."""
    payload = _make_payload(external_request_id="REQ-DUP-100")
    first = client.post("/api/webhooks/repair-requests", json=payload)
    assert first.status_code == 201
    original_job_id = first.json()["job_id"]

    duplicate = client.post("/api/webhooks/repair-requests", json=payload)
    assert duplicate.status_code == 200
    dup_data = duplicate.json()
    assert dup_data["outcome"] == "MERGED_DUPLICATE"
    assert dup_data["job_id"] == original_job_id
    assert dup_data["duplicate_of_job_id"] == original_job_id

    jobs = client.get("/api/jobs").json()
    assert len(jobs) == 1


def test_7_invalid_request_validation_and_rejection_logging(
    client: TestClient, temp_db: Path
) -> None:
    """Test 7: Malformed JSON and invalid fields are rejected with 422 and logged in SQL."""
    # Case 7a: malformed JSON syntax
    bad_json = client.post(
        "/api/webhooks/repair-requests",
        content="{not valid json",
        headers={"Content-Type": "application/json"},
    )
    assert bad_json.status_code == 422
    assert bad_json.json()["outcome"] == "REJECTED"

    # Case 7b: invalid ZIP, invalid datetime, negative duration
    bad_fields = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-BAD-FIELDS",
            customer_zip="787",
            preferred_start_time="2026-12-10",  # missing time component
            duration_minutes=-10,
        ),
    )
    assert bad_fields.status_code == 422
    bad_body = bad_fields.json()
    assert bad_body["outcome"] == "REJECTED"
    assert bad_body["external_request_id"] == "REQ-BAD-FIELDS"

    conn = get_connection(temp_db)
    try:
        rejected_rows = conn.execute(
            "SELECT * FROM request_events WHERE final_outcome = 'REJECTED';"
        ).fetchall()
        assert len(rejected_rows) == 2
    finally:
        conn.close()


def test_8_simultaneous_competing_requests_prevent_double_booking(temp_db: Path) -> None:
    """Test 8: Concurrent competing requests never double-book a single technician."""
    app = create_app(db_path=temp_db)
    barrier = threading.Barrier(2)

    payload_1 = _make_payload(
        external_request_id="REQ-RACE-1",
        customer_name="Maria Chen",
        customer_zip="78745",
        preferred_start_time="2026-12-13T13:00:00",  # Sunday: only Tech 8 eligible
        duration_minutes=60,
    )
    payload_2 = _make_payload(
        external_request_id="REQ-RACE-2",
        customer_name="Robert Vance",
        customer_zip="78704",
        preferred_start_time="2026-12-13T13:30:00",  # Overlaps 13:00-14:00
        duration_minutes=60,
    )

    def send_concurrent(payload: dict[str, object]) -> tuple[int, dict[str, object]]:
        with TestClient(app) as thread_client:
            barrier.wait(timeout=5.0)
            resp = thread_client.post("/api/webhooks/repair-requests", json=payload)
            return resp.status_code, resp.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        fut1 = pool.submit(send_concurrent, payload_1)
        fut2 = pool.submit(send_concurrent, payload_2)
        status1, body1 = fut1.result(timeout=10.0)
        status2, body2 = fut2.result(timeout=10.0)

    assert status1 == 201
    assert status2 == 201

    outcomes = sorted([body1["outcome"], body2["outcome"]])
    assert outcomes == ["ASSIGNED", "UNASSIGNED"]

    assigned_body = body1 if body1["outcome"] == "ASSIGNED" else body2
    unassigned_body = body2 if body1["outcome"] == "ASSIGNED" else body1
    assert assigned_body["assigned_technician_id"] == 8
    assert unassigned_body["assigned_technician_id"] is None

    # Verify multi-tech race too: 4 concurrent threads competing for only 2 hvac_heat_pump techs on Thursday
    barrier4 = threading.Barrier(4)

    def send_hvac(idx: int) -> dict[str, object]:
        payload = _make_payload(
            external_request_id=f"REQ-HVAC-RACE-{idx}",
            appliance_type="HVAC Heat Pump",
            required_skill="hvac_heat_pump",
            customer_zip="78723",
            preferred_start_time="2026-12-10T10:00:00",
            duration_minutes=60,
        )
        with TestClient(app) as thread_client:
            barrier4.wait(timeout=5.0)
            return thread_client.post("/api/webhooks/repair-requests", json=payload).json()

    with ThreadPoolExecutor(max_workers=4) as pool:
        hvac_results = list(pool.map(send_hvac, range(4)))

    hvac_assigned = [r for r in hvac_results if r["outcome"] == "ASSIGNED"]
    hvac_unassigned = [r for r in hvac_results if r["outcome"] == "UNASSIGNED"]
    assert len(hvac_assigned) == 2
    assert len(hvac_unassigned) == 2
    assert {r["assigned_technician_id"] for r in hvac_assigned} == {5, 9}

    # Confirm zero overlapping ASSIGNED jobs in SQLite
    conn = get_connection(temp_db)
    try:
        overlaps = conn.execute(
            """
            SELECT a.id, b.id
            FROM jobs a
            JOIN jobs b
              ON a.id < b.id
             AND a.assigned_technician_id = b.assigned_technician_id
             AND a.status = 'ASSIGNED'
             AND b.status = 'ASSIGNED'
             AND a.requested_start < b.requested_end
             AND a.requested_end > b.requested_start;
            """
        ).fetchall()
        assert overlaps == []
    finally:
        conn.close()


def test_9_manual_manager_assignment_and_conflict_guard(client: TestClient) -> None:
    """Test 9: Manager manually assigns an UNASSIGNED job, resolves alert, and blocks double-booking."""
    # Create one ASSIGNED job on Sunday 10:00 for Tech 8
    assigned_resp = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-MAN-BUSY",
            customer_zip="78745",
            preferred_start_time="2026-12-13T10:00:00",
            duration_minutes=60,
        ),
    )
    assert assigned_resp.status_code == 201
    assert assigned_resp.json()["assigned_technician_id"] == 8

    # Create an UNASSIGNED job at the exact same Sunday 10:00 slot
    unassigned_resp = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-MAN-QUEUE",
            customer_name="David Alvarez",
            appliance_type="HVAC Heat Pump",
            required_skill="hvac_heat_pump",
            customer_zip="78723",
            preferred_start_time="2026-12-13T10:00:00",
            duration_minutes=60,
        ),
    )
    assert unassigned_resp.status_code == 201
    unassigned_job_id = unassigned_resp.json()["job_id"]

    # Attempting to assign busy Tech 8 to that overlapping slot must return 409 Conflict
    conflict = client.post(
        f"/api/manager/jobs/{unassigned_job_id}/assign",
        json={"technician_id": 8, "reason": "Try double-booking"},
    )
    assert conflict.status_code == 409

    # Assigning free Tech 5 (Elena Rostova, overtime override) succeeds and resolves alert
    manual = client.post(
        f"/api/manager/jobs/{unassigned_job_id}/assign",
        json={"technician_id": 5, "reason": "Confirmed Sunday overtime coverage"},
    )
    assert manual.status_code == 200
    manual_data = manual.json()
    assert manual_data["status"] == "ASSIGNED"
    assert manual_data["assigned_technician_id"] == 5
    assert manual_data["assignment_method"] == "MANUAL"

    assert client.get("/api/manager/queue").json() == []


def test_10_input_reconciliation_across_all_outcomes(client: TestClient) -> None:
    """Test 10: Total incoming requests == Assigned + Unassigned + Rejected + Merged duplicates."""
    # 1. Assigned
    r1 = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(external_request_id="REQ-REC-1"),
    )
    assert r1.status_code == 201

    # 2. Unassigned (later kept unassigned)
    r2 = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-REC-2",
            required_skill="commercial_chiller",
        ),
    )
    assert r2.status_code == 201

    # 3. Unassigned -> manually assigned by manager
    r3 = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(
            external_request_id="REQ-REC-3",
            required_skill="hvac_heat_pump",
            preferred_start_time="2026-12-13T10:00:00",
        ),
    )
    assert r3.status_code == 201
    client.post(
        f"/api/manager/jobs/{r3.json()['job_id']}/assign",
        json={"technician_id": 9, "reason": "Approved emergency overtime"},
    )

    # 4. Duplicate of REQ-REC-1
    r4 = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(external_request_id="REQ-REC-1"),
    )
    assert r4.status_code == 200

    # 5. Rejected invalid payload
    r5 = client.post(
        "/api/webhooks/repair-requests",
        content=json.dumps({"external_request_id": "REQ-REC-BAD"}),
        headers={"Content-Type": "application/json"},
    )
    assert r5.status_code == 422

    metrics = client.get("/api/metrics").json()
    rec = metrics["reconciliation"]
    assert rec["total_incoming_requests"] == 5
    assert rec["assigned"] == 2
    assert rec["unassigned"] == 1
    assert rec["rejected"] == 1
    assert rec["merged_duplicates"] == 1
    assert rec["outcome_sum"] == rec["total_incoming_requests"]
    assert rec["is_reconciled"] is True
    assert rec["initial_auto_assigned"] == 1
    assert rec["initial_unassigned"] == 2
    assert metrics["pilot_metric"]["measured_assignments"] == 2
    assert metrics["pilot_metric"]["avg_seconds_to_assignment"] is not None


def test_11_concurrent_duplicate_requests_deduplicate_atomically(temp_db: Path) -> None:
    """Simultaneous identical external_request_id requests create 1 job and 1 MERGED_DUPLICATE."""
    app = create_app(db_path=temp_db)
    barrier = threading.Barrier(2)
    payload = _make_payload(external_request_id="REQ-CONCURRENT-DUP")

    def send_dup() -> tuple[int, dict[str, object]]:
        with TestClient(app) as thread_client:
            barrier.wait(timeout=5.0)
            resp = thread_client.post("/api/webhooks/repair-requests", json=payload)
            return resp.status_code, resp.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(send_dup)
        f2 = pool.submit(send_dup)
        s1, b1 = f1.result(timeout=10.0)
        s2, b2 = f2.result(timeout=10.0)

    assert sorted([s1, s2]) == [200, 201]
    assert sorted([b1["outcome"], b2["outcome"]]) == ["ASSIGNED", "MERGED_DUPLICATE"]
    assert b1["job_id"] == b2["job_id"]


def test_12_unmapped_valid_zip_and_dashboard_endpoints(client: TestClient) -> None:
    """Valid 5-digit ZIP outside zip_centroids routes to UNASSIGNED; dashboard HTML & job filters work."""
    out_of_area = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(external_request_id="REQ-OUT-ZIP", customer_zip="90210"),
    )
    assert out_of_area.status_code == 201
    assert out_of_area.json()["outcome"] == "UNASSIGNED"
    assert "zip_centroids" in out_of_area.json()["reason"]

    assigned = client.post(
        "/api/webhooks/repair-requests",
        json=_make_payload(external_request_id="REQ-FILTER-OK"),
    )
    assert assigned.status_code == 201

    dash = client.get("/")
    assert dash.status_code == 200
    assert "Simpo.ai" in dash.text

    assigned_jobs = client.get("/api/jobs?status=ASSIGNED").json()
    assert len(assigned_jobs) == 1
    assert assigned_jobs[0]["external_request_id"] == "REQ-FILTER-OK"

