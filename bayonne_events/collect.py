"""Run the library crawl with a process exit status for collection failures."""

import argparse

from scrapy.crawler import CrawlerProcess
from scrapy.utils.project import get_project_settings

from bayonne_events.spiders.bayonne_public_library import BayonnePublicLibrarySpider


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window-start", metavar="YYYY-MM-DD")
    parser.add_argument("--window-end", metavar="YYYY-MM-DD")
    args = parser.parse_args()
    process = CrawlerProcess(get_project_settings())
    crawler = process.create_crawler(BayonnePublicLibrarySpider)
    process.crawl(crawler, window_start=args.window_start, window_end=args.window_end)
    process.start()
    if crawler.spider is None or crawler.stats is None:
        return 1
    return int(
        not crawler.spider.collection_succeeded
        or crawler.stats.get_value("finish_reason") != "finished"
        or bool(crawler.stats.get_value("finish_reason_error"))
        or bool(crawler.stats.get_value("item_dropped_count"))
    )


if __name__ == "__main__":
    raise SystemExit(main())
