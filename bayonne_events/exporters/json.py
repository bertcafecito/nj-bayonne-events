"""Stage and replace local JSON snapshots and collection metadata."""

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import TypeAdapter

from bayonne_events.models.event import Event
from bayonne_events.pipelines import ordered_events

logger = logging.getLogger(__name__)
SCHEMA_VERSION = 1
_EVENT_ARRAY = TypeAdapter(list[Event])


def _encode(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    ).encode("utf-8")


def _stage(path: Path, content: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
    ) as stream:
        staged = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
    return staged


def _replace_batch(files: dict[Path, bytes]) -> None:
    staged: dict[Path, Path] = {}
    backups: dict[Path, Path] = {}
    replaced: list[Path] = []
    try:
        for path, content in files.items():
            staged[path] = _stage(path, content)
            if path.exists():
                backups[path] = _stage(path, path.read_bytes())
        for path, temporary in staged.items():
            temporary.replace(path)
            replaced.append(path)
    except OSError:
        for path in reversed(replaced):
            try:
                if path in backups:
                    backups[path].replace(path)
                else:
                    path.unlink()
            except OSError:
                logger.exception("Could not restore %s", path)
                backups.pop(path, None)
        raise
    finally:
        for temporary in (*staged.values(), *backups.values()):
            temporary.unlink(missing_ok=True)


def _metadata(data_dir: Path) -> dict:
    path = data_dir / "metadata.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"schema_version": SCHEMA_VERSION, "sources": {}}


def read_snapshot(data_dir: Path, source: str, entry: dict) -> list[Event]:
    """Read an existing source snapshot and verify it against its metadata."""
    if not source.isidentifier():
        raise ValueError(f"Invalid source identifier: {source!r}")
    source_json = (data_dir / "events" / f"{source}.json").read_text(encoding="utf-8")
    events = _EVENT_ARRAY.validate_json(source_json)
    if json.loads(source_json) != [event.model_dump(mode="json") for event in events]:
        raise ValueError(f"{source}: event JSON differs from the event contract")
    if any(
        event.source != source
        or (event.status or "").strip().lower() in {"cancelled", "canceled"}
        for event in events
    ):
        raise ValueError(
            f"{source}: snapshot contains another source or a canceled event"
        )
    if len({event.id for event in events}) != len(events):
        raise ValueError(f"{source}: snapshot contains duplicate event IDs")
    if events != ordered_events(events):
        raise ValueError(f"{source}: snapshot is out of order")
    if (
        entry["status"] not in {"success", "failed"}
        or type(entry["event_count"]) is not int
        or entry["event_count"] != len(events)
        or datetime.fromisoformat(entry["last_successful_collection"]).utcoffset()
        is None
    ):
        raise ValueError(f"{source}: metadata does not describe the snapshot")
    return events


def aggregate(snapshots: dict[str, list[Event]]) -> list[dict]:
    combined: dict[str, Event] = {}
    for source, events in snapshots.items():
        for event in events:
            previous = combined.setdefault(event.id, event)
            if previous != event:
                raise ValueError(f"{source}: conflicting aggregate ID {event.id}")
    return [
        event.model_dump(mode="json") for event in ordered_events(combined.values())
    ]


def publish(data_dir: Path, snapshots: dict[str, list[Event]]) -> None:
    """Replace requested snapshots and consolidate with validated retained data."""
    metadata = _metadata(data_dir)
    if metadata["schema_version"] != SCHEMA_VERSION:
        raise ValueError("Unsupported snapshot schema version")
    retained = {
        source: read_snapshot(data_dir, source, entry)
        for source, entry in metadata["sources"].items()
        if source not in snapshots and entry["last_successful_collection"] is not None
    }
    collected_at = datetime.now(UTC).isoformat()
    files = {}
    for source, events in sorted(snapshots.items()):
        files[data_dir / "events" / f"{source}.json"] = _encode(
            [event.model_dump(mode="json") for event in ordered_events(events)]
        )
        metadata["sources"][source] = {
            "status": "success",
            "event_count": len(events),
            "last_successful_collection": collected_at,
        }
    files[data_dir / "events" / "all.json"] = _encode(aggregate(retained | snapshots))
    files[data_dir / "metadata.json"] = _encode(metadata)
    _replace_batch(files)


def record_failure(data_dir: Path, *sources: str) -> None:
    metadata = _metadata(data_dir)
    for source in sources:
        entry = metadata["sources"].setdefault(
            source, {"event_count": None, "last_successful_collection": None}
        )
        entry["status"] = "failed"
    _replace_batch({data_dir / "metadata.json": _encode(metadata)})
