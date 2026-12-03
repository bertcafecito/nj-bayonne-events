from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from bayonne_events.models import Event, event_id
from bayonne_events.parsers.ical import CalendarParseError, parse_icalendar

FIXTURES = Path(__file__).parent / "fixtures"


def parse(
    payload: str | bytes,
    start: date = date(2026, 3, 8),
    end: date = date(2026, 3, 9),
) -> list[Event]:
    return parse_icalendar(
        (FIXTURES / payload).read_bytes() if isinstance(payload, str) else payload,
        source="fixture",
        source_name="Fixture calendar",
        source_url="https://example.org/calendar.ics",
        window_start=start,
        window_end=end,
    )


def test_fields_dates_and_window() -> None:
    events = {event.source_id: event for event in parse("events.ics")}
    assert set(events) == {
        "details",
        "all-day",
        "overlap",
        "custom-zone",
        "utc",
        "at-start",
    }
    details = events["details"]
    assert details.model_dump(mode="json") == {
        "id": event_id("fixture", "details"),
        "source_id": "details",
        "source": "fixture",
        "source_name": "Fixture calendar",
        "source_url": "https://example.org/calendar.ics",
        "title": "Café craft",
        "description": "Bring scissors, paper\nand tape.",
        "start_datetime": "2026-03-08T12:00:00-04:00",
        "end_datetime": "2026-03-08T13:00:00-04:00",
        "timezone": "America/New_York",
        "all_day": False,
        "location": {
            "name": None,
            "street_address": None,
            "city": None,
            "region": None,
            "postal_code": None,
            "country": None,
            "raw": "Community Center, Room 2",
        },
        "categories": ["Crafts", "Youth", "Free"],
        "url": "https://example.org/events/craft",
        "status": "tentative",
    }
    all_day = events["all-day"]
    assert all_day.all_day
    assert (all_day.start_datetime, all_day.end_datetime) == (
        "2026-03-08",
        "2026-03-09",
    )
    assert events["overlap"].start_datetime == "2026-03-06"
    custom = events["custom-zone"]
    assert custom.timezone == "Test/Library"
    assert custom.start_datetime == custom.end_datetime == "2026-03-08T12:00:00+02:30"
    utc = events["utc"]
    assert utc.timezone == "UTC"
    assert utc.location is utc.description is utc.url is utc.status is None
    assert utc.categories == []
    assert Event.model_validate_json(details.model_dump_json()) == details


def test_recurrence_dst_exclusion_cancellation_and_original_identity() -> None:
    events = parse("recurrence.ics", date(2026, 2, 22), date(2026, 3, 29))
    by_start = {event.start_datetime: event for event in events}
    assert set(by_start) == {
        "2026-02-22T10:00:00-05:00",
        "2026-03-08T10:00:00-04:00",
        "2026-03-15T12:00:00-04:00",
        "2026-03-24T10:00:00-04:00",
    }
    assert len({event.id for event in events}) == len(events)
    moved = by_start["2026-03-15T12:00:00-04:00"]
    assert moved.title == "Moved club"
    assert moved.id == event_id(
        "fixture", "weekly", datetime(2026, 3, 15, 14, tzinfo=UTC)
    )
    assert (
        by_start["2026-03-08T10:00:00-04:00"].end_datetime
        == "2026-03-08T11:00:00-04:00"
    )
    assert parse("recurrence.ics")[0].id == by_start["2026-03-08T10:00:00-04:00"].id


def test_malformed_records_logged_and_isolated(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert [event.source_id for event in parse("malformed-events.ics")] == ["good"]
    for marker in (
        "Missing UID",
        "no-title",
        "no-start",
        "bad-start",
        "unknown-zone",
        "invalid-rule",
    ):
        assert marker in caplog.text


def test_empty_calendar_and_outside_window() -> None:
    assert parse(b"BEGIN:VCALENDAR\nVERSION:2.0\nEND:VCALENDAR\n") == []
    assert parse("events.ics", date(2026, 4, 1), date(2026, 4, 2)) == []


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"<html>Access denied</html>",
        b"BEGIN:VCALENDAR\nBEGIN:VEVENT\nEND:VEVENT\n",
        b"BEGIN:VEVENT\nUID:a\nEND:VEVENT",
        b"BEGIN:VCALENDAR\nBEGIN:VEVENT\nEND:VTODO\nEND:VCALENDAR",
        b"BEGIN:VCALENDAR\nEND:VCALENDAR\nBEGIN:VCALENDAR",
        b"BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:a\nEND:VEVENT\nEND:VCALENDAR",
    ],
)
def test_failed_calendars(payload: bytes) -> None:
    with pytest.raises(CalendarParseError, match="fixture"):
        parse(payload)


def test_range_exception_keeps_distinct_original_dates() -> None:
    events = parse("range.ics", date(2026, 3, 7), date(2026, 3, 13))
    assert {event.start_datetime: event.id for event in events} == {
        "2026-03-07": event_id("fixture", "range", date(2026, 3, 7)),
        "2026-03-08": event_id("fixture", "range", date(2026, 3, 8)),
        "2026-03-10": event_id("fixture", "range", date(2026, 3, 9)),
        "2026-03-11": event_id("fixture", "range", date(2026, 3, 10)),
    }


def test_rejects_non_increasing_window() -> None:
    with pytest.raises(ValueError, match="increasing window"):
        parse("events.ics", date(2026, 3, 9), date(2026, 3, 9))


def test_cancellation_only_is_valid_empty() -> None:
    assert (
        parse(
            b"BEGIN:VCALENDAR\nMETHOD:CANCEL\nBEGIN:VEVENT\nUID:cancelled\n"
            b"RECURRENCE-ID:20260308T120000Z\nEND:VEVENT\nEND:VCALENDAR"
        )
        == []
    )


def test_duplicates_use_latest_master_revision() -> None:
    events = parse(
        b"BEGIN:VCALENDAR\n"
        b"BEGIN:VEVENT\nUID:a\nSUMMARY:Old\nDTSTART:20260308T120000Z\n"
        b"SEQUENCE:1\nEND:VEVENT\n"
        b"BEGIN:VEVENT\nUID:a\nSUMMARY:New\nDTSTART:20260308T120000Z\n"
        b"SEQUENCE:2\nEND:VEVENT\n"
        b"END:VCALENDAR"
    )
    assert [(event.id, event.title) for event in events] == [
        (event_id("fixture", "a"), "New")
    ]
