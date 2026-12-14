"""Request bodies. ``extra='forbid'`` everywhere: unexpected fields (e.g. patient names) are rejected."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginIn(Strict):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class SignupIn(Strict):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=200, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=8, max_length=200)


class SmsSimulateIn(Strict):
    facilityId: str
    text: str = Field(min_length=1, max_length=480)


class StockEventIn(Strict):
    facilityId: str
    type: Literal["count", "receive", "use", "transfer_out", "transfer_in", "waste", "quarantine", "unquarantine"]
    qty: int = Field(ge=0, le=9999)
    product: str | None = None
    batchId: str | None = None
    lot: str | None = Field(default=None, max_length=20)
    expiry: date | None = None
    occurredAt: datetime | None = None
    idempotencyKey: str | None = Field(default=None, max_length=120)


class TransferIn(Strict):
    donorId: str
    receiverId: str
    product: str = "PSV"
    qty: int = Field(gt=0, le=9999)
    batchId: str | None = None


class DemandIn(Strict):
    pEnvenomed: float | None = Field(default=None, ge=0, le=1)
    vialsPerCase: float | None = Field(default=None, gt=0, le=200)


class Reading(Strict):
    at: datetime
    tempC: float = Field(ge=-60, le=80)


class TemperatureIn(Strict):
    facilityId: str
    readings: list[Reading] = Field(min_length=1, max_length=2000)


class Dose(Strict):
    vials: int = Field(gt=0, le=200)
    product: str | None = None
    batchId: str | None = None
    adverseReaction: bool = False


class CaseIn(Strict):
    """Anonymous case record for logistics & surveillance (§15). No names, no phone numbers."""
    facilityId: str
    biteTime: datetime | None = None
    arrivalTime: datetime | None = None
    syndrome: Literal["none", "local", "neurotoxic", "haemotoxic", "renal", "mixed", "unknown"] = "unknown"
    severity: Literal["red", "amber", "green"] = "amber"
    outcome: Literal["recovered", "disability", "referred", "died", "lama", "pending"] = "pending"
    ventilator: bool = False
    dialysis: bool = False
    doses: list[Dose] = Field(default_factory=list, max_length=50)


class FeedbackIn(Strict):
    facilityId: str


class FacilityIn(Strict):
    id: str = Field(pattern=r"^[A-Za-z0-9-]{2,20}$")
    name: str
    district: str
    province: str = ""
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    type: Literal["central_store", "provincial_store", "hospital", "stc", "phc", "health_post"] = "stc"
    coldChain: bool = False
    ventilator: bool = False
    dialysis: bool = False
    minReserve: int = Field(default=10, ge=0)
    phone: str = ""


class SenderIn(Strict):
    phone: str = Field(min_length=5, max_length=30)
    facilityId: str
    reporterId: str


class RoleIn(Strict):
    role: Literal["viewer", "reporter", "facility_incharge", "provincial_officer", "national_admin", "researcher"]
    facilityId: str | None = None
    province: str | None = None
