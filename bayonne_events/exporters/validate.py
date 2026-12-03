"""Validate generated event snapshots before retaining them in CI."""

import argparse
import json
from pathlib import Path

from bayonne_events.exporters.json import SCHEMA_VERSION, aggregate, read_snapshot


def validate_snapshot(data_dir: Path) -> None:
    metadata = json.loads((data_dir / "metadata.json").read_text(encoding="utf-8"))
    sources = metadata["sources"]
    if metadata["schema_version"] != SCHEMA_VERSION or not sources:
        raise ValueError("Metadata does not describe a successful snapshot")
    snapshots = {}
    for source, entry in sources.items():
        if entry["status"] != "success":
            raise ValueError(f"{source}: latest collection failed")
        snapshots[source] = read_snapshot(data_dir, source, entry)
    aggregate_json = (data_dir / "events" / "all.json").read_text(encoding="utf-8")
    if json.loads(aggregate_json) != aggregate(snapshots):
        raise ValueError(
            "Aggregate JSON differs from the consolidated source snapshots"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path)
    validate_snapshot(parser.parse_args().data_dir)


if __name__ == "__main__":
    main()
