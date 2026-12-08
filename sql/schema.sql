-- Simpo.ai Field Dispatch Router - SQLite Schema
-- Normalized relational schema for technician routing, exception handling, and full request reconciliation.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS zip_centroids (
    zip_code TEXT PRIMARY KEY,
    city TEXT NOT NULL,
    state TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    is_mock INTEGER NOT NULL DEFAULT 1 CHECK (is_mock IN (0, 1)),
    notes TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS technicians (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    home_zip TEXT NOT NULL REFERENCES zip_centroids(zip_code),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS technician_skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    technician_id INTEGER NOT NULL REFERENCES technicians(id) ON DELETE CASCADE,
    skill TEXT NOT NULL,
    UNIQUE (technician_id, skill)
);

CREATE TABLE IF NOT EXISTS technician_availability (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    technician_id INTEGER NOT NULL REFERENCES technicians(id) ON DELETE CASCADE,
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 6), -- 0 = Monday .. 6 = Sunday
    start_time TEXT NOT NULL, -- HH:MM 24-hour local business time
    end_time TEXT NOT NULL,   -- HH:MM 24-hour local business time
    CHECK (start_time < end_time),
    UNIQUE (technician_id, day_of_week, start_time, end_time)
);

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    external_request_id TEXT NOT NULL UNIQUE,
    customer_name TEXT NOT NULL,
    appliance_type TEXT NOT NULL,
    required_skill TEXT NOT NULL,
    customer_zip TEXT NOT NULL,
    requested_start TEXT NOT NULL, -- YYYY-MM-DDTHH:MM:SS (business local time)
    requested_end TEXT NOT NULL,   -- YYYY-MM-DDTHH:MM:SS (business local time)
    duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
    status TEXT NOT NULL CHECK (status IN ('ASSIGNED', 'UNASSIGNED')),
    assigned_technician_id INTEGER NULL REFERENCES technicians(id),
    assignment_method TEXT NULL CHECK (assignment_method IN ('AUTO', 'MANUAL')),
    distance_km REAL NULL,
    decision_reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    assigned_at TEXT NULL
);

CREATE TABLE IF NOT EXISTS request_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_receipt_id TEXT NOT NULL UNIQUE,
    external_request_id TEXT NULL,
    job_id INTEGER NULL REFERENCES jobs(id) ON DELETE SET NULL,
    initial_outcome TEXT NOT NULL CHECK (initial_outcome IN ('ASSIGNED', 'UNASSIGNED', 'REJECTED', 'MERGED_DUPLICATE')),
    final_outcome TEXT NOT NULL CHECK (final_outcome IN ('ASSIGNED', 'UNASSIGNED', 'REJECTED', 'MERGED_DUPLICATE')),
    outcome_reason TEXT NOT NULL,
    raw_payload TEXT NOT NULL,
    received_at TEXT NOT NULL,
    processed_at TEXT NOT NULL,
    processing_ms REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS manager_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL UNIQUE REFERENCES jobs(id) ON DELETE CASCADE,
    alert_type TEXT NOT NULL DEFAULT 'NO_ELIGIBLE_TECHNICIAN',
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'RESOLVED')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    resolved_at TEXT NULL,
    resolved_by TEXT NULL,
    resolution_note TEXT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_tech_window
    ON jobs (assigned_technician_id, status, requested_start, requested_end);
CREATE INDEX IF NOT EXISTS idx_jobs_status
    ON jobs (status);
CREATE INDEX IF NOT EXISTS idx_events_final_outcome
    ON request_events (final_outcome);
CREATE INDEX IF NOT EXISTS idx_events_external_id
    ON request_events (external_request_id);
CREATE INDEX IF NOT EXISTS idx_alerts_status
    ON manager_alerts (status);
CREATE INDEX IF NOT EXISTS idx_tech_skills_skill
    ON technician_skills (skill);
