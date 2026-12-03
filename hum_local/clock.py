"""Set the brush's UTC clock with the Android app's normal device-parameter request."""

from datetime import datetime, timezone

from .device_info import read_versions
from .protocol import exchange_parameter


def utc_calendar_fields(when: datetime) -> bytes:
    if when.tzinfo is None or when.utcoffset() is None:
        raise ValueError("Clock synchronization requires a timezone-aware timestamp.")
    utc = when.astimezone(timezone.utc)
    if not 2000 <= utc.year <= 2255:
        raise ValueError("UTC year does not fit the brush's one-byte offset from 2000.")
    return bytes((utc.year - 2000, utc.month, utc.day, utc.hour, utc.minute, utc.second))


async def sync_clock(client, *, timeout=4.5) -> dict:
    if (await read_versions(client))["mode"] != "normal":
        raise ValueError("Clock synchronization requires the normal brush firmware.")
    sent = None

    def make_body():
        nonlocal sent
        sent = datetime.now(timezone.utc).replace(microsecond=0)
        return utc_calendar_fields(sent)

    try:
        await exchange_parameter(client, 0x33, make_body, timeout=timeout)
    except TimeoutError as exc:
        raise TimeoutError("Clock synchronization timed out; the brush's resulting time is unconfirmed.") from exc
    return {"sent_utc": sent.isoformat(), "acknowledged": True}
