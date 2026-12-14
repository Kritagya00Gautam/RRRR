"""Settings from environment variables (12-factor; no secrets in code)."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    # demo = seed a SIMULATED network and allow the SMS simulator endpoint
    demo: bool = field(default_factory=lambda: _bool("BISH_DEMO", True))
    secret: str = field(default_factory=lambda: os.getenv("BISH_SECRET") or secrets.token_urlsafe(32))
    secret_from_env: bool = field(default_factory=lambda: bool(os.getenv("BISH_SECRET")))
    token_ttl_minutes: int = field(default_factory=lambda: int(os.getenv("BISH_TOKEN_TTL_MIN", "480")))
    data_dir: str | None = field(default_factory=lambda: os.getenv("BISH_DATA_DIR") or None)
    cors_origins: tuple[str, ...] = field(default_factory=lambda: tuple(
        o.strip() for o in os.getenv("BISH_CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()))
    forecast_on_startup: bool = field(default_factory=lambda: _bool("BISH_FORECAST_ON_STARTUP", True))
    forecast_months: int = field(default_factory=lambda: int(os.getenv("BISH_FORECAST_MONTHS", "12")))
    sim_districts: int = field(default_factory=lambda: int(os.getenv("BISH_SIM_DISTRICTS", "30")))
    sim_start_year: int = field(default_factory=lambda: int(os.getenv("BISH_SIM_START_YEAR", "2015")))
    # Vial-demand parameters MUST come from the national guideline / local records.
    # These defaults are placeholders and are editable via the API.
    p_envenomed: float = field(default_factory=lambda: float(os.getenv("BISH_P_ENVENOMED", "0.5")))
    vials_per_case: float = field(default_factory=lambda: float(os.getenv("BISH_VIALS_PER_CASE", "10")))
    min_initial_course: int = field(default_factory=lambda: int(os.getenv("BISH_MIN_INITIAL_COURSE", "10")))
    public_rate_per_min: int = field(default_factory=lambda: int(os.getenv("BISH_PUBLIC_RATE_PER_MIN", "60")))
    demo_password: str = field(default_factory=lambda: os.getenv("BISH_DEMO_PASSWORD", "bish-demo-2026"))
