"""Collect and publish the Bayonne Public Library calendar."""

import argparse
import logging
from pathlib import Path

from scrapy import signals
from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings

from bayonne_events.exporters.json import publish, record_failure
from bayonne_events.pipelines import prepare_snapshot
from bayonne_events.spiders.bayonne_public_library import BayonnePublicLibrarySpider

logger = logging.getLogger(__name__)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window-start", metavar="YYYY-MM-DD")
    parser.add_argument("--window-end", metavar="YYYY-MM-DD")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()
    process = CrawlerProcess(get_project_settings())
    crawler = process.create_crawler(BayonnePublicLibrarySpider)
    source = BayonnePublicLibrarySpider.name
    records = []
    crawl_failed = False

    def capture(item):
        records.append(item)

    def mark_failed():
        nonlocal crawl_failed
        crawl_failed = True

    crawler.signals.connect(capture, signal=signals.item_scraped)
    for signal in (signals.spider_error, signals.item_error, signals.item_dropped):
        crawler.signals.connect(mark_failed, signal=signal)
    deferred = process.crawl(
        crawler, window_start=args.window_start, window_end=args.window_end
    )

    def crawl_error(failure):
        logger.error("%s: crawl failed: %s", source, failure.getErrorMessage())
        mark_failed()

    deferred.addErrback(crawl_error)
    process.start()
    spider = crawler.spider
    stats = crawler.stats
    try:
        if (
            crawl_failed
            or spider is None
            or stats is None
            or not spider.collection_succeeded
            or stats.get_value("finish_reason") != "finished"
            or stats.get_value("finish_reason_error")
        ):
            raise ValueError("crawl did not complete successfully")
        events = prepare_snapshot(
            records,
            source=source,
            window_start=spider.window_start,
            window_end=spider.window_end,
        )
        publish(args.data_dir, {source: events})
    except (OSError, ValueError, TypeError, KeyError):
        logger.exception("%s: collection or publication failed", source)
        try:
            record_failure(args.data_dir, source)
        except (OSError, ValueError, TypeError, KeyError):
            logger.exception("%s: could not record failure metadata", source)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
