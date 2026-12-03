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
the format-level mapping below. Phase 5 will inspect the live subscription
with Scrapy, confirm which properties and timezone forms the feed supplies,
and update the mapping before implementing the spider.

| iCalendar property | Parser mapping |
| --- | --- |
| `UID` | `source_id` and input to deterministic event identity |
| `SUMMARY` | `title` |
| `DESCRIPTION` | `description` |
| `DTSTART` | `start_datetime`, with the value type and zone determining `all_day` and `timezone` |
| `DTEND` or `DURATION` | Exclusive `end_datetime` |
| `LOCATION` | `location.raw` and structured fields remain null for free-form text |
| `CATEGORIES` | All source category labels in `categories` |
| `URL` | `url` |
| `STATUS` | `status`, normalized to lowercase |
| `RRULE`, `RDATE`, `EXDATE`, `RECURRENCE-ID` | Bounded expansion, additional and excluded dates, and occurrence exceptions |

Set `source` and `source_name` from spider configuration and `source_url` from
the subscription URL. Honor series and occurrence cancellations and preserve
event URLs supplied by the feed. A library event may take place elsewhere, so
an absent `LOCATION` produces a null location.

The planned in-container spider command is
`scrapy crawl bayonne_public_library`. The publication entry point will be
documented when aggregation is implemented.

## Candidate sources

Bayonne Board of Education, the City of Bayonne, the Recreation Department,
Hudson County, and community organizations are candidates for future work.
