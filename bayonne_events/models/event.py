"""Validation, serialization, and identity for standardized events."""

import hashlib
import json
from datetime import UTC, date, datetime
from typing import Annotated, Any, Self

from pydantic import (
    AfterValidator,
    AnyUrl,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    model_validator,
)

_DATE_PATTERN = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
_TIMESTAMP_PATTERN = (
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(\.[0-9]+)?(Z|[+-]([01][0-9]|2[0-3]):[0-5][0-9])$"
)
Nonblank = Annotated[str, Field(pattern=r"\S")]
CalendarDate = Annotated[
    str, Field(pattern=_DATE_PATTERN, json_schema_extra={"format": "date"})
]
Timestamp = Annotated[
    str, Field(pattern=_TIMESTAMP_PATTERN, json_schema_extra={"format": "date-time"})
]
_url_adapter = TypeAdapter(AnyUrl)


def _validate_url(value: str) -> str:
    _url_adapter.validate_python(value)
    if any(character.isspace() for character in value):
        raise ValueError("URL must not contain whitespace")
    return value


AbsoluteURL = Annotated[
    str, AfterValidator(_validate_url), Field(json_schema_extra={"format": "uri"})
]


def event_id(
    source: str, source_id: str, occurrence: date | datetime | None = None
) -> str:
    """Hash source identity and the original scheduled occurrence, if any."""
    if isinstance(occurrence, datetime):
        if occurrence.utcoffset() is None:
            raise ValueError("Timed occurrence identity requires an aware datetime")
        occurrence = occurrence.astimezone(UTC)
    identity = [source, source_id, occurrence.isoformat() if occurrence else None]
    return hashlib.sha256(json.dumps(identity).encode("utf-8")).hexdigest()


class Location(BaseModel):
    """Venue and address fields supplied by a source."""

    model_config = ConfigDict(extra="forbid", strict=True)

    name: str | None
    street_address: str | None
    city: str | None
    region: str | None
    postal_code: str | None
    country: str | None
    raw: str | None


def _boundary_schema(boundary: Any) -> dict[str, Any]:
    schema = TypeAdapter(boundary).json_schema()
    return {
        "properties": {
            "start_datetime": schema,
            "end_datetime": {"anyOf": [schema, {"type": "null"}]},
        },
    }


def timestamp_key(value: str) -> tuple[datetime, str]:
    """Return an instant and exact fractional digits for chronological comparisons."""
    instant = datetime.fromisoformat(value).replace(microsecond=0)
    # Compare fractional digits separately to preserve precision beyond microseconds.
    fraction = ""
    if value[19] == ".":
        fraction = value[20:].rstrip("Z").split("+", 1)[0].split("-", 1)[0]
    return instant, fraction.rstrip("0")


class Event(BaseModel):
    """One source event or recurring occurrence in its public JSON shape."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        json_schema_extra={
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "if": {"properties": {"all_day": {"const": True}}},
            "then": _boundary_schema(CalendarDate),
            "else": _boundary_schema(Timestamp),
        },
    )

    id: Nonblank
    source_id: Nonblank
    source: Nonblank
    source_name: Nonblank
    title: Nonblank
    description: str | None
    start_datetime: CalendarDate | Timestamp
    end_datetime: CalendarDate | Timestamp | None
    timezone: Nonblank
    all_day: bool
    location: Location | None
    categories: list[str]
    url: AbsoluteURL | None
    source_url: AbsoluteURL
    status: Nonblank | None

    @model_validator(mode="after")
    def validate_boundaries(self) -> Self:
        start = self.start_datetime
        end = self.end_datetime
        if self.all_day:
            if "T" in start or (end is not None and "T" in end):
                raise ValueError("All-day boundaries must be calendar dates")
            start_date = date.fromisoformat(start)
            if end is not None and date.fromisoformat(end) <= start_date:
                raise ValueError("All-day end must be after start")
        else:
            if "T" not in start or (end is not None and "T" not in end):
                raise ValueError("Timed boundaries must include a time and offset")
            start_time = timestamp_key(start)
            if end is not None and timestamp_key(end) < start_time:
                raise ValueError("Timed end must be at or after start")
        return self
