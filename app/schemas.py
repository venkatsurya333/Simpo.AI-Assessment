"""Pydantic schemas for request validation and API responses."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _load_business_tz() -> tzinfo:
    """Load America/Chicago timezone, falling back to CST (-06:00) if tzdata is missing."""
    try:
        return ZoneInfo("America/Chicago")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=-6), name="CST")


BUSINESS_TZ = _load_business_tz()
ZIP_PATTERN = re.compile(r"^\d{5}$")


def parse_business_datetime(raw_value: str) -> datetime:
    """Parse an ISO-8601 timestamp with time component into naive Austin local time."""
    if not isinstance(raw_value, str):
        raise ValueError("preferred_start_time must be an ISO-8601 datetime string.")
    cleaned = raw_value.strip()
    if not cleaned or ("T" not in cleaned and " " not in cleaned):
        raise ValueError("preferred_start_time must include both date and time (e.g. '2026-12-10T10:00:00').")

    normalized = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 datetime '{raw_value}': {exc}") from exc

    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(BUSINESS_TZ).replace(tzinfo=None)
    return parsed.replace(microsecond=0)


class RepairRequestInput(BaseModel):
    """Incoming repair request webhook payload."""

    model_config = ConfigDict(extra="forbid")

    external_request_id: str = Field(..., min_length=1, max_length=100)
    customer_name: str = Field(..., min_length=1, max_length=120)
    appliance_type: str = Field(..., min_length=1, max_length=80)
    required_skill: str = Field(..., min_length=1, max_length=80)
    customer_zip: str = Field(..., min_length=5, max_length=5)
    preferred_start_time: str = Field(..., min_length=10, max_length=40)
    duration_minutes: int = Field(..., gt=0, le=480)

    @field_validator("external_request_id", "customer_name", "appliance_type")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        """Trim whitespace and reject blank strings."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank or whitespace only.")
        return cleaned

    @field_validator("required_skill")
    @classmethod
    def normalize_skill(cls, value: str) -> str:
        """Normalize skill strings for deterministic case-insensitive matching."""
        cleaned = value.strip().lower()
        if not cleaned:
            raise ValueError("required_skill cannot be blank.")
        return cleaned

    @field_validator("customer_zip")
    @classmethod
    def validate_zip(cls, value: str) -> str:
        """Ensure customer_zip is a 5-digit US ZIP code."""
        cleaned = value.strip()
        if not ZIP_PATTERN.match(cleaned):
            raise ValueError("customer_zip must be a 5-digit string (e.g. '78701').")
        return cleaned

    @field_validator("preferred_start_time")
    @classmethod
    def validate_start_time(cls, value: str) -> str:
        """Validate ISO-8601 datetime and normalize to YYYY-MM-DDTHH:MM:SS."""
        parsed = parse_business_datetime(value)
        return parsed.strftime("%Y-%m-%dT%H:%M:%S")

    @field_validator("duration_minutes", mode="before")
    @classmethod
    def reject_booleans(cls, value: Any) -> Any:
        """Reject boolean values that Python treats as int subclasses."""
        if isinstance(value, bool):
            raise ValueError("duration_minutes must be an integer, not a boolean.")
        return value


class ManualAssignRequest(BaseModel):
    """Manager manual assignment payload for an UNASSIGNED job."""

    technician_id: int = Field(..., gt=0)
    reason: str | None = Field(default=None, max_length=400)
    resolved_by: str = Field(default="Dispatch Manager", min_length=1, max_length=100)

    @field_validator("resolved_by")
    @classmethod
    def strip_resolved_by(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("resolved_by cannot be blank.")
        return cleaned


class WebhookResponse(BaseModel):
    """Response returned by POST /api/webhooks/repair-requests."""

    request_receipt_id: str
    external_request_id: str | None = None
    outcome: Literal["ASSIGNED", "UNASSIGNED", "REJECTED", "MERGED_DUPLICATE"]
    job_id: int | None = None
    assigned_technician_id: int | None = None
    assigned_technician_name: str | None = None
    distance_km: float | None = None
    reason: str
    duplicate_of_job_id: int | None = None
    processing_ms: float
