"""Opt-in restricted reader for the synthetic queued-delivery experiment."""

from time import monotonic

from .scoped_dashboard import decode
from .sync_permissions import query


def queued_dashboard(exchange, phone, key, *, clock=monotonic):
    """Fetch for ScopedViewer when a reply may have waited in a delivery queue.

    The first exchange models the queued request. Its authenticated completion
    can trigger a refresh, never populate the window. Ask again on the foreground
    path with a new nonce even if the queue drained almost immediately.
    """
    query(exchange, phone, key, "dashboard")
    started = clock()
    data = decode(query(exchange, phone, key, "dashboard"))
    # Bound the age of the second request, including decoding. This is a lab
    # display budget, not a transport timeout or a guarantee of live access.
    if not 0 <= clock() - started < 5:
        raise TimeoutError("Refresh required")
    return data
