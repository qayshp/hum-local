"""Verify a synthetic client's offline recovery and return only comparable evidence."""

from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import encrypted_history
from .consolidation import HistoryStore
from .consolidation_bundle import bundle_bytes
from .sync_lab import Client, _encode, _prefix


def dashboard_digest(data):
    """Compare the same ordered dashboard records and labels across computers."""
    rows = [dict(asdict(row), day=row.day.isoformat() if row.day else None)
            for row in sorted(data.records, key=lambda r: r.key)]
    return sha256(_encode(dict(rows=rows, people=data.people, brushes=data.brushes))).hexdigest()


def _checked_zip(path, expected):
    with HistoryStore(path, read_only=True) as store:
        if _encode(store.snapshot()) != expected:
            raise ValueError("Offline database differs from the client view")
        return bundle_bytes(*store.collection())


def checkpoint(client: Client) -> dict:
    """Include pending edits in the view and log, but count only confirmed events as revision."""
    with TemporaryDirectory(prefix="hum-sync-check-") as folder:
        root = Path(folder)
        source, restored = root / "source.sqlite", root / "restored.sqlite"
        key, backup = root / "key", root / "backup"
        # Pin all three reads to one committed journal state.
        if client.db.in_transaction:
            raise ValueError("Finish the journal transaction before checking recovery")
        with client.db:
            client.db.execute("BEGIN")
            events, revision, _ = client._read()
            view = client.snapshot()
            client.materialize(source)
        canonical = _encode(view)
        original = _checked_zip(source, canonical)
        encrypted_history.keygen(key)
        encrypted_history.backup(source, backup, key)
        encrypted_history.restore(backup, restored, key)
        if _checked_zip(restored, canonical) != original:
            raise ValueError("Encrypted restore changed the portable ZIP")

    sessions = view["sessions"].values()
    scored = [row for row in sessions if row["scores"]]
    if len(scored) > 1:
        raise ValueError("Unexpected additional scored session in the synthetic lab")
    return dict(
        revision=revision, pending=len(events) - revision,
        sessions=len(sessions), receipts=len(view["receipts"]),
        decisions=len(view["decisions"]), candidates=len(view["candidates"]),
        conflicts=sum(row["attribution"] == "review" for row in sessions),
        scores=[score["report"]["coverage_percent"] for row in scored for score in row["scores"]],
        motor_ms=sorted(row["motor_ms"] for row in sessions),
        attribution=scored[0]["attribution"] if scored else None,
        view_sha256=sha256(canonical).hexdigest(), zip_sha256=sha256(original).hexdigest(),
        log_sha256=_prefix(events),
    )
