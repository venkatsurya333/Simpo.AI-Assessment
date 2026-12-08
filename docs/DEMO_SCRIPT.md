# 3-Minute Demo Script — Simpo.ai Field Dispatch Router

**Total Runtime:** 3:00  
**Preparation (before starting the timer):**
1. Start from a clean database so counts start at zero:
   ```powershell
   Remove-Item dispatch_router.db* -ErrorAction SilentlyContinue
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
2. Open the dashboard in a browser at `http://127.0.0.1:8000`.
3. Open a second terminal in `d:\Education\simpo` ready to send `sample_inputs/*.json` and run SQLite queries.

---

## 0:00–0:30 — Business Problem & System Overview

**Talk track:**
> "An appliance repair company handles around 50 incoming repair requests a day across 10 field technicians. Today, a dispatch manager manually inspects spreadsheets for skills, weekly shifts, existing bookings, and ZIP proximity before assigning each job—taking hours during peak mornings and risking double-bookings or dropped requests.
>
> Here is the **Simpo.ai Field Dispatch Router** running on FastAPI, SQLite, and a live operational dashboard. Right now the 10 seeded Austin technicians and their weekly availability are loaded from SQLite, and all request counts start at zero."

**Screen action:**
- Show the live dashboard at `http://127.0.0.1:8000` (all KPIs at `0`, `API Healthy · 10 Techs`, and the 10 technicians listed at the bottom).

---

## 0:30–1:35 — Normal Request & Successful SQL Assignment (Case A)

**Talk track:**
> "Let's send a normal weekday refrigerator repair request (`REQ-2026-1001`) in ZIP `78704` for Thursday at 10:00 AM via our webhook endpoint `POST /api/webhooks/repair-requests`. The router validates the payload, acquires a SQLite `BEGIN IMMEDIATE` transaction lock, filters technicians by `refrigeration` skill, Thursday shift coverage, and non-overlapping jobs, then ranks eligible technicians by Haversine mock ZIP distance, active workload, and lowest technician ID."

**Command to run:**
```powershell
curl.exe -s -X POST http://127.0.0.1:8000/api/webhooks/repair-requests `
  -H "Content-Type: application/json" `
  --data-binary "@sample_inputs/normal_request.json"
```

**Verify in SQL:**
```powershell
.\.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('dispatch_router.db'); c.row_factory=sqlite3.Row; print(dict(c.execute('SELECT id, external_request_id, status, assigned_technician_id, distance_km, decision_reason FROM jobs ORDER BY id DESC LIMIT 1;').fetchone()))"
```

**Expected output & dashboard check:**
- Response returns `201` with `outcome: "ASSIGNED"`, assigned to **Tech #2 (Carlos Mendez)** in `78704` (`distance_km: 0.0`).
- Refresh the dashboard: **Total Incoming = 1**, **Assigned = 1**, and the **Assigned Jobs** table shows the exact assignment reason.

---

## 1:35–2:30 — No-Match Exception & Competing Concurrent Requests (Cases B & C)

**Talk track:**
> "Next, let's test two critical failure modes. First, Case B: an `hvac_heat_pump` request on Sunday at 10:00 AM (`sample_inputs/no_match_request.json`). Neither of our two HVAC technicians works Sundays. Instead of failing silently, the router saves the job as `UNASSIGNED`, records the exact diagnostic reason, and opens a manager alert."

**Command (Case B — No Match):**
```powershell
curl.exe -s -X POST http://127.0.0.1:8000/api/webhooks/repair-requests `
  -H "Content-Type: application/json" `
  --data-binary "@sample_inputs/no_match_request.json"
```

**Talk track (Case C — Competing Requests):**
> "Now let's test Case C: two simultaneous overlapping requests (`competing_request_1.json` for Sunday 13:00–14:00 and `competing_request_2.json` for Sunday 13:30–14:30) where only Tech #8 (Devon Brooks) works Sunday refrigeration. Because both requests execute inside `BEGIN IMMEDIATE` transactions, SQLite serializes the writers: one wins Tech #8, and the second sees the overlapping booking and routes safely to the Manager Exception Queue."

**Command (Case C — Two Simultaneous Requests):**
```powershell
.\.venv\Scripts\python.exe -c "import httpx; from concurrent.futures import ThreadPoolExecutor; p1=open('sample_inputs/competing_request_1.json').read(); p2=open('sample_inputs/competing_request_2.json').read(); post=lambda b: httpx.post('http://127.0.0.1:8000/api/webhooks/repair-requests', content=b, headers={'Content-Type':'application/json'}).json(); res=list(ThreadPoolExecutor(2).map(post, [p1, p2])); print(res)"
```

**Optional quick demonstration of Case D (Duplicate) & Case E (Invalid):**
```powershell
curl.exe -s -X POST http://127.0.0.1:8000/api/webhooks/repair-requests -H "Content-Type: application/json" --data-binary "@sample_inputs/normal_request.json"
curl.exe -s -X POST http://127.0.0.1:8000/api/webhooks/repair-requests -H "Content-Type: application/json" --data-binary "@sample_inputs/invalid_request.json"
```

**Screen action:**
- Click **Refresh Data** on the dashboard. Show the **Manager Exception Queue** displaying both unassigned jobs with failure reasons and the **Assign Technician** dropdown (where Tech #8 is marked `[CONFLICT: busy slot]` for the overlapping Sunday slot).

---

## 2:30–3:00 — SQL Outcome Counts & Input Reconciliation

**Talk track:**
> "Finally, every single webhook request—including duplicates and invalid 422 rejections—is accounted for in SQLite `request_events`. Let's run the exact SQL reconciliation query directly against the database and compare it to the dashboard."

**Exact SQL reconciliation query to run:**
```sql
SELECT
    COUNT(*) AS total_incoming_requests,
    SUM(CASE WHEN final_outcome = 'ASSIGNED' THEN 1 ELSE 0 END) AS assigned,
    SUM(CASE WHEN final_outcome = 'UNASSIGNED' THEN 1 ELSE 0 END) AS unassigned,
    SUM(CASE WHEN final_outcome = 'REJECTED' THEN 1 ELSE 0 END) AS rejected,
    SUM(CASE WHEN final_outcome = 'MERGED_DUPLICATE' THEN 1 ELSE 0 END) AS merged_duplicates,
    CASE
        WHEN COUNT(*) =
             SUM(CASE WHEN final_outcome = 'ASSIGNED' THEN 1 ELSE 0 END)
           + SUM(CASE WHEN final_outcome = 'UNASSIGNED' THEN 1 ELSE 0 END)
           + SUM(CASE WHEN final_outcome = 'REJECTED' THEN 1 ELSE 0 END)
           + SUM(CASE WHEN final_outcome = 'MERGED_DUPLICATE' THEN 1 ELSE 0 END)
        THEN 'RECONCILED'
        ELSE 'MISMATCH'
    END AS reconciliation_status
FROM request_events;
```

**PowerShell command to execute the exact SQL query above:**
```powershell
.\.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('dispatch_router.db'); c.row_factory=sqlite3.Row; q='''SELECT COUNT(*) AS total_incoming_requests, SUM(CASE WHEN final_outcome='ASSIGNED' THEN 1 ELSE 0 END) AS assigned, SUM(CASE WHEN final_outcome='UNASSIGNED' THEN 1 ELSE 0 END) AS unassigned, SUM(CASE WHEN final_outcome='REJECTED' THEN 1 ELSE 0 END) AS rejected, SUM(CASE WHEN final_outcome='MERGED_DUPLICATE' THEN 1 ELSE 0 END) AS merged_duplicates FROM request_events;'''; print(dict(c.execute(q).fetchone()))"
```

**Closing line:**
> "Zero silent drops, zero double-bookings under concurrent requests, sub-second automated routing, and a clear manager handoff queue. Thank you."
