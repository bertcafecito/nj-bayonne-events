"""Collect and publish public Bayonne event calendars."""

import argparse
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scrapy import signals
from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings

from bayonne_events.exporters.json import publish, record_failure
from bayonne_events.models.event import Event
from bayonne_events.pipelines import prepare_snapshot
from bayonne_events.spiders.bayonne_board_of_education import (
    BayonneBoardOfEducationSpider,
)
from bayonne_events.spiders.bayonne_public_library import BayonnePublicLibrarySpider
from bayonne_events.spiders.ical import ICalendarSpider

logger = logging.getLogger(__name__)
SOURCES = {
    spider.name: spider
    for spider in (BayonnePublicLibrarySpider, BayonneBoardOfEducationSpider)
}


class SourceCrawl:
    def __init__(
        self,
        process: CrawlerProcess,
        spider: type[ICalendarSpider],
        window_start: str,
        window_end: str | None,
    ) -> None:
        self.source = spider.name
        self.records: list[dict] = []
        self.failed = False
        self.crawler = process.create_crawler(spider)
        self.crawler.signals.connect(self.capture, signal=signals.item_scraped)
        for signal in (signals.spider_error, signals.item_error, signals.item_dropped):
            self.crawler.signals.connect(self.mark_failed, signal=signal)
        process.crawl(
            self.crawler, window_start=window_start, window_end=window_end
        ).addErrback(self.crawl_error)

    def capture(self, item):
        self.records.append(item)

    def mark_failed(self):
        self.failed = True

    def crawl_error(self, failure):
        logger.error("%s: crawl failed: %s", self.source, failure.getErrorMessage())
        self.mark_failed()

    def snapshot(self) -> list[Event]:
        spider = self.crawler.spider
        stats = self.crawler.stats
        if (
            self.failed
            or spider is None
            or stats is None
            or not spider.collection_succeeded
            or stats.get_value("finish_reason") != "finished"
            or stats.get_value("finish_reason_error")
        ):
            raise ValueError("crawl did not complete successfully")
        return prepare_snapshot(
            self.records,
            source=self.source,
            window_start=spider.window_start,
            window_end=spider.window_end,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        choices=SOURCES,
        action="append",
        help="source to collect (repeatable, defaults to all sources)",
    )
    parser.add_argument("--window-start", metavar="YYYY-MM-DD")
    parser.add_argument("--window-end", metavar="YYYY-MM-DD")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    selected = dict.fromkeys(args.source or SOURCES)
    window_start = (
        args.window_start
        or datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    )
    process = CrawlerProcess(get_project_settings())
    crawls = [
        SourceCrawl(process, SOURCES[source], window_start, args.window_end)
        for source in selected
    ]
    process.start()

    snapshots = {}
    failed = []
    for crawl in crawls:
        try:
            snapshots[crawl.source] = crawl.snapshot()
        except (ValueError, TypeError, KeyError):
            logger.exception("%s: collection failed", crawl.source)
            failed.append(crawl.source)

    if not failed:
        try:
            publish(args.data_dir, snapshots)
        except (OSError, ValueError, TypeError, KeyError):
            logger.exception("Publication failed for %s", ", ".join(selected))
            failed.extend(selected)

    if failed:
        try:
            record_failure(args.data_dir, *failed)
        except (OSError, ValueError, TypeError, KeyError):
            logger.exception(
                "Could not record failure metadata for %s", ", ".join(failed)
            )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
