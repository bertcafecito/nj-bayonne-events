"""Collect the public Bayonne Public Library LibCal calendar."""

from collections.abc import AsyncIterator
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from scrapy import Request, Spider
from scrapy.http import Response
from twisted.python.failure import Failure

from bayonne_events.parsers.ical import parse_icalendar


class BayonnePublicLibrarySpider(Spider):
    name = "bayonne_public_library"
    custom_settings = {"USER_AGENT": "nj-bayonne-events"}
    source_name = "Bayonne Public Library"
    feed_url = "https://bayonnelibrary.libcal.com/ical_subscribe.php?src=p&cid=17197"

    def __init__(
        self,
        window_start: str | None = None,
        window_end: str | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        today = datetime.now(ZoneInfo("America/New_York")).date()
        self.window_start = date.fromisoformat(window_start) if window_start else today
        self.window_end = (
            date.fromisoformat(window_end)
            if window_end
            else self.window_start + timedelta(days=90)
        )
        if self.window_start >= self.window_end:
            raise ValueError("Expected window_start before window_end")
        self.collection_succeeded = False

    async def start(self) -> AsyncIterator[Request]:
        yield Request(
            self.feed_url,
            headers={"Accept": "text/calendar"},
            callback=self.parse,
            errback=self.request_failed,
        )

    def parse(self, response: Response, **kwargs) -> list[dict]:
        events = parse_icalendar(
            response.body,
            source=self.name,
            source_name=self.source_name,
            source_url=self.feed_url,
            window_start=self.window_start,
            window_end=self.window_end,
        )
        items = [event.model_dump(mode="json") for event in events]
        self.collection_succeeded = True
        return items

    def request_failed(self, failure: Failure) -> None:
        self.logger.error("%s: calendar request failed: %s", self.name, failure.value)
