"""Offline checks for the public event contract."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from bayonne_events.models import Event, event_id


@pytest.fixture
def record() -> dict[str, object]:
    return {
        "id": event_id("library", "original-uid"),
        "source_id": "original-uid",
        "source": "library",
        "source_name": "Bayonne Public Library",
        "title": "Café reading",
        "description": None,
        "start_datetime": "2026-11-01T01:45:00-04:00",
        "end_datetime": "2026-11-01T01:15:00-05:00",
        "timezone": "America/New_York",
        "all_day": False,
        "location": {
            "name": "Community center",
            "street_address": None,
            "city": None,
            "region": None,
            "postal_code": None,
            "country": None,
            "raw": "Community center",
        },
        "categories": ["Reading", "Community", "Reading"],
        "url": "https://example.com",
        "source_url": "https://example.com/feed",
        "status": "confirmed",
    }


def test_timed_event_round_trips_across_dst(record):
    event = Event.model_validate(record)
    payload = event.model_dump_json()
    assert json.loads(payload) == record
    assert Event.model_validate_json(payload) == event


def test_all_day_event_preserves_exclusive_end(record):
    record.update(
        all_day=True,
        start_datetime="2026-12-03",
        end_datetime="2026-12-04",
        categories=[],
        location=None,
        url=None,
        status=None,
    )
    assert Event.model_validate(record).model_dump(mode="json") == record


@pytest.mark.parametrize(
    "changes",
    [
        {"title": " \t"},
        {"source_id": ""},
        {"url": "/event"},
        {"source_url": None},
        {"categories": "Reading"},
        {"all_day": "false"},
        {"extra": "unexpected"},
        {"location": {"name": "Incomplete"}},
        {"start_datetime": "2026-11-01T01:45:00"},
        {"start_datetime": "2026-11-01T01:45:00-04:60"},
        {"end_datetime": "2026-11-01T01:15:00-04:00"},
        {"all_day": True},
        {"end_datetime": "2026-11-02"},
        {"all_day": True, "start_datetime": "2026-02-30", "end_datetime": None},
        {"all_day": True, "start_datetime": "2026-12-03", "end_datetime": "2026-12-03"},
        {
            "start_datetime": "2026-11-01T01:45:00.000000002-04:00",
            "end_datetime": "2026-11-01T05:45:00.000000001Z",
        },
    ],
)
def test_invalid_event_is_rejected(record, changes):
    with pytest.raises(ValidationError):
        Event.model_validate(record | changes)


def test_nullable_fields_are_required(record):
    del record["description"]
    with pytest.raises(ValidationError, match="description"):
        Event.model_validate(record)


@pytest.mark.parametrize("end", [None, "2026-11-01T05:45:00Z"])
def test_unknown_end_and_zero_duration_are_supported(record, end):
    assert Event.model_validate(record | {"end_datetime": end}).end_datetime == end


def test_occurrence_id_uses_original_identity():
    first = datetime.fromisoformat("2026-11-01T01:30:00-04:00")
    second = datetime.fromisoformat("2026-11-01T01:30:00-05:00")
    assert event_id("library", "uid", first) == event_id(
        "library", "uid", first.astimezone(UTC)
    )
    assert (
        len(
            {
                event_id("library", "uid"),
                event_id("library", "uid", first),
                event_id("library", "uid", second),
                event_id("library", "uid", date(2026, 11, 1)),
                event_id("other", "uid", first),
                event_id("library", "other", first),
            }
        )
        == 6
    )
    with pytest.raises(ValueError, match="aware"):
        event_id("library", "uid", first.replace(tzinfo=None))


def test_schema_matches_model():
    path = Path(__file__).resolve().parents[1] / "schemas" / "event.schema.json"
    schema = json.loads(path.read_text(encoding="utf-8"))
    assert schema == Event.model_json_schema()
    assert set(schema["required"]) == set(Event.model_fields)
    assert schema["then"]["properties"]["start_datetime"]["format"] == "date"
    assert schema["else"]["properties"]["start_datetime"]["format"] == "date-time"
