"""MongoDB readiness probe used by the health endpoint."""

from .client import get_database


async def health_check() -> bool:
    """
    Ping MongoDB and return True if healthy.
    Used by the /health endpoint.
    """
    try:
        await get_database().command("ping")
        return True
    except Exception:
        return False
