"""Exercise the collection command against an offline HTTP feed."""

import json
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from time import monotonic

import pytest

_FIXTURE = Path(__file__).parent / "fixtures" / "events.ics"


@pytest.mark.parametrize(
    ("status", "body", "robots", "exit_code", "log_message"),
    [
        (200, _FIXTURE.read_bytes(), b"", 0, "'item_scraped_count': 6"),
        (200, b"BEGIN:VCALENDAR\nVERSION:2.0\nEND:VCALENDAR\n", b"", 0, "finished"),
        (200, b"not a calendar", b"", 1, "CalendarParseError"),
        (404, b"", b"", 1, "calendar request failed"),
        (429, b"", b"", 1, "calendar request failed"),
        (
            200,
            b"",
            b"User-agent: *\nDisallow: /calendar\n",
            1,
            "Forbidden by robots.txt",
        ),
    ],
)
def test_collection_exit_status(status, body, robots, exit_code, log_message, tmp_path):
    source = "bayonne_public_library"
    snapshot = tmp_path / "events" / f"{source}.json"
    aggregate = tmp_path / "events" / "all.json"
    metadata = tmp_path / "metadata.json"
    snapshot.parent.mkdir()
    for path in (snapshot, aggregate):
        path.write_bytes(b"[\n]\n")
    prior = {
        "event_count": 0,
        "last_successful_collection": "2026-03-01T00:00:00+00:00",
    }
    metadata.write_text(json.dumps({"schema_version": 1, "sources": {source: prior}}))
    feed_requests = []

    class FeedHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/robots.txt":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(robots)
            elif (
                self.headers.get("Accept") == "text/calendar"
                and self.headers.get("User-Agent") == "nj-bayonne-events"
            ):
                feed_requests.append(monotonic())
                self.send_response(status)
                if status == 429 and len(feed_requests) == 2:
                    self.send_header("Retry-After", "3")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_error(406)

    with HTTPServer(("127.0.0.1", 0), FeedHandler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "from bayonne_events import collect;"
                    "import sys;"
                    "collect.BayonnePublicLibrarySpider.feed_url = sys.argv.pop(1);"
                    "raise SystemExit(collect.main())",
                    f"http://127.0.0.1:{server.server_port}/calendar",
                    "--source",
                    source,
                    "--data-dir",
                    str(tmp_path),
                    "--window-start",
                    "2026-03-08",
                    "--window-end",
                    "2026-03-09",
                ],
                cwd=_FIXTURE.parents[2],
                capture_output=True,
                text=True,
                timeout=30,
            )
        finally:
            server.shutdown()
            thread.join()

    assert result.returncode == exit_code, result.stderr
    assert log_message in result.stderr

    assert snapshot.read_bytes() == aggregate.read_bytes()
    published = json.loads(snapshot.read_bytes())
    updated = json.loads(metadata.read_bytes())
    assert updated["schema_version"] == 1
    entry = updated["sources"][source]
    if exit_code:
        assert snapshot.read_bytes() == b"[\n]\n"
        assert entry == {**prior, "status": "failed"}
    else:
        assert len(published) == (6 if body == _FIXTURE.read_bytes() else 0)
        assert entry["status"] == "success"
        assert entry["event_count"] == len(published)
        assert (
            entry["last_successful_collection"] != prior["last_successful_collection"]
        )

    if status == 429:
        first, second, third = feed_requests
        assert second - first >= 1
        assert third - second >= 3
