"""
CiteLatch — MongoDB Atlas client and collection registry.

Single source of all database access. No other module should
import pymongo or motor directly — always use this module.

Connection is established once at startup and reused.
All collection names are defined as constants — never scattered strings.

Authorization enforcement is the responsibility of service layers,
not the database layer.

Implementation is split by concern; this package re-exports the public API
so existing ``from app.persistence.mongodb import ...`` imports keep working.
"""

from .client import connect_db, disconnect_db, get_database, is_connected
from .collections import Collections, get_collection
from .health import health_check
from .indexes import create_indexes

__all__ = [
    "Collections",
    "connect_db",
    "create_indexes",
    "disconnect_db",
    "get_collection",
    "get_database",
    "health_check",
    "is_connected",
]
