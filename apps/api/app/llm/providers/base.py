"""
CiteLatch — Local LLM providers: shared infrastructure.

Base HTTP client pooling, message normalization, and concurrency guards shared
by all local LLM clients (Ollama, llama.cpp, MLX).
"""

from __future__ import annotations

import asyncio
import threading
import weakref
from typing import Any

import httpx
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)

from app.observability.logging import get_logger
from app.security.exceptions import ConfigurationError

logger = get_logger(__name__)

__all__ = [
    "_HTTP_CLIENTS",
    "_HTTP_CLIENTS_LOCK",
    "_convert_messages_to_dict",
    "_shared_http_client",
    "close_local_llm_clients",
]

# Reuse HTTP connections for the Ollama/llama.cpp request fan-out. One analysis
# can perform generation, decomposition, batch NLI, fallback NLI, and recovery;
# per-call clients previously discarded keep-alive connections every time.
# Keyed by event loop via WeakKeyDictionary: the previous id(loop) key
# could collide with a NEW loop reusing the dead loop's address (returning
# a client bound to the wrong loop) and never evicted dead-loop entries.
# Weak keys drop a loop's clients when the loop is collected.
_HTTP_CLIENTS: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop, dict[tuple[str, float, float], httpx.AsyncClient]
] = weakref.WeakKeyDictionary()
_HTTP_CLIENTS_LOCK = threading.Lock()


class _NoLoopKey:
    __slots__ = ("__weakref__",)


_NO_LOOP = _NoLoopKey()  # sentinel key when called outside a running loop


def _shared_http_client(
    base_url: str,
    timeout: float,
    connect_timeout: float = 10.0,
) -> httpx.AsyncClient:
    """Return a per-event-loop, per-endpoint pooled AsyncClient with connection limits.

    The client is **pooled and long-lived** — callers must NOT close it.
    ``httpx.AsyncClient.__aexit__`` closes the client, which would throw away
    every keep-alive connection the pool exists to keep; use it as a plain
    object and let ``close_local_llm_clients()`` handle shutdown.
    """
    try:
        loop_key: Any = asyncio.get_running_loop()
    except RuntimeError:
        loop_key = _NO_LOOP
    key = (base_url.rstrip("/"), float(timeout), float(connect_timeout))
    with _HTTP_CLIENTS_LOCK:
        per_loop = _HTTP_CLIENTS.get(loop_key)
        if per_loop is None:
            per_loop = {}
            _HTTP_CLIENTS[loop_key] = per_loop
        client = per_loop.get(key)
        if client is None or client.is_closed:
            limits = httpx.Limits(
                max_keepalive_connections=5,
                max_connections=10,
                keepalive_expiry=30.0,
            )
            client = httpx.AsyncClient(
                timeout=httpx.Timeout(timeout, connect=connect_timeout, pool=10.0),
                limits=limits,
                follow_redirects=False,
            )
            per_loop[key] = client
        return client


async def close_local_llm_clients() -> None:
    """Close all pooled local-LLM HTTP clients during application shutdown.

    The cache is keyed by endpoint and event loop, and anything that has
    been swapped in for it may not be an httpx client at all. Only close
    what can be closed, and never let one entry abort the rest — an
    unclosed client leaks a connection, but a raised AttributeError here
    skips the shutdown entirely and leaks all of them.
    """
    with _HTTP_CLIENTS_LOCK:
        clients = [c for per_loop in list(_HTTP_CLIENTS.values()) for c in per_loop.values()]
        _HTTP_CLIENTS.clear()
    closers = [client.aclose() for client in clients if hasattr(client, "aclose")]
    if not closers:
        return
    results = await asyncio.gather(*closers, return_exceptions=True)
    errors = [str(result) for result in results if isinstance(result, Exception)]
    if errors:
        logger.debug("One or more local LLM clients failed to close", errors=errors)


def _convert_messages_to_dict(messages: list[Any]) -> list[dict[str, str]]:
    """Normalize LangChain message objects or tuples into OpenAI/Ollama role dicts."""
    converted: list[dict[str, str]] = []
    for m in messages:
        if isinstance(m, tuple) and len(m) == 2:
            role, content = m
            role_norm = (
                "assistant"
                if role in ("ai", "assistant")
                else ("system" if role == "system" else "user")
            )
            converted.append({"role": role_norm, "content": str(content)})
        elif isinstance(m, SystemMessage):
            converted.append({"role": "system", "content": str(m.content)})
        elif isinstance(m, AIMessage):
            converted.append({"role": "assistant", "content": str(m.content)})
        elif isinstance(m, HumanMessage):
            converted.append({"role": "user", "content": str(m.content)})
        elif isinstance(m, BaseMessage):
            role_norm = getattr(m, "role", "user")
            converted.append({"role": str(role_norm), "content": str(m.content)})
        elif isinstance(m, dict):
            converted.append(
                {
                    "role": str(m.get("role", "user")),
                    "content": str(m.get("content", "")),
                }
            )
        elif isinstance(m, str):
            converted.append({"role": "user", "content": m})
        else:
            logger.warning("Dropping unsupported message type", msg_type=type(m).__name__)
    if not converted:
        raise ConfigurationError("No valid messages to send to local LLM (empty prompt)")
    return converted
