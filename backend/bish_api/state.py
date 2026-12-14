"""Application state: one process-wide container around the bish_core objects.

Modular-monolith storage for the hackathon/pilot: everything lives in memory
behind a single re-entrant lock and is snapshotted to ``BISH_DATA_DIR`` after
every write (see persistence.py). The ledger stays append-only, so moving to
Postgres later means swapping this container, not the business logic.
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

import pandas as pd

from bish_core.domain import Catalog, DataSource, Facility
from bish_core.ledger import Ledger
from bish_core.locator import LocatorConfig
from bish_core.simulator import default_catalog, simulate_network, simulate_panel
from bish_core.sms_handler import Sender, SmsHandler
from bish_core.transfers import TransferService

from .config import Settings
from .gateway import Notifier, OutboxGateway
from .security import User, hash_password

log = logging.getLogger("bish")

GAZETTEER = {
    "Tikapur": (28.528, 81.118), "Lamki": (28.628, 81.2), "Dhangadhi": (28.7, 80.59),
    "Bharatpur": (27.683, 84.434), "Ratnanagar": (27.618, 84.508), "Nepalgunj": (28.05, 81.617),
    "Butwal": (27.7, 83.448), "Birgunj": (27.012, 84.877), "Janakpur": (26.729, 85.925),
    "Biratnagar": (26.455, 87.273), "Dharan": (26.812, 87.283), "Damak": (26.66, 87.7),
    "Rajbiraj": (26.541, 86.749), "Gulariya": (28.206, 81.35), "Mahendranagar": (28.963, 80.178),
    "Tulsipur": (28.131, 82.297), "Pokhara": (28.21, 83.985), "Dadeldhura": (29.298, 80.58),
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@dataclass
class ForecastState:
    status: str = "idle"           # idle | running | ready | failed | unavailable
    error: str | None = None
    run: object | None = None      # bish_core.forecast.pipeline.ForecastRun
    payload: dict | None = None    # cached JSON for /forecast
    computed_at: datetime | None = None


@dataclass
class AppState:
    settings: Settings
    catalog: Catalog
    facilities: dict[str, Facility]
    ledger: Ledger
    transfers: TransferService
    users: dict[str, User] = field(default_factory=dict)
    senders: dict[str, Sender] = field(default_factory=dict)
    panel: pd.DataFrame | None = None
    data_source: DataSource = DataSource.REAL
    demand: dict = field(default_factory=dict)
    sms_log: deque = field(default_factory=lambda: deque(maxlen=500))
    review_queue: deque = field(default_factory=lambda: deque(maxlen=500))
    cases: list = field(default_factory=list)
    feedback: dict = field(default_factory=dict)      # facility_id -> {"shown": n, "didnt_have_it": n}
    forecast: ForecastState = field(default_factory=ForecastState)
    lock: threading.RLock = field(default_factory=threading.RLock)
    gateway: OutboxGateway = field(default_factory=OutboxGateway)
    clock: object = utcnow

    def __post_init__(self) -> None:
        self.notifier = Notifier(self.gateway)
        self.rebuild_sms_handler()

    def now(self) -> datetime:
        return self.clock()

    def locator_config(self) -> LocatorConfig:
        return LocatorConfig(min_initial_course=self.settings.min_initial_course)

    def rebuild_sms_handler(self) -> None:
        self.sms = SmsHandler(self.ledger, self.facilities, self.senders, gazetteer=GAZETTEER,
                              locator_config=self.locator_config(), data_source=self.data_source)

    def phone_for(self, facility_id: str) -> str | None:
        for phone, s in self.senders.items():
            if s.facility_id == facility_id:
                return phone
        return None


def _demo_users(settings: Settings, facilities: dict[str, Facility], stockout: str | None) -> dict[str, User]:
    pw = hash_password(settings.demo_password)
    users = {
        "admin@bish.demo": User("admin@bish.demo", "National admin", "national_admin", pw),
        "officer@bish.demo": User("officer@bish.demo", "Provincial officer", "provincial_officer", pw),
        "researcher@bish.demo": User("researcher@bish.demo", "Researcher", "researcher", pw),
    }
    if stockout:
        users["incharge@bish.demo"] = User("incharge@bish.demo", "Facility in-charge", "facility_incharge", pw,
                                           facility_id=stockout)
    return users


def build_state(settings: Settings | None = None, now: datetime | None = None) -> AppState:
    from . import persistence

    settings = settings or Settings()
    now = now or utcnow()

    if settings.data_dir:
        loaded = persistence.load(settings)
        if loaded is not None:
            log.info("Loaded state snapshot from %s", settings.data_dir)
            return loaded

    if settings.demo:
        log.warning("BISH_DEMO=1: seeding a SIMULATED network. Every stock figure is labelled 'simulated'.")
        first_month = pd.Timestamp(now.year, now.month, 1)
        panel = simulate_panel(n_districts=settings.sim_districts, start_year=settings.sim_start_year,
                               end_year=now.year)
        panel = panel[panel["date"] < first_month].reset_index(drop=True)
        net = simulate_network(panel, now)
        transfers = TransferService(net.ledger, net.facilities, data_source=DataSource.SIMULATED)
        senders = {f"+977-SIM-{fid}": Sender(fid, f"{fid}-reporter") for fid in net.facilities}
        state = AppState(settings, net.catalog, net.facilities, net.ledger, transfers,
                         users=_demo_users(settings, net.facilities, net.stockout_facility),
                         senders=senders, panel=panel, data_source=DataSource.SIMULATED)
    else:
        catalog = default_catalog()
        ledger = Ledger(catalog)
        facilities: dict[str, Facility] = {}
        panel = None
        import os
        csv = os.getenv("BISH_PANEL_CSV")
        if csv:
            panel = pd.read_csv(csv, parse_dates=["date"])
        state = AppState(settings, catalog, facilities, ledger, TransferService(ledger, facilities), panel=panel)

    state.demand = {"pEnvenomed": settings.p_envenomed, "vialsPerCase": settings.vials_per_case}
    if state.panel is None:
        state.forecast.status = "unavailable"
        state.forecast.error = "No district panel loaded (set BISH_PANEL_CSV or BISH_DEMO=1)."
    return state
