"""Downloader retries with exponential backoff."""

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from scrapy.downloadermiddlewares.retry import RetryMiddleware
from scrapy.http import Request
from twisted.internet.task import deferLater


class BackoffRetryMiddleware(RetryMiddleware):
    """Delay requests selected by Scrapy's retry policy."""

    def process_response(self, request, response, spider=None):
        result = super().process_response(request, response, spider)
        if isinstance(result, Request):
            return self._delay_retry(result, response.headers.get(b"Retry-After"))
        return result

    def process_exception(self, request, exception, spider=None):
        retry = super().process_exception(request, exception, spider)
        if retry is not None:
            return self._delay_retry(retry)
        return None

    def _delay_retry(self, retry: Request, retry_after: bytes | None = None):
        # Import only after Scrapy has installed its configured reactor.
        from twisted.internet import reactor

        delay = max(
            2 ** (retry.meta["retry_times"] - 1), _retry_after_seconds(retry_after)
        )
        return deferLater(reactor, delay, lambda: retry)


def _retry_after_seconds(value: bytes | None) -> float:
    if value is None:
        return 0
    try:
        text = value.decode("ascii").strip()
        if text.isdecimal():
            return int(text)
        when = parsedate_to_datetime(text)
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        return (when - datetime.now(UTC)).total_seconds()
    except (ValueError, OverflowError):
        return 0
