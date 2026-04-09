"""
Thread-local event bus.

Each pipeline run sets up its own api_key + queue via setup().
Agents call emit() to push events to the WebSocket stream without
needing to pass a queue/callback through every function signature.
"""

import threading

_local = threading.local()


def setup(api_key: str, queue) -> None:
    """Call once per thread before running the pipeline."""
    _local.api_key = api_key
    _local.queue = queue


def get_api_key() -> str | None:
    return getattr(_local, "api_key", None)


def emit(event: dict) -> None:
    q = getattr(_local, "queue", None)
    if q is not None:
        q.put(event)


def clear() -> None:
    _local.api_key = None
    _local.queue = None
