"""Bound a stored recording's time origin using independently observed pause edges."""

from collections.abc import Iterable
from decimal import Decimal, MAX_EMAX, MIN_EMIN, localcontext


def _finite(value: Decimal, field: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{field} must be a finite Decimal in seconds.")
    # Reject pathological exponents before expanding decimal precision or writing fixed-point output.
    if abs(value.adjusted()) > 1000 or abs(value.as_tuple().exponent) > 1000:
        raise ValueError(f"{field} has an unsupported numeric precision or range.")
    return value


def _edges(values: Iterable[tuple[str, Decimal]], source: str) -> list[tuple[str, Decimal]]:
    edges = []
    for edge in values:
        try:
            kind, time = edge
        except (TypeError, ValueError) as error:
            raise ValueError(f"Each {source.lower()} edge needs a kind and an elapsed time.") from error
        if kind not in ("pause", "resume"):
            raise ValueError(f"{source} edge kind must be pause or resume.")
        _finite(time, f"{source} edge time")
        if time < 0 or (edges and time < edges[-1][1]):
            raise ValueError(f"{source} edge times must be nonnegative and in chronological order.")
        if edges and kind == edges[-1][0]:
            raise ValueError(f"{source} pause and resume edges must alternate.")
        edges.append((kind, time))
    return edges


def _text(value: Decimal) -> str:
    if not value:
        return "0"
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def compare_pause_edges(
    host_edges: Iterable[tuple[str, Decimal]],
    stored_edges: Iterable[tuple[str, Decimal]],
    *,
    max_host_delay_s: Decimal,
    stored_edge_uncertainty_s: Decimal,
    search_bounds: tuple[Decimal, Decimal] | None = None,
) -> dict:
    """Find offsets for which all paired edges can denote the same transitions.

    Offset is the host's elapsed time at the stored recording's time zero.
    Host notifications may arrive late by up to max_host_delay_s. Each stored
    edge may be early or late by up to stored_edge_uncertainty_s. Bounds are
    inclusive. The caller supplies both uncertainty assumptions and establishes
    whether motor pauses and stored activity changes have comparable meanings.
    """
    delay = _finite(max_host_delay_s, "Maximum host delay")
    uncertainty = _finite(stored_edge_uncertainty_s, "Stored edge uncertainty")
    if delay < 0 or uncertainty < 0:
        raise ValueError("Maximum host delay and stored edge uncertainty must be nonnegative.")
    if search_bounds is not None:
        prior_low, prior_high = search_bounds
        if _finite(prior_low, "Lower search bound") > _finite(prior_high, "Upper search bound"):
            raise ValueError("Lower search bound exceeds the upper bound.")

    host = _edges(host_edges, "Host")
    stored = _edges(stored_edges, "Stored")
    report = {
        "state": "underdetermined", "host_edge_count": len(host), "stored_edge_count": len(stored),
        "offset_min_s": None, "offset_max_s": None, "edge_bounds": [],
    }
    if not host and not stored:
        return report
    if (not host or len(host) != len(stored) or host[0][0] != "pause" or host[-1][0] != "resume"
            or any(left[0] != right[0] for left, right in zip(host, stored))):
        report["state"] = "unmatched_pauses"
        return report

    # Decimal arithmetic normally rounds to the caller's current precision. Use
    # enough places for the full integer and fractional ranges plus a carry.
    values = [delay, uncertainty, *(time for _, time in host), *(time for _, time in stored)]
    with localcontext() as context:
        largest_place = max(value.adjusted() for value in values)
        smallest_place = min(value.as_tuple().exponent for value in values)
        context.prec = largest_place - smallest_place + 3
        context.Emax, context.Emin = MAX_EMAX, MIN_EMIN
        common = search_bounds
        for (kind, arrival), (_, transition) in zip(host, stored, strict=True):
            difference = arrival - transition
            low, high = difference - delay - uncertainty, difference + uncertainty
            report["edge_bounds"].append({
                "kind": kind, "host_time_s": _text(arrival), "stored_time_s": _text(transition),
                "offset_min_s": _text(low), "offset_max_s": _text(high),
            })
            common = (low, high) if common is None else (max(low, common[0]), min(high, common[1]))
    low, high = common
    if low > high:
        report["state"] = "incompatible"
    else:
        report.update(state="compatible", offset_min_s=_text(low), offset_max_s=_text(high))
    return report
