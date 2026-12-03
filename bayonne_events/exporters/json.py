"""Stage and replace local JSON snapshots and collection metadata."""

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from bayonne_events.models.event import Event
from bayonne_events.pipelines import ordered_events

logger = logging.getLogger(__name__)
SCHEMA_VERSION = 1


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


def publish(data_dir: Path, snapshots: dict[str, list[Event]]) -> None:
    """Publish validated snapshots for the complete configured source set."""
    metadata = _metadata(data_dir)
    metadata["schema_version"] = SCHEMA_VERSION
    collected_at = datetime.now(UTC).isoformat()
    files = {}
    combined: dict[str, Event] = {}
    for source, events in sorted(snapshots.items()):
        for event in events:
            previous = combined.setdefault(event.id, event)
            if previous != event:
                raise ValueError(f"{source}: conflicting aggregate ID {event.id}")
        files[data_dir / "events" / f"{source}.json"] = _encode(
            [event.model_dump(mode="json") for event in ordered_events(events)]
        )
        metadata["sources"][source] = {
            "status": "success",
            "event_count": len(events),
            "last_successful_collection": collected_at,
        }
    files[data_dir / "events" / "all.json"] = _encode(
        [event.model_dump(mode="json") for event in ordered_events(combined.values())]
    )
    files[data_dir / "metadata.json"] = _encode(metadata)
    _replace_batch(files)


def record_failure(data_dir: Path, source: str) -> None:
    metadata = _metadata(data_dir)
    entry = metadata["sources"].setdefault(
        source, {"event_count": None, "last_successful_collection": None}
    )
    entry["status"] = "failed"
    _replace_batch({data_dir / "metadata.json": _encode(metadata)})
