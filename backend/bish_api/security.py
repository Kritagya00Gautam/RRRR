"""Passwords, signed tokens and role-based access (description.md §17.1).

Standard library only: PBKDF2-SHA256 password hashes and HMAC-SHA256 signed
bearer tokens with expiry. Swap for Keycloak / an OIDC provider in production.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

ROLES = ("viewer", "reporter", "facility_incharge", "provincial_officer", "national_admin", "researcher")

# capability -> roles allowed
CAN = {
    "read_dashboard": {"viewer", "reporter", "facility_incharge", "provincial_officer", "national_admin"},
    "report_stock": {"reporter", "facility_incharge", "provincial_officer", "national_admin"},
    "manage_transfers": {"facility_incharge", "provincial_officer", "national_admin"},
    "plan": {"provincial_officer", "national_admin"},
    "read_forecast": {"viewer", "facility_incharge", "provincial_officer", "national_admin", "researcher", "reporter"},
    "audit": {"provincial_officer", "national_admin"},
    "admin": {"national_admin"},
}

PBKDF2_ITER = 200_000


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITER)
    return f"pbkdf2_sha256${PBKDF2_ITER}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt_hex, dk_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), dk_hex)
    except (ValueError, TypeError):
        return False


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_token(secret: str, sub: str, role: str, ttl_minutes: int) -> str:
    payload = _b64(json.dumps({"sub": sub, "role": role, "exp": int(time.time()) + ttl_minutes * 60}).encode())
    sig = _b64(hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def read_token(secret: str, token: str) -> dict | None:
    try:
        payload, sig = token.split(".")
    except ValueError:
        return None
    good = _b64(hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, good):
        return None
    try:
        data = json.loads(_unb64(payload))
    except (ValueError, json.JSONDecodeError):
        return None
    return data if data.get("exp", 0) > time.time() else None


@dataclass
class User:
    email: str
    name: str
    role: str
    password_hash: str
    facility_id: str | None = None   # reporters / in-charges are scoped to one facility
    province: str | None = None      # provincial officers are scoped to one province

    def public(self) -> dict:
        return {"email": self.email, "name": self.name, "role": self.role,
                "facilityId": self.facility_id, "province": self.province}

    def can(self, capability: str) -> bool:
        return self.role in CAN.get(capability, set())
