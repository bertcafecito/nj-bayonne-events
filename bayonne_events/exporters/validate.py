"""Validate the generated library snapshot before retaining it in CI."""

import argparse
import json
from datetime import datetime
from pathlib import Path

from pydantic import TypeAdapter

from bayonne_events.exporters.json import SCHEMA_VERSION
from bayonne_events.models.event import Event
from bayonne_events.pipelines import ordered_events
from bayonne_events.spiders.bayonne_public_library import BayonnePublicLibrarySpider

_EVENT_ARRAY = TypeAdapter(list[Event])


def validate_snapshot(data_dir: Path) -> None:
    source = BayonnePublicLibrarySpider.name
    source_json = (data_dir / "events" / f"{source}.json").read_text(encoding="utf-8")
    aggregate_json = (data_dir / "events" / "all.json").read_text(encoding="utf-8")
    events = _EVENT_ARRAY.validate_json(source_json)
    if source_json != aggregate_json:
        raise ValueError("Aggregate JSON differs from the library snapshot")
    if json.loads(source_json) != [event.model_dump(mode="json") for event in events]:
        raise ValueError("Event JSON differs from the serialized event contract")
    if any(
        event.source != source
        or (event.status or "").strip().lower() in {"cancelled", "canceled"}
        for event in events
    ):
        raise ValueError("Library snapshot contains another source or a canceled event")
    if len({event.id for event in events}) != len(events):
        raise ValueError("Library snapshot contains duplicate event IDs")
    if events != ordered_events(events):
        raise ValueError("Library snapshot is out of order")

    metadata = json.loads((data_dir / "metadata.json").read_text(encoding="utf-8"))
    entry = metadata["sources"][source]
    if (
        metadata["schema_version"] != SCHEMA_VERSION
        or entry["status"] != "success"
        or type(entry["event_count"]) is not int
        or entry["event_count"] != len(events)
        or datetime.fromisoformat(entry["last_successful_collection"]).utcoffset()
        is None
    ):
        raise ValueError("Metadata does not describe a successful snapshot")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path)
    validate_snapshot(parser.parse_args().data_dir)


if __name__ == "__main__":
    main()
