from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status

from .security import User, read_token


def get_state(request: Request):
    return request.app.state.bish


def current_user(request: Request, state=Depends(get_state)) -> User | None:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    data = read_token(state.settings.secret, auth[7:].strip())
    if not data:
        return None
    return state.users.get(data["sub"])


def require(capability: str):
    def dep(user: User | None = Depends(current_user)) -> User:
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required.",
                                headers={"WWW-Authenticate": "Bearer"})
        if not user.can(capability):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Your role ({user.role}) cannot do this.")
        return user
    return dep


def check_facility_scope(user: User, facility_id: str) -> None:
    """Reporters and in-charges act only for their own facility."""
    if user.facility_id and user.facility_id != facility_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only act for your own facility.")


def check_province_scope(user: User, province: str | None) -> None:
    if user.role == "provincial_officer" and user.province and province and user.province != province:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Outside your province.")


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def to_naive_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt
