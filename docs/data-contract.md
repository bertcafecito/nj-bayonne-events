# Event data contract

Each event is a JSON object with all keys below. Nullable values use JSON
`null` when unavailable. Event files contain arrays of these objects. The
Pydantic `Event` model and [JSON Schema](../schemas/event.schema.json)
implement this contract. Breaking changes require approval.

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | Stable ID for one event or recurring occurrence |
| `source_id` | string | Original source record ID, including the unmodified UID for iCalendar |
| `source` | string | Stable machine-readable source identifier |
| `source_name` | string | Human-readable source name |
| `title` | string | Nonblank source event title |
| `description` | string or null | Source event description |
| `start_datetime` | string | Inclusive start in the format determined by `all_day` |
| `end_datetime` | string or null | Exclusive end in the same format as the start |
| `timezone` | string | Source timezone identifier when supplied, UTC or an explicit offset when that is the only timezone information, or the local default for floating values |
| `all_day` | boolean | Whether the event uses calendar dates |
| `location` | object or null | Structured venue and address with original source text when available |
| `categories` | array of strings | All source category labels. An empty array means no categories were supplied. |
| `url` | string or null | Absolute event URL supplied by the source |
| `source_url` | string | Absolute URL of the source document or feed |
| `status` | string or null | Normalized source status such as `confirmed`, `tentative`, or `cancelled`. Null means no usable status was supplied. |

A location object has nullable string keys `name`, `street_address`, `city`,
`region`, `postal_code`, `country`, and `raw`. Use `null` for the entire
location when the source supplies none. Preserve source text in `raw` when
it cannot be reliably structured. Populate address fields only from source
evidence.

## Validation and serialization

Use `Event.model_validate(record)` for Python mappings or
`Event.model_validate_json(payload)` for JSON. Serialize with
`event.model_dump(mode="json")` or `event.model_dump_json()`. Supply all
keys, including nullable fields, and use strings for timestamps and dates.
Validation preserves the supplied date, offset, URL, category labels, and
source text.

The Draft 2020-12 schema describes the per-event JSON object and selects the
boundary formats using `all_day`. Enable format checking in JSON Schema
validators to check dates, timestamps, and absolute URIs. The Pydantic
model also checks chronological order. A timed end may equal the start.
A supplied all-day end must be later than the start.

## Time and identity

- Timed values use ISO 8601 timestamps with an explicit UTC offset or `Z`.
  Resolve floating times in `America/New_York` and apply the offset in effect
  at each occurrence. Preserve the source timezone identifier even if the
  calendar defines it locally. Reject a timed record if its supplied zone
  cannot be resolved. The source parser resolves zones and supplies
  offset-bearing timestamps. The event model preserves the timezone label,
  including source-defined identifiers.
- All-day values use ISO 8601 calendar dates (`YYYY-MM-DD`). Preserve the
  original date boundaries without UTC conversion. For example, an event on
  December 3 alone has a start of `2026-12-03` and an exclusive end of
  `2026-12-04`. Apply format-defined defaults, such as the one-day duration
  of an iCalendar date event with no end or duration. For an iCalendar timed
  event with neither property, use the start as the end. When no end is given
  or defined by the source format, use `null`.
  [RFC 5545, Section 3.6.1](https://www.rfc-editor.org/rfc/rfc5545#section-3.6.1)
- Use `bayonne_events.models.event_id` to derive IDs from the source
  identifier, original record ID, and, for
  recurrence, the original scheduled occurrence. Represent timed occurrence
  identities canonically as UTC instants and date identities as calendar
  dates. The helper hashes these inputs as a JSON array with SHA-256 and
  returns a lowercase hexadecimal string. A moved exception retains the identity from its original
  `RECURRENCE-ID`. Title, location, and other content changes do not affect IDs.
- Apply cancellation and recurrence exceptions before validating publishable
  events. A cancelled occurrence can suppress its original occurrence using
  the UID and recurrence identity even when it lacks a title or a new start.
  Skip and log publishable records missing a required source UID, title, or
  usable start.

## Publication

Each source snapshot and `data/events/all.json` is an indented UTF-8 JSON
array of events conforming to the event schema. Events are sorted by start
instant and then by ID. For ordering and window overlap, all-day dates are
interpreted at midnight in `America/New_York`. The published values retain
their original date-only representation. Canceled events are excluded.

`data/metadata.json` contains integer `schema_version` (currently `1`) and a
`sources` object keyed by source identifier. Each source entry has:

- `status`, either `success` or `failed`, for the latest attempt.
- `event_count`, the number of records in the last successful snapshot.
- `last_successful_collection`, an ISO 8601 UTC timestamp for the last
  successful publication.

A failed attempt retains the last successful count and timestamp. Both
values are null if the source has never published successfully. A successful
empty collection has a count of zero and publishes an empty source array.
The consolidated array combines validated snapshots across sources. A
single-source refresh keeps the other sources' last successful events. If a
requested crawl fails, the whole batch leaves the previous event arrays in
place and records the failed source in metadata.
