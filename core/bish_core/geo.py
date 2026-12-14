"""Small geographic helpers (no external services)."""

from __future__ import annotations

import math

EARTH_RADIUS_KM = 6371.0088

# Used ONLY when the routing service is unavailable. In Nepal's hills straight-line
# distance badly underestimates travel, so results carry a visible warning.
FALLBACK_DETOUR_FACTOR = 1.5
FALLBACK_SPEED_KMH = 30.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def fallback_minutes(km: float) -> float:
    return km * FALLBACK_DETOUR_FACTOR / FALLBACK_SPEED_KMH * 60
