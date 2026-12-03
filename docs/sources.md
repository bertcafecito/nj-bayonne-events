# Event sources

## Bayonne Public Library

| Property | Value |
| --- | --- |
| Source and spider identifier | `bayonne_public_library` |
| Source name | Bayonne Public Library |
| Format | iCalendar (ICS) |
| Subscription URL | [LibCal calendar feed](https://bayonnelibrary.libcal.com/ical_subscribe.php?src=p&cid=17197) |
| Implementation | Phase 5 |

The [shared iCalendar parser](architecture.md#icalendar-parser) implements
the format-level mapping below. The spider requests the feed with
`Accept: text/calendar` and identifies itself as `nj-bayonne-events` in its
`User-Agent`.

The live feed inspected on December 3, 2026 returned 289 VEVENT records
and declared `METHOD:PUBLISH` and `X-WR-TIMEZONE:America/New_York`. It
supplied UTC timestamps for 286 records and date-only start and end values
for three all-day records. Parsing the capture with the default 90-day
window returned 119 events with distinct IDs.

| iCalendar property | Live observation and parser mapping |
| --- | --- |
| `UID` | Present on every record. Maps to `source_id` and contributes to the stable event ID. |
| `SUMMARY` | Present on every record. Maps to `title`. |
| `DESCRIPTION` | Present on every record, with six blank values. Maps to `description`, with null for blank values. |
| `DTSTART`, `DTEND` | Present on every record. UTC values retain UTC. Date-only values remain dates, use `America/New_York` for the event timezone, and set `all_day`. The end is exclusive. |
| `LOCATION` | Present on every record. Free-form text maps to `location.raw`. Structured fields remain null. |
| `CATEGORIES` | Present on every record, with one to seven labels each. Every label maps to `categories`. |
| `URL` | Present as HTTPS on every record. Maps to `url`. |
| `STATUS` | Absent in the capture, so `status` is null. The parser normalizes supplied values to lowercase. |
| `DURATION`, `RRULE`, `RDATE`, `EXDATE`, `RECURRENCE-ID` | Absent in the capture. Offline fixtures cover the parser's duration and recurrence handling. |
| `DTSTAMP`, `ORGANIZER` | Present on every record. These properties are outside the event contract and are omitted from output. |

Set `source` and `source_name` from spider configuration and `source_url` from
the subscription URL. Honor series and occurrence cancellations and preserve
event URLs supplied by the feed. A library event may take place elsewhere, so
an absent `LOCATION` produces a null location.

Run `scrapy crawl bayonne_public_library` in the Dev Container. See
[collection commands and window options](../README.md#collect-bayonne-events)
for a failure-aware entry point and date overrides.

## Bayonne Board of Education

| Property | Value |
| --- | --- |
| Source and spider identifier | `bayonne_board_of_education` |
| Source name | Bayonne Board of Education |
| Format | iCalendar (ICS) |
| Subscription URL | [District calendar feed](https://www.bboed.org/cf_calendar/feed.cfm?type=ical&feedID=E3C0D58EC5E44405AD6A31D2556243CD) |
| Implementation | [Phase 9](roadmap.md#phase-9-bayonne-board-of-education-icalendar-source) |

On December 3, 2026, Scrapy retrieved the public Finalsite feed in the Dev
Container with robots checks enabled. It contained 24 events, including board
meetings, school closures, and abbreviated sessions. The default 90-day
window returned 16 events. The calendar-level `X-WR-CALNAME` was
`Assessment Calendar - Comm Schools`. The configured source name stays
Bayonne Board of Education, and the calendar-level label supplies no event
categories.

| iCalendar property | Live observation and parser mapping |
| --- | --- |
| `UID`, `SUMMARY` | Present on each event. Map to `source_id` and `title`. Stable IDs also include the source identifier. |
| Timed `DTSTART`, `DTEND` | The two timed meetings supplied floating times without a TZID or UTC suffix. The parser interprets them in `America/New_York` and serializes the applicable offset. |
| Date-only `DTSTART` | The other events were all-day and omitted `DTEND` and `DURATION`. The parser keeps the start as a date and applies iCalendar's one-day default, with the next date as the exclusive end. |
| `DESCRIPTION`, `LOCATION` | The meetings supplied multiline descriptions and a free-form room name. The parser preserves the description and `location.raw`. Empty descriptions and absent locations become null. |
| `CATEGORIES`, `URL`, `STATUS` | Absent in the capture. Events have an empty categories array and null URL and status. `source_url` remains the subscription URL. |
| `DTSTAMP`, `PRIORITY` | Feed bookkeeping outside the event contract. |
| Recurrence properties | No recurrence rules or exceptions appeared in the capture. The shared parser supplies recurrence handling. |

See the district-only and combined commands in the
[collection instructions](../README.md#collect-bayonne-events).

## Candidate sources

The City of Bayonne, the Recreation Department, Hudson County, and
community organizations are candidates for future work.
