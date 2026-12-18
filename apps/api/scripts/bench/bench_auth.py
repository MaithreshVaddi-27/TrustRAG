"""
CiteLatch — Shared benchmark authentication.

The register endpoint is limited to **3 registrations per hour per client**,
and every benchmark run needs an account. Both the API benchmark and the
accuracy evaluation therefore share one account, cached on disk, and log in
again when the JWT expires.

Credentials are random per account (generated at registration, persisted
with 0600 permissions) — never a hardcoded password committed to the repo.
Set ``BENCH_PASSWORD`` in the environment to use a preset account instead
(e.g. CI-seeded), and ``BENCH_CRED_FILE`` to relocate the cache file.
"""

from __future__ import annotations

import json
import os
import secrets
import tempfile
import time
from pathlib import Path
from typing import Any

__all__ = ["credentials_path", "register_or_login"]

_CRED_FILE = Path(
    os.environ.get(
        "BENCH_CRED_FILE",
        str(Path(tempfile.gettempdir()) / "trustrag_bench_creds.json"),
    )
)


def credentials_path() -> Path:
    """Where the shared benchmark credentials are cached."""
    return _CRED_FILE


def _load_cached() -> tuple[str, str]:
    """(email, password) from the cache file; empty strings when absent."""
    if _CRED_FILE.exists():
        try:
            data = json.loads(_CRED_FILE.read_text(encoding="utf-8"))
            return str(data.get("email", "")), str(data.get("password", ""))
        except Exception:
            return "", ""
    return "", ""


def _save_cached(email: str, password: str) -> None:
    """Persist credentials with owner-only permissions (0600)."""
    try:
        fd = os.open(_CRED_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"email": email, "password": password}))
    except OSError:
        pass


async def register_or_login(client: Any, base_url: str) -> tuple[str, str]:
    """Return an access token for the shared benchmark account.

    Logs in when the cached account exists; registers a new one otherwise.
    """
    email, password = _load_cached()
    env_password = os.environ.get("BENCH_PASSWORD", "")
    if env_password:
        password = env_password

    if email and password:
        token = await _login(client, base_url, email, password)
        if token:
            return token, email

    email = f"bench-{int(time.time())}@bench.example.com"
    password = password or secrets.token_urlsafe(24)
    r = await client.post(
        f"{base_url}/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Bench User"},
    )
    if r.status_code not in (200, 201):
        raise RuntimeError(f"register failed: {r.status_code} {r.text[:200]}")
    token = await _login(client, base_url, email, password)
    if not token:
        raise RuntimeError("login failed after registration")
    _save_cached(email, password)
    return token, email


async def _login(client: Any, base_url: str, email: str, password: str) -> str | None:
    r = await client.post(
        f"{base_url}/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    if r.status_code not in (200, 201):
        return None
    return r.json()["access_token"]
