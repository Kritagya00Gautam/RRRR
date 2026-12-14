"""Core domain types shared by every module."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import Enum


class DataSource(str, Enum):
    """Every number in Bish carries its provenance (design principle P5)."""

    REAL = "real"
    SIMULATED = "simulated"
    ESTIMATED = "estimated"
    MODELLED = "modelled"


class Formulation(str, Enum):
    LIQUID = "liquid"            # 2–8 °C, never frozen
    LYOPHILISED = "lyophilised"  # < 25 °C


class Freshness(str, Enum):
    VERIFIED = "verified"  # < 24 h
    RECENT = "recent"      # 24–72 h
    STALE = "stale"        # > 72 h
    UNKNOWN = "unknown"    # never verified


VERIFIED_HOURS = 24
STALE_HOURS = 72


def freshness_of(last_verified_at: datetime | None, now: datetime) -> Freshness:
    if last_verified_at is None:
        return Freshness.UNKNOWN
    age_h = (now - last_verified_at).total_seconds() / 3600
    if age_h < VERIFIED_HOURS:
        return Freshness.VERIFIED
    if age_h <= STALE_HOURS:
        return Freshness.RECENT
    return Freshness.STALE


def hours_since(ts: datetime | None, now: datetime) -> float:
    if ts is None:
        return float("inf")
    return max(0.0, (now - ts).total_seconds() / 3600)


@dataclass(frozen=True)
class Product:
    code: str                       # short SMS code, e.g. "PSV"
    name: str
    formulation: Formulation
    target_species: frozenset[str]  # e.g. {"Daboia russelii", "Naja naja", ...}
    valency: str = "polyvalent"
    manufacturer: str = ""

    @property
    def storage_range_c(self) -> tuple[float, float]:
        if self.formulation is Formulation.LIQUID:
            return (2.0, 8.0)
        return (-50.0, 25.0)

    def covers(self, species: frozenset[str] | set[str]) -> bool:
        return set(species) <= self.target_species


@dataclass(frozen=True)
class Batch:
    id: str
    product_code: str
    lot_number: str
    expiry_date: date | None  # None = unknown (e.g. an un-batched "AV 12" count)

    def days_to_expiry(self, today: date) -> int | None:
        return None if self.expiry_date is None else (self.expiry_date - today).days

    def is_expired(self, today: date) -> bool:
        return self.expiry_date is not None and self.expiry_date <= today


@dataclass(frozen=True)
class Facility:
    id: str
    name: str
    district_code: str
    lat: float
    lon: float
    type: str = "stc"
    province: str = ""
    cold_chain_2_8c: bool = False
    has_ventilator: bool = False
    has_dialysis: bool = False
    min_reserve_vials: int = 10
    default_product: str = "PSV"
    phone: str = ""
    open_24h: bool = True
    opening_hours: tuple[int, int] | None = None  # (open_hour, close_hour) when not 24 h

    def is_open(self, at: datetime) -> bool:
        if self.open_24h or self.opening_hours is None:
            return True
        start, end = self.opening_hours
        return start <= at.hour < end

    def can_store(self, product: Product) -> bool:
        return product.formulation is Formulation.LYOPHILISED or self.cold_chain_2_8c


@dataclass
class Catalog:
    """Products and batches known to the system."""

    products: dict[str, Product] = field(default_factory=dict)
    batches: dict[str, Batch] = field(default_factory=dict)

    def add_product(self, p: Product) -> Product:
        self.products[p.code] = p
        return p

    def add_batch(self, b: Batch) -> Batch:
        if b.product_code not in self.products:
            raise KeyError(f"unknown product {b.product_code!r}")
        existing = self.batches.get(b.id)
        if existing and existing != b:
            raise ValueError(f"batch {b.id!r} already registered with different data")
        self.batches[b.id] = b
        return b

    def batch_for(self, product_code: str, lot_number: str, expiry: date | None) -> Batch:
        """Find or register a batch by (product, lot)."""
        bid = f"{product_code}:{lot_number}"
        if bid in self.batches:
            return self.batches[bid]
        return self.add_batch(Batch(bid, product_code, lot_number, expiry))

    def unbatched(self, product_code: str) -> Batch:
        """Pseudo-batch for vials counted without a lot (expiry unknown)."""
        bid = f"{product_code}:UNBATCHED"
        if bid not in self.batches:
            self.add_batch(Batch(bid, product_code, "UNBATCHED", None))
        return self.batches[bid]


def month_end(d: date) -> date:
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return nxt - timedelta(days=1)
