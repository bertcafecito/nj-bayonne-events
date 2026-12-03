"""Prepare standardized event records for publication."""

from collections.abc import Iterable, Mapping
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from bayonne_events.models.event import Event, timestamp_key

_LOCAL_ZONE = ZoneInfo("America/New_York")


def _boundary_key(value: str) -> tuple[datetime, str]:
    if "T" in value:
        return timestamp_key(value)
    return datetime.combine(date.fromisoformat(value), time.min, _LOCAL_ZONE), ""


def ordered_events(events: Iterable[Event]) -> list[Event]:
    return sorted(
        events, key=lambda event: (_boundary_key(event.start_datetime), event.id)
    )


def prepare_snapshot(
    records: Iterable[Mapping],
    *,
    source: str,
    window_start: date,
    window_end: date,
) -> list[Event]:
    """Validate records and select distinct public events overlapping the window."""
    lower = _boundary_key(window_start.isoformat())
    upper = _boundary_key(window_end.isoformat())
    events: dict[str, Event] = {}
    for record in records:
        event = Event.model_validate(record)
        if event.source != source:
            raise ValueError(f"{source}: unexpected event source {event.source!r}")
        status = event.status.strip().lower() if event.status else None
        if status in {"cancelled", "canceled"}:
            continue
        if status != event.status:
            event = Event.model_validate({**record, "status": status})
        start = _boundary_key(event.start_datetime)
        end = _boundary_key(event.end_datetime) if event.end_datetime else start
        if start >= upper or (start < lower and end <= lower):
            continue
        previous = events.setdefault(event.id, event)
        if previous != event:
            raise ValueError(f"{source}: conflicting records for ID {event.id}")
    return ordered_events(events.values())
