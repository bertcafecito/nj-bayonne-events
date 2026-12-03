"""Verify district mapping and publication from two offline HTTP calendars."""

import json
import subprocess
import sys
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread

from bayonne_events.exporters.validate import validate_snapshot

FIXTURES = Path(__file__).parent / "fixtures"
DISTRICT = "bayonne_board_of_education"
LIBRARY = "bayonne_public_library"


def test_two_source_collection(tmp_path):
    feeds = tmp_path / "feeds"
    feeds.mkdir()
    district_feed = feeds / "district.ics"
    district_feed.write_bytes((FIXTURES / "district.ics").read_bytes())
    # Serve the same UIDs for both sources to exercise source namespacing.
    (feeds / "library.ics").write_bytes(district_feed.read_bytes())
    (feeds / "robots.txt").touch()
    output = tmp_path / "output"
    handler = partial(SimpleHTTPRequestHandler, directory=feeds)
    with HTTPServer(("127.0.0.1", 0), handler) as server:
        base_url = f"http://127.0.0.1:{server.server_port}"
        command = [
            sys.executable,
            "-c",
            "from bayonne_events import collect;"
            "collect.BayonneBoardOfEducationSpider.feed_url = "
            f"'{base_url}/district.ics';"
            f"collect.BayonnePublicLibrarySpider.feed_url = '{base_url}/library.ics';"
            "raise SystemExit(collect.main())",
            "--data-dir",
            str(output),
            "--window-start",
            "2026-12-01",
            "--window-end",
            "2027-01-01",
        ]

        def collect(*options):
            return subprocess.run(
                [*command, *options],
                cwd=FIXTURES.parents[1],
                capture_output=True,
                text=True,
                timeout=30,
            )

        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = collect()
            assert result.returncode == 0, result.stderr
            validate_snapshot(output)
            events_dir = output / "events"
            metadata = output / "metadata.json"
            district, closure = json.loads(
                (events_dir / f"{DISTRICT}.json").read_bytes()
            )
            assert district["source_id"] == "meeting@example.org"
            assert district["source"] == DISTRICT
            assert district["source_name"] == "Bayonne Board of Education"
            assert district["source_url"] == f"{base_url}/district.ics"
            assert district["title"] == "Example Board Meeting"
            assert district["description"] == "Open workshop\nRegular meeting"
            assert district["start_datetime"] == "2026-12-15T17:30:00-05:00"
            assert district["end_datetime"] == "2026-12-15T21:00:00-05:00"
            assert district["timezone"] == "America/New_York"
            assert district["location"]["raw"] == "Example High School"
            assert district["categories"] == []
            assert district["url"] is district["status"] is None
            assert closure["all_day"]
            assert closure["start_datetime"] == "2026-12-17"
            assert closure["end_datetime"] == "2026-12-18"
            assert closure["description"] is closure["location"] is None
            aggregate = json.loads((events_dir / "all.json").read_bytes())
            assert len({event["id"] for event in aggregate}) == 4

            original_files = {path: path.read_bytes() for path in events_dir.iterdir()}
            prior = json.loads(metadata.read_bytes())["sources"]
            result = collect("--source", DISTRICT)
            assert result.returncode == 0, result.stderr
            validate_snapshot(output)
            assert {path: path.read_bytes() for path in events_dir.iterdir()} == (
                original_files
            )
            refreshed = json.loads(metadata.read_bytes())["sources"]
            assert refreshed[LIBRARY] == prior[LIBRARY]
            assert refreshed[DISTRICT] != prior[DISTRICT]

            district_feed.write_bytes(b"not an iCalendar feed")
            result = collect()
            assert result.returncode == 1, result.stderr
            assert "CalendarParseError" in result.stderr
            assert {path: path.read_bytes() for path in events_dir.iterdir()} == (
                original_files
            )
            failed = json.loads(metadata.read_bytes())["sources"]
            assert failed[LIBRARY] == refreshed[LIBRARY]
            assert failed[DISTRICT] == {**refreshed[DISTRICT], "status": "failed"}
        finally:
            server.shutdown()
            thread.join()
