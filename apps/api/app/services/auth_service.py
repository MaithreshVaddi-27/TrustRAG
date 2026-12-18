"""
CiteLatch — Authentication business logic service.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.api.v1.schemas.auth import UserRegister, UserResponse
from app.config.settings import get_settings
from app.persistence.mongodb import Collections, get_collection
from app.security.exceptions import AuthenticationError, ConflictError
from app.security.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    jti_key,
    verify_password,
)


def serialize_user(user_doc: Mapping[str, Any]) -> UserResponse:
    """Helper to convert MongoDB user document to Pydantic UserResponse."""
    return UserResponse(
        id=str(user_doc["_id"]),
        email=user_doc["email"],
        full_name=user_doc["full_name"],
        is_active=user_doc.get("is_active", True),
        created_at=user_doc["created_at"],
    )


async def register_user(schema: UserRegister) -> UserResponse:
    """
    Register a new user account.

    Raises ConflictError if the email already exists.
    """
    users_coll = get_collection(Collections.USERS)
    email_clean = schema.email.strip().lower()

    # Document to insert (offload CPU-bound bcrypt hashing off the event loop)
    hashed_password = await asyncio.to_thread(hash_password, schema.password)
    user_doc = {
        "email": email_clean,
        "hashed_password": hashed_password,
        "full_name": schema.full_name.strip(),
        "is_active": True,
        "created_at": datetime.now(UTC),
    }

    try:
        result = await users_coll.insert_one(user_doc)
        user_doc["_id"] = result.inserted_id
        return serialize_user(user_doc)
    except DuplicateKeyError as exc:
        raise ConflictError(
            "User registration failed",
            detail="Registration could not be completed with the provided details.",
        ) from exc


# ─── Login lockout (Mongo TTL collection; works across replicas) ───────────────


def _get_failed_logins_coll():
    """Return the failed_logins collection.

    Goes through get_collection (like every other collection) so callers
    stay mockable, and relies on the TTL index created once at startup
    (see create_indexes) instead of re-creating it per request.
    """
    return get_collection(Collections.FAILED_LOGINS)


async def _is_doc_locked(coll: Any, doc_id: str, threshold: int, now_dt: datetime) -> bool:
    doc = await coll.find_one({"_id": doc_id})
    if not doc:
        return False
    window_expires = doc.get("window_expires")
    if window_expires:
        if getattr(window_expires, "tzinfo", None) is None:
            window_expires = window_expires.replace(tzinfo=UTC)
        if window_expires < now_dt:
            await coll.delete_one({"_id": doc["_id"]})
            return False
    return bool(doc.get("count", 0) >= threshold)


async def _is_locked_out(email: str, client_ip: str | None = None) -> bool:
    settings = get_settings()
    now_dt = datetime.now(UTC)
    coll = _get_failed_logins_coll()
    per_ip_limit = max(1, settings.login_max_attempts)
    account_limit = max(per_ip_limit, per_ip_limit * 3)
    if client_ip and await _is_doc_locked(coll, f"{email}|{client_ip}", per_ip_limit, now_dt):
        return True
    if await _is_doc_locked(coll, f"{email}|*", account_limit, now_dt):
        return True
    return await _is_doc_locked(coll, email, per_ip_limit, now_dt)


async def _bump_failure_counter(
    coll: Any,
    doc_id: str,
    base_window: int,
    step: int,
    now_dt: datetime,
    client_ip: str | None,
) -> None:
    existing = await coll.find_one({"_id": doc_id})
    prior = int((existing or {}).get("count", 0))
    # Exponential escalation: each full window of failures doubles the lockout.
    multiplier = 2 ** (prior // max(1, step))
    window = base_window * multiplier
    window_expires = datetime.fromtimestamp(now_dt.timestamp() + window, tz=UTC)
    await coll.update_one(
        {"_id": doc_id},
        {
            "$inc": {"count": 1},
            "$set": {"window_expires": window_expires, "client_ip": client_ip},
        },
        upsert=True,
    )


async def _record_failed_login(email: str, client_ip: str | None = None) -> None:
    settings = get_settings()
    now_dt = datetime.now(UTC)
    base_window = settings.login_lockout_seconds
    per_ip_limit = max(1, settings.login_max_attempts)
    coll = _get_failed_logins_coll()
    key = f"{email}|{client_ip}" if client_ip else email
    await _bump_failure_counter(coll, key, base_window, per_ip_limit, now_dt, client_ip)
    if client_ip:
        await _bump_failure_counter(
            coll, f"{email}|*", base_window, max(per_ip_limit, per_ip_limit * 3), now_dt, client_ip
        )


async def _clear_failed_logins(email: str, client_ip: str | None = None) -> None:
    coll = _get_failed_logins_coll()
    if client_ip:
        await coll.delete_one({"_id": f"{email}|{client_ip}"})
    await coll.delete_one({"_id": f"{email}|*"})
    await coll.delete_one({"_id": email})


async def authenticate_user(
    email: str, password: str, client_ip: str | None = None
) -> tuple[str, UserResponse]:
    """
    Verify login credentials and generate access token.

    Raises AuthenticationError on bad credentials or lockout.
    """
    email_clean = email.strip().lower()

    if await _is_locked_out(email_clean, client_ip):
        raise AuthenticationError(
            "Too many failed attempts",
            detail="Account temporarily locked. Try again later.",
        )

    users_coll = get_collection(Collections.USERS)

    user = await users_coll.find_one({"email": email_clean})
    if not user:
        # Run a real bcrypt comparison against a valid dummy hash (same cost factor as
        # real hashes) so this branch takes as long as the "wrong password" branch below.
        # A malformed dummy hash would make bcrypt fail fast instead of doing the full
        # cost-12 computation, reopening the exact timing side-channel this guards against.
        await asyncio.to_thread(
            verify_password,
            password,
            "$2b$12$Fhvxd2NUDtaI9Np/Ct9Tn.jCLcGFUPgwN5oMcPCk8PlX36lOm2iFO",
        )
        await _record_failed_login(email_clean, client_ip)
        raise AuthenticationError("Authentication failed", detail="Invalid email or password")

    if not await asyncio.to_thread(verify_password, password, user["hashed_password"]):
        await _record_failed_login(email_clean, client_ip)
        raise AuthenticationError("Authentication failed", detail="Invalid email or password")

    if not user.get("is_active", True):
        raise AuthenticationError("Authentication failed", detail="Account is deactivated")

    await _clear_failed_logins(email_clean, client_ip)
    # Generate token
    token = create_access_token(str(user["_id"]))
    return token, serialize_user(user)


async def revoke_token(token: str) -> None:
    """
    Revoke an access token (SEC-H1).

    Records the token's ``jti`` in ``revoked_tokens`` until its ``exp``
    claim passes (documents self-clean via a TTL index at that moment).
    Idempotent — revoking the same token twice is a no-op.
    """
    payload = decode_access_token(token)
    key = jti_key(payload)

    exp_ts = payload.get("exp")
    expires_at = datetime.fromtimestamp(exp_ts, tz=UTC) if exp_ts else datetime.now(UTC)

    revoked_coll = get_collection(Collections.REVOKED_TOKENS)
    try:
        await revoked_coll.insert_one(
            {
                "_id": key,
                "user_id": payload.get("sub"),
                "revoked_at": datetime.now(UTC),
                "expires_at": expires_at,
            }
        )
    except DuplicateKeyError:
        # Already revoked; nothing more to do.
        pass
