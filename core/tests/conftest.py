from datetime import date, datetime

import pytest

from bish_core.domain import Batch, Facility
from bish_core.ledger import Ledger
from bish_core.simulator import default_catalog

NOW = datetime(2026, 6, 15, 9, 0)


@pytest.fixture
def catalog():
    cat = default_catalog()
    cat.add_batch(Batch("PSV:A", "PSV", "A", date(2026, 8, 31)))   # near expiry
    cat.add_batch(Batch("PSV:B", "PSV", "B", date(2027, 9, 30)))   # long dated
    cat.add_batch(Batch("PSL:L", "PSL", "L", date(2027, 3, 31)))   # liquid
    cat.add_batch(Batch("PSV:X", "PSV", "X", date(2026, 6, 1)))    # already expired
    return cat


@pytest.fixture
def ledger(catalog):
    return Ledger(catalog)


@pytest.fixture
def facilities():
    return {
        "KAI": Facility("KAI", "Kailali STC", "D1", 28.70, 80.60, min_reserve_vials=5,
                        cold_chain_2_8c=True, has_ventilator=False, phone="091-1"),
        "TIK": Facility("TIK", "Tikapur Hosp", "D1", 28.53, 81.12, min_reserve_vials=5,
                        cold_chain_2_8c=True, has_ventilator=True, phone="091-2"),
        "DAD": Facility("DAD", "Dadeldhura", "D2", 29.30, 80.58, min_reserve_vials=5,
                        cold_chain_2_8c=False),
        "FAR": Facility("FAR", "Far away", "D9", 27.70, 85.30, min_reserve_vials=5),
    }
