"""Decode iCalendar payloads and expand events in a bounded local date window."""

import logging
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import recurring_ical_events
from icalendar import Calendar
from icalendar import Event as CalendarEvent
from icalendar.parser import Contentlines

from bayonne_events.models import Event, event_id

logger = logging.getLogger(__name__)
_LOCAL_ZONE = ZoneInfo("America/New_York")
_RECURRENCE_PROPERTIES = ("RRULE", "RDATE", "EXDATE", "RECURRENCE-ID")
# Expansion replaces DTSTART and its parameters. Carry the original label with it.
_ZONE_LABEL = "X-BAYONNE-PARSER-ZONE"
_RANGE_SHIFT = "X-BAYONNE-PARSER-RANGE-SHIFT"


class CalendarParseError(ValueError):
    """The payload cannot be used as a successful source snapshot."""


def _text(component: CalendarEvent, name: str) -> str | None:
    value = component.get(name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"Invalid {name}")
    return value if value.strip() else None


def _boundary(component: CalendarEvent, name: str) -> date | datetime:
    prop = component[name]
    if isinstance(prop, list):
        raise ValueError(f"Multiple {name} properties")
    value = component.decoded(name)
    if not isinstance(value, date):
        raise ValueError(f"Invalid {name}")
    if (
        isinstance(value, datetime)
        and value.utcoffset() is None
        and prop.params.get("TZID")
    ):
        raise ValueError(f"Unresolved TZID on {name}")
    return value


def _instant(value: date | datetime) -> datetime:
    if not isinstance(value, datetime):
        value = datetime.combine(value, time.min)
    if value.utcoffset() is None:
        value = value.replace(tzinfo=_LOCAL_ZONE)
    return value.astimezone(UTC)


def _iso(value: date | datetime) -> str:
    if isinstance(value, datetime) and value.utcoffset() is None:
        value = value.replace(tzinfo=_LOCAL_ZONE)
    return value.isoformat()


def _overlaps(component: CalendarEvent, lower: datetime, upper: datetime) -> bool:
    start = _instant(_boundary(component, "DTSTART"))
    end = _instant(_boundary(component, "DTEND"))
    return start < upper and (start >= lower or end > lower)


def _status(component: CalendarEvent) -> str | None:
    value = _text(component, "STATUS")
    return value.strip().lower() if value else None


def _record(
    component: CalendarEvent,
    source: str,
    source_name: str,
    source_url: str,
    uid: str,
    identity: date | datetime | None,
) -> Event:
    start = _boundary(component, "DTSTART")
    end = _boundary(component, "DTEND")
    if isinstance(identity, datetime):
        identity = _instant(identity)
    raw_location = _text(component, "LOCATION")
    category_groups = component.get("CATEGORIES", [])
    if not isinstance(category_groups, list):
        category_groups = [category_groups]
    return Event(
        id=event_id(source, uid, identity),
        source_id=uid,
        source=source,
        source_name=source_name,
        source_url=source_url,
        title=_text(component, "SUMMARY"),
        description=_text(component, "DESCRIPTION"),
        start_datetime=_iso(start),
        end_datetime=_iso(end),
        timezone=component[_ZONE_LABEL],
        all_day=not isinstance(start, datetime),
        location=(
            dict.fromkeys(
                ("name", "street_address", "city", "region", "postal_code", "country")
            )
            | {"raw": raw_location}
            if raw_location
            else None
        ),
        categories=[str(cat) for group in category_groups for cat in group.cats],
        url=_text(component, "URL"),
        status=_status(component),
    )


def _prepare(component: CalendarEvent, cancelled: bool) -> date | datetime:
    """Prepare boundaries for expansion, including title-free cancellations."""
    if component.errors:
        fields = ", ".join(str(field) for field, _ in component.errors)
        raise ValueError(f"Undecodable properties: {fields}")
    original = (
        _boundary(component, "RECURRENCE-ID") if "RECURRENCE-ID" in component else None
    )
    if cancelled and original is not None:
        # A tombstone can omit DTSTART and never needs a duration to suppress its ID.
        component["DTSTART"] = component["RECURRENCE-ID"]
        component.pop("DTEND", None)
        component.pop("DURATION", None)
    start = _boundary(component, "DTSTART")
    label = component["DTSTART"].params.get("TZID")
    if isinstance(start, datetime) and start.utcoffset() is not None:
        offset = _iso(start)[19:]
        label = label or ("UTC" if offset == "+00:00" else offset)
    component[_ZONE_LABEL] = label or _LOCAL_ZONE.key
    component[_RANGE_SHIFT] = None
    if original is not None:
        if isinstance(original, datetime) != isinstance(start, datetime):
            raise ValueError("RECURRENCE-ID type differs from DTSTART")
        if component["RECURRENCE-ID"].params.get("RANGE") == "THISANDFUTURE":
            if (
                isinstance(start, datetime)
                and isinstance(original, datetime)
                and (start.tzinfo is None) != (original.tzinfo is None)
            ):
                raise ValueError("Incompatible RECURRENCE-ID and DTSTART zones")
            component[_RANGE_SHIFT] = start - original
    if isinstance(component.get("DURATION"), list):
        raise ValueError("Multiple DURATION properties")
    if "DTEND" in component:
        end = _boundary(component, "DTEND")
        if "DURATION" in component:
            raise ValueError("DTEND and DURATION cannot both be supplied")
        if isinstance(end, datetime) != isinstance(start, datetime):
            raise ValueError("DTEND type differs from DTSTART")
    else:
        duration = component.decoded("DURATION", None)
        all_day = not isinstance(start, datetime)
        if duration is not None and (
            duration <= timedelta(0) or (all_day and duration.seconds)
        ):
            raise ValueError("Invalid event duration")
        end = start + (duration or timedelta(days=int(all_day)))
    if _instant(end) < _instant(start) or (
        end == start and not isinstance(start, datetime)
    ):
        raise ValueError("Invalid event boundaries")
    if isinstance(component.get("RRULE"), list):
        raise ValueError("Multiple RRULE properties")
    for name in ("RDATE", "EXDATE"):
        groups = component.get(name, [])
        for group in groups if isinstance(groups, list) else [groups]:
            for entry in group.dts:
                value = entry.dt
                if isinstance(value, tuple):
                    if name == "EXDATE":
                        raise ValueError("EXDATE cannot contain a period")
                    value, period_end = value
                    if isinstance(period_end, timedelta):
                        period_end = value + period_end
                    if _instant(period_end) <= _instant(value):
                        raise ValueError("Invalid RDATE period")
                if isinstance(value, datetime) != isinstance(start, datetime):
                    raise ValueError(f"{name} type differs from DTSTART")
                if (
                    isinstance(value, datetime)
                    and value.utcoffset() is None
                    and group.params.get("TZID")
                ):
                    raise ValueError(f"Unresolved TZID on {name}")
    return end


def _decode_calendar(payload: bytes) -> Calendar:
    # icalendar's decoder tolerates mismatched END markers and can ignore a
    # truncated trailing component. Verify nesting using its unfolded lines.
    stack: list[str] = []
    for line in Contentlines.from_ical(payload):
        upper = line.upper()
        if upper.startswith("BEGIN:"):
            stack.append(upper.removeprefix("BEGIN:"))
        elif upper.startswith("END:") and (
            not stack or stack.pop() != upper.removeprefix("END:")
        ):
            raise ValueError("Mismatched component markers")
    if stack:
        raise ValueError("Unclosed calendar component")
    return Calendar.from_ical(payload)


def parse_icalendar(
    payload: bytes,
    *,
    source: str,
    source_name: str,
    source_url: str,
    window_start: date,
    window_end: date,
) -> list[Event]:
    """Return validated events overlapping the half-open local date window.

    A calendar with no events, or no occurrences in the window, returns an
    empty list. Unreadable calendars and calendars with no usable events raise
    CalendarParseError. Malformed series are isolated by UID and logged.
    """
    if (
        isinstance(window_start, datetime)
        or isinstance(window_end, datetime)
        or window_start >= window_end
    ):
        raise ValueError("Expected an increasing window of local calendar dates")
    lower = datetime.combine(window_start, time.min, _LOCAL_ZONE)
    upper = datetime.combine(window_end, time.min, _LOCAL_ZONE)
    try:
        calendar = _decode_calendar(payload)
    except ValueError as exc:
        raise CalendarParseError(f"{source}: unreadable iCalendar payload") from exc
    if not isinstance(calendar, Calendar) or calendar.errors:
        raise CalendarParseError(f"{source}: expected a readable VCALENDAR")
    if str(calendar.get("CALSCALE", "GREGORIAN")).upper() != "GREGORIAN":
        raise CalendarParseError(f"{source}: unsupported calendar scale")

    components = calendar.walk("VEVENT")
    groups: dict[str, list[CalendarEvent]] = defaultdict(list)
    for component in components:
        try:
            uid = _text(component, "UID")
            if uid is None:
                raise ValueError("Missing UID")
        except ValueError as exc:
            logger.warning("%s: skipping VEVENT: %s", source, exc)
        else:
            groups[uid].append(component)

    events = []
    usable = False
    cancel_method = str(calendar.get("METHOD", "")).upper() == "CANCEL"
    for uid, series in groups.items():
        try:
            events.extend(
                _expand_series(
                    series,
                    lower,
                    upper,
                    source,
                    source_name,
                    source_url,
                    uid,
                    cancel_method,
                )
            )
            usable = True
        except (ValueError, KeyError, OverflowError) as exc:
            logger.warning("%s: skipping VEVENT series %r: %s", source, uid, exc)
    if components and not usable:
        raise CalendarParseError(f"{source}: no usable VEVENT records")
    return events


def _expand_series(
    series: list[CalendarEvent],
    lower: datetime,
    upper: datetime,
    source: str,
    source_name: str,
    source_url: str,
    uid: str,
    cancel_method: bool,
) -> list[Event]:
    masters = [item for item in series if "RECURRENCE-ID" not in item]
    for item in series:
        if not isinstance(item.get("SEQUENCE", -1), int):
            raise ValueError("Invalid SEQUENCE")
    master = max(masters, key=lambda item: item.get("SEQUENCE", -1), default=None)
    if master is not None and (cancel_method or _status(master) == "cancelled"):
        return []
    recurrence = any(name in item for item in series for name in _RECURRENCE_PROPERTIES)
    calendar = Calendar()
    for component in series:
        if "RECURRENCE-ID" not in component and component is not master:
            continue
        if cancel_method:
            component["STATUS"] = "CANCELLED"
        cancelled = _status(component) == "cancelled"
        end = _prepare(component, cancelled)
        if not cancelled:
            # Validate original records even when their occurrences are out of window.
            base = component.copy()
            if "DTEND" not in base:
                base.add("DTEND", end)
            event = _record(base, source, source_name, source_url, uid, None)
            if not recurrence:
                return [event] if _overlaps(base, lower, upper) else []
        calendar.add_component(component)

    events = []
    for component in recurring_ical_events.of(calendar).between(lower, upper):
        if _status(component) == "cancelled" or not _overlaps(component, lower, upper):
            continue
        identity = _boundary(component, "RECURRENCE-ID")
        if component[_RANGE_SHIFT] is not None:
            identity = _boundary(component, "DTSTART") - component[_RANGE_SHIFT]
        events.append(
            _record(component, source, source_name, source_url, uid, identity)
        )
    return events
