"""SIMULATED data for demos and tests (description.md §21).

Everything here is synthetic and labelled ``data_source='simulated'``.
District names are deliberately synthetic ("SIM-D01") so simulated numbers
can never be mistaken for real Nepal figures. Swap in real HMIS / CHIRPS /
ERA5 panels for production; the rest of the pipeline is unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from .domain import Batch, Catalog, DataSource, Facility, Formulation, Product
from .ledger import EventType, Ledger, StockEvent

BIG_FOUR = frozenset({"Daboia russelii", "Naja naja", "Bungarus caeruleus", "Echis carinatus"})

# Nepal 2026 reported national total (Hamro Patro); used only to scale simulated stock.
NATIONAL_VIALS_2026 = 1269


def default_catalog() -> Catalog:
    cat = Catalog()
    cat.add_product(Product("PSV", "Polyvalent ASV (lyophilised)", Formulation.LYOPHILISED, BIG_FOUR))
    cat.add_product(Product("PSL", "Polyvalent ASV (liquid)", Formulation.LIQUID, BIG_FOUR))
    return cat


# ------------------------------------------------------------------ district panel

def simulate_panel(n_districts: int = 30, start_year: int = 2014, end_year: int = 2025,
                   seed: int = 42) -> pd.DataFrame:
    """District x month panel with a known data-generating process.

    True drivers: lowland (Terai) habitat, lagged rainfall, paddy transplanting,
    lagged temperature, district and year random effects, over-dispersion.
    """
    rng = np.random.default_rng(seed)
    d_ids = [f"SIM-D{i + 1:02d}" for i in range(n_districts)]
    lon = rng.uniform(80.2, 88.0, n_districts)
    lat = rng.uniform(26.5, 29.8, n_districts)
    terai = lat < 27.6
    elevation = np.where(terai, rng.uniform(70, 300, n_districts), rng.uniform(600, 2800, n_districts))
    pct_terai = np.clip(np.where(terai, rng.uniform(0.6, 1.0, n_districts), rng.uniform(0, 0.3, n_districts)), 0, 1)
    pct_cropland = np.clip(0.2 + 0.5 * pct_terai + rng.normal(0, 0.08, n_districts), 0.05, 0.9)
    pct_forest = np.clip(0.7 - pct_cropland + rng.normal(0, 0.05, n_districts), 0.05, 0.9)
    pop0 = rng.lognormal(np.log(450_000), 0.5, n_districts).astype(int)
    province = np.digitize(lon, np.linspace(80.2, 88.0, 8)[1:-1]) + 1
    district_re = rng.normal(0, 0.25, n_districts)
    access = np.where(terai, rng.uniform(20, 90, n_districts), rng.uniform(60, 360, n_districts))

    dates = pd.date_range(f"{start_year}-01-01", f"{end_year}-12-01", freq="MS")
    year_re = {y: rng.normal(0, 0.12) for y in range(start_year, end_year + 1)}
    monsoon_shift = {y: int(rng.integers(-1, 2)) for y in range(start_year, end_year + 1)}

    rows = []
    for i, d in enumerate(d_ids):
        prev_rain = [50.0, 50.0]
        for t, dt in enumerate(dates):
            m = dt.month
            ms = m - monsoon_shift[dt.year]
            seasonal = 20 + 480 * np.exp(-0.5 * ((ms - 7.3) / 1.2) ** 2)
            rain = max(0.0, seasonal * (1.25 if terai[i] else 0.9) * rng.lognormal(0, 0.3))
            temp = 25 - elevation[i] / 180 + 8 * np.sin(2 * np.pi * (m - 4) / 12) + rng.normal(0, 1)
            paddy = int(terai[i] and m in (6, 7, 8))
            harvest = int(m in (10, 11))
            ndvi = np.clip(0.3 + 0.0008 * prev_rain[0] + rng.normal(0, 0.03), 0, 0.9)
            pop = pop0[i] * (1.012 ** (dt.year - start_year))

            rain_lag_cum = (prev_rain[0] + prev_rain[1]) / 2
            log_rate = (np.log(40 / 1e5 / 12)            # ~40 bites per 100k per year baseline
                        + 1.1 * pct_terai[i]
                        + 0.0028 * rain_lag_cum
                        + 0.45 * paddy
                        + 0.035 * (temp - 20)
                        + district_re[i] + year_re[dt.year])
            mu = pop * np.exp(log_rate)
            lam = rng.gamma(shape=8, scale=mu / 8)       # over-dispersion
            bites = int(rng.poisson(lam))
            cfr = 0.06 * (1 + access[i] / 240)
            deaths = int(rng.binomial(bites, min(cfr, 0.5)))
            rows.append(dict(
                district=d, province=f"SIM-P{province[i]}", date=dt, bites=bites, deaths=deaths,
                population=int(pop), rain_mm=round(rain, 1), temp_mean_c=round(temp, 2),
                ndvi=round(ndvi, 3), paddy_transplant=paddy, harvest=harvest,
                elevation_m=round(elevation[i]), pct_cropland=round(pct_cropland[i], 3),
                pct_forest=round(pct_forest[i], 3), pct_terai=round(pct_terai[i], 3),
                access_min=round(access[i]), lat=round(lat[i], 4), lon=round(lon[i], 4),
                data_source=DataSource.SIMULATED.value,
            ))
            prev_rain = [rain, prev_rain[0]]
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ facility network

@dataclass
class Network:
    catalog: Catalog
    facilities: dict[str, Facility]
    ledger: Ledger
    stockout_facility: str


def simulate_network(panel: pd.DataFrame, now: datetime, seed: int = 7,
                     national_total: int = NATIONAL_VIALS_2026, stale_share: float = 0.15) -> Network:
    """One or two treatment centres per district, stock seeded to ~``national_total`` vials.

    Includes stale reporters, near-expiry batches, a liquid batch at a facility
    without a cold chain-free alternative, and one scripted Terai stockout.
    """
    rng = np.random.default_rng(seed)
    cat = default_catalog()
    ledger = Ledger(cat)
    districts = panel.drop_duplicates("district").set_index("district")
    burden = panel.groupby("district")["bites"].mean()
    weights = burden / burden.sum()

    facs: dict[str, Facility] = {}
    for d, row in districts.iterrows():
        n = 2 if row["pct_terai"] > 0.5 else 1
        for k in range(n):
            fid = f"{d}-F{k + 1}"
            facs[fid] = Facility(
                id=fid, name=f"SIM {d[-3:]} {'Hospital' if k == 0 else 'PHC'}", district_code=d,
                province=row["province"],
                lat=float(row["lat"] + rng.normal(0, 0.05)), lon=float(row["lon"] + rng.normal(0, 0.05)),
                type="hospital" if k == 0 else "stc",
                cold_chain_2_8c=bool(k == 0 or rng.random() < 0.4),
                has_ventilator=bool(k == 0 and rng.random() < 0.6),
                min_reserve_vials=10 if k == 0 else 6,
                phone=f"0{rng.integers(10, 99)}-{rng.integers(100000, 999999)}",
            )

    # stock proportional to burden, scaled to the national total
    per_fac = {}
    for fid, f in facs.items():
        share = weights[f.district_code] / sum(1 for g in facs.values() if g.district_code == f.district_code)
        per_fac[fid] = max(0, int(round(share * national_total * rng.uniform(0.6, 1.4))))
    scale = national_total / max(1, sum(per_fac.values()))
    per_fac = {k: int(round(v * scale)) for k, v in per_fac.items()}

    terai_facs = [fid for fid, f in facs.items()
                  if districts.loc[f.district_code, "pct_terai"] > 0.5 and f.type == "hospital"]
    stockout = sorted(terai_facs)[0]
    stale = set(rng.choice(sorted(facs), size=max(1, int(stale_share * len(facs))), replace=False))
    stale.discard(stockout)

    lot = 2300
    for fid, qty in per_fac.items():
        f = facs[fid]
        report_at = now - (timedelta(hours=int(rng.integers(80, 400))) if fid in stale
                           else timedelta(hours=int(rng.integers(1, 30))))
        received_at = report_at - timedelta(days=int(rng.integers(20, 120)))
        # receive enough that, after simulated usage, ~qty vials remain on hand
        used = int(rng.integers(0, max(1, qty // 4)))
        remaining = qty + used
        n_batches = int(rng.integers(1, 3))
        first_prod = None
        for k in range(n_batches):
            if remaining <= 0:
                break
            part = remaining if k == n_batches - 1 else max(1, remaining // 2)
            remaining -= part
            lot += 1
            # mix of near-expiry (30–90 d) and long-dated batches
            days = int(rng.integers(25, 95)) if rng.random() < 0.3 else int(rng.integers(200, 900))
            liquid = f.cold_chain_2_8c and rng.random() < 0.3
            prod = "PSL" if liquid else "PSV"
            b = cat.add_batch(Batch(f"{prod}:B{lot}", prod, f"B{lot}", (now + timedelta(days=days)).date()))
            first_prod = first_prod or prod
            ledger.record(StockEvent(fid, EventType.RECEIVE, part, received_at, batch_id=b.id,
                                     channel="api", data_source=DataSource.SIMULATED))
        # usage since receipt, then a fresh count
        if used:
            ledger.record(StockEvent(fid, EventType.USE, used, received_at + timedelta(days=10),
                                     product_code=first_prod or "PSV", channel="sms", data_source=DataSource.SIMULATED))
        st = ledger.state(fid, report_at)
        ledger.record(StockEvent(fid, EventType.COUNT, st.usable(cat, "PSV"), report_at, product_code="PSV",
                                 channel="sms", reported_by=f"{fid}-reporter",
                                 data_source=DataSource.SIMULATED))

    # scripted stockout at one Terai hospital (demo step 2: "AV 0")
    for prod in ("PSV", "PSL"):
        ledger.record(StockEvent(stockout, EventType.COUNT, 0, now - timedelta(minutes=5), product_code=prod,
                                 channel="sms", reported_by=f"{stockout}-reporter",
                                 data_source=DataSource.SIMULATED, raw_message="AV 0"))
    return Network(cat, facs, ledger, stockout)
