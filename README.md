# Simpo.ai — Field Dispatch Router (Option 2 MVP)

A transaction-safe appliance repair dispatch router built with **Python**, **FastAPI**, **SQLite**, **vanilla HTML/CSS/JavaScript**, and **Pytest**.

Every incoming repair webhook is validated, deduplicated, deterministically matched or escalated to a manager exception queue, and persisted in SQLite so that **100% of incoming requests reconcile to a single final outcome**.

## Demo Video

> **[PLACEHOLDER — Demo Video Not Yet Recorded]**  
> Replace this placeholder with your actual Loom or YouTube walkthrough URL once recorded following [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

---

## Scope & Synthetic Data Disclosures

- **SQL-Modeled Availability:** As permitted by the assignment specification, technician availability is modeled in SQL (`technician_availability` recurring weekly shifts in `America/Chicago` business time) rather than integrating an external Google Calendar API.
- **Synthetic Test Data & Mock Coordinates:** All 10 seeded technicians, sample customer names, and `zip_centroids` entries (Austin, TX `787xx`) are fictional mock data. Distances are calculated via the Haversine formula between mock ZIP centroids (`is_mock = 1`) and **must not be represented as real-world driving distances**.
- **Pilot Baseline Disclosure:** The 4-hour manual assignment baseline referenced in the Pilot Pack (`docs/pilot_pack.pdf`) and `/api/metrics` is an **assumed benchmark from the assignment specification**, not measured historical business data.

---

## Architecture & Project Structure

```text
simpo/
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI app factory, lifespan DB init, static dashboard serving
│   ├── database.py      # SQLite connections, WAL mode, BEGIN IMMEDIATE transaction manager
│   ├── models.py        # Immutable domain dataclasses for matching
│   ├── schemas.py       # Pydantic v2 input validation and response models
│   ├── matching.py      # Skill, availability, overlap, Haversine, and ranking logic
│   ├── services.py      # Atomic dispatch, deduplication, rejection logging, manual override
│   └── router.py        # REST endpoints
├── static/
│   ├── index.html       # Responsive dispatch dashboard
│   ├── style.css        # Clean operational stylesheet
│   └── app.js           # Live API integration & manual assignment workflow
├── sql/
│   ├── schema.sql       # Normalized 7-table SQLite schema + indexes
│   └── seed.sql         # 12 mock Austin ZIP centroids + 10 seeded technicians
├── sample_inputs/
│   ├── normal_request.json
│   ├── no_match_request.json
│   ├── competing_request_1.json
│   ├── competing_request_2.json
│   └── invalid_request.json
├── scripts/
│   └── generate_pilot_pack.py  # Reproducible generator for docs/pilot_pack.pdf
├── tests/
│   ├── conftest.py
│   └── test_dispatch.py # 12 automated tests covering matching, exceptions, concurrency, reconciliation
├── docs/
│   ├── DEMO_SCRIPT.md   # Timed 3-minute demo script with exact SQL queries
│   └── pilot_pack.pdf   # Two-page Pilot Pack (Workflow/Metric + Frontline Staff Guide)
├── requirements.txt
├── .gitignore
└── README.md
```

### Database Schema (7 Normalized Tables)

1. `zip_centroids` — Mock Austin `787xx` coordinates (`is_mock = 1`) for Haversine proximity calculation.
2. `technicians` — 10 seeded technicians (`id`, `name`, `home_zip`, `active`).
3. `technician_skills` — Normalized skill tags per technician (`refrigeration`, `laundry`, `dishwasher`, `cooking_oven`, `microwave`, `hvac_heat_pump`).
4. `technician_availability` — Recurring weekly shifts (`day_of_week` `0..6`, `start_time`, `end_time`).
5. `jobs` — Dispatched and unassigned repair jobs (`status` in `ASSIGNED | UNASSIGNED`, `assignment_method` in `AUTO | MANUAL`, `decision_reason`, `assigned_at`).
6. `request_events` — Immutable audit trail of every HTTP webhook receipt (`initial_outcome`, `final_outcome`, `raw_payload`, `received_at`, `processing_ms`).
7. `manager_alerts` — Open/resolved alerts linked 1-to-1 with `UNASSIGNED` jobs.

---

## Matching Algorithm & Tie-Breaking Logic

All matching and booking executes inside a single SQLite `BEGIN IMMEDIATE` transaction (`app/matching.py` & `app/services.py`):

1. **Skill Filter:** Keep only active technicians possessing `LOWER(required_skill)` in `technician_skills`.
2. **Weekly Availability Window:** Keep technicians whose recurring shift on `requested_start.weekday()` fully contains `[requested_start, requested_start + duration_minutes]` on the same calendar day (`shift_start <= req_start` and `req_end <= shift_end`).
3. **Overlap Exclusion:** Exclude any technician with an existing `ASSIGNED` job where intervals intersect under half-open interval logic (`existing_start < requested_end AND existing_end > requested_start`), allowing back-to-back appointments (e.g., `10:00–11:00` followed by `11:00–12:00`).
4. **ZIP-Centroid Proximity:** Compute great-circle distance in kilometers (`R = 6371.0 km`) between the customer's ZIP centroid and each eligible technician's `home_zip` centroid using the Haversine formula.
5. **Deterministic Ranking & Tie-Breaking:** Sort eligible candidates by the tuple:
   - `distance_km ASC` (shortest synthetic ZIP distance first)
   - `active_workload ASC` (count of currently `ASSIGNED` jobs per technician)
   - `technician_id ASC` (lowest integer technician ID as final deterministic tie-breaker)
6. **Atomic Assignment or Exception Escalation:** Assign the top candidate (`ASSIGNED`) or persist the job as `UNASSIGNED` with a diagnostic failure reason and an `OPEN` row in `manager_alerts`.

---

## REST API & Input Reconciliation

### Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/webhooks/repair-requests` | Ingest, validate, deduplicate, and route a repair request |
| `GET` | `/api/jobs` | List jobs (optional `?status=ASSIGNED\|UNASSIGNED` and `?technician_id=...`) |
| `GET` | `/api/technicians` | List seeded technicians, skills, shifts, and booked slots |
| `GET` | `/api/manager/queue` | List `UNASSIGNED` jobs with open alerts and per-tech candidate diagnostics |
| `POST` | `/api/manager/jobs/{job_id}/assign` | Manually assign an `UNASSIGNED` job (`409` if slot overlaps) |
| `GET` | `/api/metrics` | SQL reconciliation totals, job breakdown, pilot metric timing, recent events |
| `GET` | `/health` | Verify SQLite connection and required schema tables |

### Webhook Payload Example

```json
{
  "external_request_id": "REQ-2026-1001",
  "customer_name": "Alice Thornton",
  "appliance_type": "French Door Refrigerator",
  "required_skill": "refrigeration",
  "customer_zip": "78704",
  "preferred_start_time": "2026-12-10T10:00:00",
  "duration_minutes": 90
}
```

### SQL Input Reconciliation Proof

Every incoming HTTP request writes exactly one row to `request_events` with `final_outcome IN ('ASSIGNED', 'UNASSIGNED', 'REJECTED', 'MERGED_DUPLICATE')`:

```sql
SELECT
    COUNT(*) AS total_incoming_requests,
    COALESCE(SUM(CASE WHEN final_outcome = 'ASSIGNED' THEN 1 ELSE 0 END), 0) AS assigned,
    COALESCE(SUM(CASE WHEN final_outcome = 'UNASSIGNED' THEN 1 ELSE 0 END), 0) AS unassigned,
    COALESCE(SUM(CASE WHEN final_outcome = 'REJECTED' THEN 1 ELSE 0 END), 0) AS rejected,
    COALESCE(SUM(CASE WHEN final_outcome = 'MERGED_DUPLICATE' THEN 1 ELSE 0 END), 0) AS merged_duplicates
FROM request_events;
```

When a manager manually assigns a previously `UNASSIGNED` job, `initial_outcome` remains `'UNASSIGNED'` (preserving auto-dispatch audit history) while `final_outcome` updates to `'ASSIGNED'`, keeping the reconciliation equation balanced and synchronized with `jobs.status`.

---

## Setup, Startup & Testing

### 1. Create Virtual Environment & Install Dependencies (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Run the Application

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open:
- **Dashboard:** `http://127.0.0.1:8000`
- **Interactive API Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/health`

### 3. Run Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Engineering & AI Log

### Tools Used and Purposes
- **Antigravity AI Coding Assistant:** Assisted with modular project scaffolding, SQLite schema/seed generation, FastAPI service structure, frontend dashboard markup, ReportLab PDF scripting, and Pytest test-case authoring.
- **Python 3.13.7, FastAPI & Pydantic v2:** REST API, schema validation, static file serving.
- **SQLite (`sqlite3` stdlib):** Persistent storage, WAL journaling, and `BEGIN IMMEDIATE` write-lock serialization.
- **Pytest + FastAPI `TestClient` (`httpx`):** Automated regression and multi-threaded concurrency testing.
- **ReportLab & PyMuPDF (`pymupdf`):** Generated `docs/pilot_pack.pdf` and rendered both pages to PNGs for visual layout verification.

### Actual AI-Generated Contributions
- Generated the normalized 7-table schema (`sql/schema.sql`) and Austin mock seed data (`sql/seed.sql`).
- Implemented the matching pipeline (`app/matching.py`), transaction-locked dispatch orchestration (`app/services.py`), FastAPI endpoints (`app/router.py`), responsive dashboard (`static/`), and 12 automated tests (`tests/test_dispatch.py`).
- Wrote the Pilot Pack generator (`scripts/generate_pilot_pack.py`) and timed demo script (`docs/DEMO_SCRIPT.md`).

### Genuinely Evaluated and Rejected Code Examples

#### 1. Rejected: Automatic FastAPI `Body` Model Binding on the Webhook Endpoint
**Rejected pattern:**
```python
@router.post("/api/webhooks/repair-requests")
async def receive_repair_request(payload: RepairRequestInput):
    return services.dispatch(payload)
```
**Why it was rejected:** FastAPI validates Pydantic parameters *before* the route handler runs and raises `RequestValidationError` directly to the framework's default 422 handler. That would prevent malformed JSON or missing-field payloads from ever reaching `services.process_repair_request()`, silently dropping incoming requests without inserting a `REJECTED` row in `request_events` and breaking the input reconciliation invariant.  
**Chosen replacement:** `app/router.py` reads `await request.body()` directly inside the route, validates inside `services.process_repair_request()` so malformed JSON and validation errors are persisted as `REJECTED` in SQLite, and attaches `openapi_extra` so Swagger UI still renders the full `RepairRequestInput` schema.

#### 2. Rejected: Python `sqlite3` Default Implicit Transaction Mode (`isolation_level=""`)
**Rejected pattern:**
```python
conn = sqlite3.connect(db_path, check_same_thread=False)
# Default isolation_level="" leaves SELECT outside a transaction and starts DEFERRED on DML
```
**Why it was rejected:** Under concurrent competing requests (Case C), `DEFERRED` transactions allow two threads to read the same technician's empty slot under a `SHARED` read lock and then collide when upgrading to a `RESERVED` write lock, risking `OperationalError: database is locked` without honoring `busy_timeout` as cleanly as upfront write serialization.  
**Chosen replacement:** `app/database.py` opens connections with `isolation_level=None`, `PRAGMA busy_timeout = 10000`, WAL mode, and an explicit `immediate_transaction()` context manager executing `BEGIN IMMEDIATE` before reading availability or overlapping jobs.

### Architecture & Database Design Decisions
- **Dual-Outcome Tracking (`initial_outcome` + `final_outcome`) on `request_events`:** Preserves immutable initial auto-routing telemetry (`AUTO` vs `UNASSIGNED`) while updating `final_outcome` when a manager manually resolves an alert, ensuring `request_events` totals stay consistent with `jobs.status`.
- **Half-Open Interval Overlap Check:** Using `existing_start < requested_end AND existing_end > requested_start` prevents overlap conflicts while permitting exact back-to-back appointments (verified in `test_5`).
- **Manual Assignment Safety Guard:** Managers are allowed to override skill or off-shift gaps for emergency coverage, while physical time-slot overlap remains strictly blocked with HTTP `409 Conflict` (`test_9`).

### Real Bug Encountered & Verified Fix
- **Failure observed:** On the initial `pytest -v` run inside the newly created Windows `.venv`, test collection failed immediately with:
  ```text
  zoneinfo._common.ZoneInfoNotFoundError: 'No time zone found with key America/Chicago'
  ```
  because Windows Python does not bundle IANA timezone tables in the standard library unless `tzdata` is installed.
- **Fix applied:** Added `tzdata==2026.3` to `requirements.txt` and installed it into `.venv`, and added a defensive `_load_business_tz()` helper in `app/schemas.py` that falls back to fixed `CST (-06:00)` if `tzdata` is absent.
- **Verification:** Re-running `.\.venv\Scripts\python.exe -m pytest -v` passed all tests cleanly, including the multi-threaded `threading.Barrier` concurrency tests (`test_8` and `test_11`).
