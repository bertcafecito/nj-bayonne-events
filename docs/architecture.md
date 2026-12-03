# Architecture

The MVP collects public Bayonne community events in a single Scrapy project and
exports application-independent JSON. The configured sources are Bayonne
Public Library and Bayonne Board of Education. The MVP has no frontend,
API server, or database.

## Collection and publication

1. A Scrapy spider owns requests and source configuration. It honors
   robots.txt and source access policies, uses finite timeouts and retries, and
   throttles requests. It passes the response body to a reusable parser.
2. The parser uses `icalendar` and `recurring-ical-events` to decode the calendar
   and expand occurrences without network access. It reports malformed
   records with source context and propagates calendar-level failures. It
   resolves recurrence exceptions and cancellations and returns validated
   events for the pipeline.
3. Snapshot preparation normalizes and validates records against the
   [event contract](data-contract.md), deduplicates by event ID, applies the date
   window, and omits canceled events from public output.
4. The collection service checks explicit source outcomes, coordinates export,
   and returns nonzero if a requested source fails. Scrapy's process exit
   status alone is insufficient. An unreadable feed or incomplete crawl is a
   failure. A successfully parsed calendar with no publishable events can
   produce an empty array. A calendar whose event records all fail parsing or
   validation is a source failure.
5. The exporter serializes requested source snapshots and the consolidated
   array before replacing event files. A single-source refresh checks and
   reuses other sources' last successful snapshots. A failed crawl prevents
   publication of the entire requested batch.

## Event validation

Use the shared Pydantic `Event` model for standardized records and
`Event.model_json_schema()` to generate the checked-in per-event schema.
Source parsers resolve local times and supply the original recurrence
identity to the shared ID helper. The model validates the resulting JSON
shape and event boundaries.

## iCalendar parser

Call `bayonne_events.parsers.ical.parse_icalendar` with the calendar bytes,
`source`, `source_name`, `source_url`, and two Python `date` values for
`window_start` and `window_end`. Both boundaries are local midnight in
`America/New_York`. The start is inclusive and the end is exclusive. Events
with nonzero duration can overlap the start boundary. The caller chooses the
window, and the parser returns a list of validated `Event` objects.

The parser groups VEVENT records by UID and delegates recurrence expansion to
`recurring-ical-events`. It retains original occurrence identities on moved
events, excludes cancellations, and carries source TZID labels into the output.
Free-form locations are preserved in `location.raw`. When there are duplicate
master records for a UID, the highest `SEQUENCE` wins, with feed order breaking
ties.

Malformed records are logged with the source identifier. A malformed
component can invalidate its UID group because it may override or suppress an
occurrence. Unrelated groups still parse. When any group is usable,
the collection can succeed with the remaining records. Check crawl warnings
when investigating missing events. An unreadable calendar or a calendar with
VEVENTs but no usable group raises `CalendarParseError`. A calendar with no
VEVENTs, only cancellations, or only valid events outside the window can
return an empty list.

## Calendar crawl outcomes

Both spiders use a shared iCalendar spider to pass feed bytes to the parser
and emit JSON-compatible event dictionaries. It records collection success after
parsing and serialization, including a valid empty result. Download and HTTP
failures are logged by the request errback. Parser failures propagate to
Scrapy's error log. The `python -m bayonne_events.collect` command checks the
explicit success flag, crawl finish status, and spider and item errors before
handing the captured items to snapshot preparation.

## Scrapy settings

`scrapy.cfg` loads `bayonne_events.settings`. Scrapy discovers spiders in
`bayonne_events.spiders`. Project defaults honor robots.txt and limit each
domain to one concurrent request, with a randomized delay averaging one
second. Requests time out after 30 seconds and Scrapy retries eligible
failures up to two times. The first retry waits at least one second and the
second waits at least two seconds. A valid HTTP `Retry-After` header can
extend that delay. Scrapy logs at INFO level.

## Operational assumptions

- Use `America/New_York` to resolve floating times and to define the
  collection window. The default includes today's local date and
  the following 89 calendar dates. Resolve the start and exclusive end at
  local midnight once per run and allow the bounds to be configured. Include
  events that overlap the window. For zero-duration events and events without
  a known end, include them if the start falls within the window.
- Write indented UTF-8 JSON. Sort by start instant with event ID as the stable
  tie-breaker. For sorting and filtering, interpret date-only boundaries at
  midnight in `America/New_York`. Use these boundaries
  only for sorting and filtering. The JSON retains calendar dates.
- Stage each file in its destination directory and atomically replace it only
  after successful staging and validation of the requested batch. Atomic
  replacement applies to each file. Readers opening several files during a
  publication can observe different generations. If a file replacement raises
  an I/O error, the exporter attempts to restore files already replaced using
  staged copies. An abrupt process stop can interrupt the batch between
  replacements. Run one collection per output directory at a time.
- Publish source snapshots at `data/events/bayonne_public_library.json` and
  `data/events/bayonne_board_of_education.json`, and the aggregate at
  `data/events/all.json`. Keep source status, published event count, last
  successful collection time, and schema version in `data/metadata.json`.
  A failed attempt records the failure and retains the prior published count
  and successful timestamp, if available. Identical repeated IDs collapse
  into one event. Conflicting public records with the same ID fail validation
  so that input order cannot determine the published record.
- Use the VS Code Dev Container for local development. Test with offline ICS
  fixtures. GitHub Actions runs pull-request quality checks and serializes
  scheduled and manual collection on the default branch.
- The collection job writes to a fresh runner directory. Its validation step
  reads the serialized files, checks the event contract, verifies ordering and
  unique IDs, and checks aggregate and metadata consistency. Optional artifact
  retention runs only after collection and validation succeed. Each artifact
  belongs to one run attempt, so a failure cannot overwrite an earlier
  snapshot. See [GitHub Actions operation](../README.md#github-actions).

## Repository layout

The existing Dev Container, VS Code configuration, and `pyproject.toml` stay
at their current paths. Add planned paths when their owning phase needs them.

| Path | Responsibility |
| --- | --- |
| `scrapy.cfg`, `bayonne_events/settings.py` | Scrapy entry point and collection settings |
| `bayonne_events/spiders/` | Source requests and extraction |
| `bayonne_events/parsers/` | Network-free source decoding and recurrence expansion |
| `bayonne_events/models/`, `schemas/event.schema.json` | Pydantic model and machine-readable event schema |
| `bayonne_events/pipelines.py` | Normalization, validation, deduplication, and filtering |
| `bayonne_events/collect.py`, `bayonne_events/exporters/` | Collection coordination and JSON publication |
| `tests/`, `tests/fixtures/` | Offline tests and representative source data |
| `data/events/`, `data/metadata.json` | Generated event snapshots and collection metadata |
| `.github/workflows/` | CI and scheduled collection |
| `docs/` | Architecture, contract, source notes, and roadmap |
