"""Offline checks for the Scrapy project entry point."""

import subprocess
import sys
from pathlib import Path


def test_scrapy_lists_spiders() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "scrapy", "list"],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert not result.stderr
    assert result.stdout.splitlines() == [
        "bayonne_board_of_education",
        "bayonne_public_library",
    ]
