"""Default settings for collecting public event feeds."""

BOT_NAME = "bayonne_events"
SPIDER_MODULES = ["bayonne_events.spiders"]

ROBOTSTXT_OBEY = True
CONCURRENT_REQUESTS_PER_DOMAIN = 1
DOWNLOAD_DELAY = 1.0
DOWNLOAD_TIMEOUT = 30
RETRY_TIMES = 2

LOG_LEVEL = "INFO"

DOWNLOADER_MIDDLEWARES = {
    "scrapy.downloadermiddlewares.retry.RetryMiddleware": None,
    "bayonne_events.middlewares.BackoffRetryMiddleware": 550,
}
