"""Verify snapshot filtering, deterministic output, and publication rollback."""

import json
from datetime import date
from pathlib import Path

import pytest

from bayonne_events.exporters.json import publish
from bayonne_events.exporters.validate import validate_snapshot
from bayonne_events.parsers.ical import parse_icalendar
from bayonne_events.pipelines import prepare_snapshot

SOURCE = "bayonne_public_library"
START = date(2026, 3, 8)
END = date(2026, 3, 9)


@pytest.fixture
def records():
    fixture = Path(__file__).parent / "fixtures" / "events.ics"
    return [
        event.model_dump(mode="json")
        for event in parse_icalendar(
            fixture.read_bytes(),
            source=SOURCE,
            source_name="Bayonne Public Library",
            source_url="https://example.org/calendar",
            window_start=START,
            window_end=END,
        )
    ]


def prepare(records):
    return prepare_snapshot(records, source=SOURCE, window_start=START, window_end=END)


def test_publish_deterministic_public_events(records, tmp_path):
    template = records[0]
    cancelled = {**template, "id": "cancelled", "status": " CANCELLED "}
    outside = {
        **template,
        "id": "outside",
        "all_day": True,
        "start_datetime": END.isoformat(),
        "end_datetime": None,
    }
    overlap = {
        **outside,
        "id": "overlap",
        "title": "Café",
        "start_datetime": "2026-03-01",
        "end_datetime": "2026-03-09",
    }
    inputs = [*records, template, cancelled, outside, overlap]
    publish(tmp_path, {SOURCE: prepare(inputs)})
    source = tmp_path / "events" / f"{SOURCE}.json"
    aggregate = tmp_path / "events" / "all.json"
    original = source.read_bytes()
    assert aggregate.read_bytes() == original
    assert "Café" in original.decode("utf-8")
    assert [row["id"] for row in json.loads(original)] == [
        "overlap",
        *(event.id for event in prepare(records)),
    ]
    publish(tmp_path, {SOURCE: prepare(reversed(inputs))})
    assert source.read_bytes() == aggregate.read_bytes() == original


def test_conflicting_duplicate_fails_validation(records):
    with pytest.raises(ValueError, match="conflicting records"):
        prepare([*records, {**records[0], "title": "Different title"}])


def test_replace_failure_restores_previous_generation(records, tmp_path, monkeypatch):
    publish(tmp_path, {SOURCE: prepare(records)})
    original = {path: path.read_bytes() for path in tmp_path.rglob("*.json")}
    replace = Path.replace

    def fail_aggregate(path, target):
        if target.name == "all.json":
            raise OSError("simulated replacement failure")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_aggregate)
    with pytest.raises(OSError, match="simulated replacement failure"):
        publish(tmp_path, {SOURCE: []})
    assert {path: path.read_bytes() for path in tmp_path.rglob("*.json")} == original
    assert not list(tmp_path.rglob("*.tmp"))


@pytest.mark.parametrize("empty", [False, True])
def test_validate_successful_snapshot(records, tmp_path, empty):
    publish(tmp_path, {SOURCE: [] if empty else prepare(records)})
    validate_snapshot(tmp_path)


@pytest.mark.parametrize(
    ("filename", "contents", "error"),
    [
        ("events/all.json", "[]", "Aggregate JSON differs"),
        ("metadata.json", "{}", "sources"),
    ],
)
def test_validate_rejects_inconsistent_snapshot(
    records, tmp_path, filename, contents, error
):
    publish(tmp_path, {SOURCE: prepare(records)})
    (tmp_path / filename).write_text(contents, encoding="utf-8")
    with pytest.raises((ValueError, KeyError), match=error):
        validate_snapshot(tmp_path)


def test_validate_rejects_invalid_event(tmp_path):
    publish(tmp_path, {SOURCE: []})
    for filename in ("all.json", f"{SOURCE}.json"):
        (tmp_path / "events" / filename).write_text("[{}]", encoding="utf-8")
    with pytest.raises(ValueError, match="Field required"):
        validate_snapshot(tmp_path)
