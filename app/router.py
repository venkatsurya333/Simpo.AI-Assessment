"""FastAPI REST endpoints for repair webhook ingestion, manager queue, metrics, and health."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from app import services
from app.schemas import ManualAssignRequest, RepairRequestInput, WebhookResponse

router = APIRouter()


def _db_path_from_request(request: Request) -> Path | None:
    return getattr(request.app.state, "db_path", None)


@router.get("/health")
def health_check(request: Request) -> JSONResponse:
    """Report application and SQLite database readiness."""
    db_path = _db_path_from_request(request)
    try:
        payload = services.get_health(db_path=db_path)
    except Exception as exc:  # pragma: no cover - defensive runtime check
        return JSONResponse(
            status_code=503,
            content={"status": "error", "database": "unavailable", "detail": str(exc)},
        )
    status_code = 200 if payload["status"] == "ok" else 503
    return JSONResponse(status_code=status_code, content=payload)


@router.post(
    "/api/webhooks/repair-requests",
    response_model=WebhookResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": RepairRequestInput.model_json_schema(),
                }
            },
        }
    },
)
async def receive_repair_request(request: Request) -> JSONResponse:
    """Ingest a repair request webhook, validate, deduplicate, and dispatch or escalate."""
    raw_bytes = await request.body()
    raw_body = raw_bytes.decode("utf-8", errors="replace")
    db_path = _db_path_from_request(request)

    status_code, response_model = services.process_repair_request(
        raw_body=raw_body,
        db_path=db_path,
    )
    return JSONResponse(status_code=status_code, content=response_model.model_dump())


@router.get("/api/jobs")
def get_jobs(
    request: Request,
    status: str | None = Query(default=None, pattern="^(ASSIGNED|UNASSIGNED|assigned|unassigned)$"),
    technician_id: int | None = Query(default=None, gt=0),
) -> list[dict[str, Any]]:
    """List jobs stored in SQLite with optional status or technician filters."""
    return services.list_jobs(
        status=status,
        technician_id=technician_id,
        db_path=_db_path_from_request(request),
    )


@router.get("/api/technicians")
def get_technicians(request: Request) -> list[dict[str, Any]]:
    """List all seeded technicians, skills, weekly availability, and active assignments."""
    return services.list_technicians(db_path=_db_path_from_request(request))


@router.get("/api/manager/queue")
def get_manager_queue(request: Request) -> list[dict[str, Any]]:
    """Return all UNASSIGNED jobs requiring manual manager assignment."""
    return services.get_manager_queue(db_path=_db_path_from_request(request))


@router.post("/api/manager/jobs/{job_id}/assign")
def manual_assign_job(
    job_id: int,
    payload: ManualAssignRequest,
    request: Request,
) -> dict[str, Any]:
    """Manually assign an UNASSIGNED job to a chosen technician."""
    db_path = _db_path_from_request(request)
    try:
        return services.assign_job_manually(job_id=job_id, payload=payload, db_path=db_path)
    except services.JobNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except services.TechnicianNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except services.ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/api/metrics")
def get_metrics(request: Request) -> dict[str, Any]:
    """Return SQL-backed input reconciliation totals, pilot metric timing, and event log."""
    return services.get_metrics(db_path=_db_path_from_request(request))
