"""Bish core: the non-web mechanisms behind the antivenom system.

Modules
-------
domain          Facilities, products, batches, freshness badges, data-source labels.
sms             Deterministic SMS grammar (description.md §9).
ledger          Append-only stock ledger with FEFO, undo, idempotency (§10.1).
expiry          Expiry-risk engine (§10.2).
coldchain       Cold-chain breach detection and auto-quarantine (§10.3).
locator         Emergency "nearest verified antivenom" ranking (§11).
redistribution  Emergency, expiry-prevention and pre-season planning (§12).
trust           Data-quality / anomaly / reliability scoring (§16).
atlas           Burden atlas metrics and Getis-Ord Gi* hotspots (§13.8).
forecast        Feature engineering, XGBoost models, validation, vial demand (§13).
simulator       Clearly labelled SIMULATED data for demos and tests (§21).
"""

__version__ = "0.1.0"
