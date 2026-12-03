# Roadmap

This roadmap records completed and planned implementation phases. A checkbox
is checked only after the corresponding work is implemented and validated.

## Phase 0: Development Environment

- [x] Create a VS Code Dev Container based on an official Microsoft Python 3.12 image.
- [x] Configure a non-root container user and essential development utilities.
- [x] Define runtime and development dependencies in `pyproject.toml`.
- [x] Configure editable installation in the Dev Container.
- [x] Configure repository-level VS Code Python, Pytest, Ruff, and debugging settings.
- [x] Document container prerequisites and validation commands.
- [x] Build and start the container with the Dev Containers CLI. Verify non-root
      execution, workspace write access and persistence, Python, editable
      installation, Scrapy and Pytest availability, and both Ruff checks.
- [x] Verify **Dev Containers: Reopen in Container** in the VS Code UI.
- [ ] Verify [host Git identity and remote access](../README.md#use-host-git-credentials)
      from the reopened container.

The checked CLI validation reflects the previous run. A fresh validation is
pending because the current Windows session received access-denied errors
reading Docker configuration and connecting to the Docker engine named pipe.
Use the [README validation steps](../README.md#validation-commands) after
reopening in VS Code.

## Phase 1: Project Planning and Documentation

- [x] Add [architecture documentation](architecture.md).
- [x] Add the authoritative [event data contract](data-contract.md).
- [x] Add [source documentation](sources.md).
- [x] Finalize the [repository layout and operational assumptions](architecture.md#operational-assumptions).

Phase 1 establishes the documentation baseline. Live feed inspection and
confirmation of the provisional library mappings are Phase 5 deliverables.

## Phase 2: Scrapy Project Initialization

- [x] Initialize the Scrapy project structure.
- [x] Configure Scrapy settings and logging.
- [x] Add a deterministic offline test baseline.
- [x] Validate `scrapy list`.

In the Dev Container, `scrapy list` exited successfully with no registered
spiders. The offline Pytest smoke test and both Ruff checks passed.

## Phase 3: Standardized Event Model

- [x] Implement the Pydantic event contract.
- [x] Add machine-readable JSON schema.
- [x] Add model validation tests.

The offline Dev Container suite passed, including model validation,
recurrence identity, JSON round trips, and schema consistency. Both Ruff
checks passed.

## Phase 4: Reusable iCalendar Parser

- [x] Implement network-free iCalendar parsing.
- [x] Support recurrence, exceptions, exclusions, cancellations, all-day events,
      time zones, DST transitions, and missing or malformed fields.
- [x] Add offline fixture-based parser tests.

The Dev Container suite and both Ruff checks passed. The parser accepts
explicit local date bounds and distinguishes a valid empty result from an
unusable calendar. See [parser usage and failure handling](architecture.md#icalendar-parser).

## Phase 5: Bayonne Public Library Spider

- [x] Inspect the live iCalendar feed and document mappings.
- [x] Implement the `bayonne_public_library` spider.
- [x] Validate live collection in the container.

Offline Dev Container tests cover successful, empty, malformed, failed HTTP,
and robots-blocked collections. On December 3, 2026, the live crawl returned
HTTP 200 and emitted 119 events with retries disabled. A separate inspection
of the raw feed confirmed the [source mappings](sources.md#bayonne-public-library)
and reproduced 119 distinct events in the default window.

## Phase 6: JSON Export and Aggregation

- [x] Implement normalization, validation, deduplication, and date filtering.
- [x] Implement atomic deterministic JSON publication.
- [x] Produce source and consolidated event files and metadata.
- [x] Test valid empty collections and preservation of previous output.

The live Dev Container collection produced and validated 119 events in
both output arrays and recorded the successful run in metadata. The
48-test offline suite and both Ruff checks passed.

## Phase 7: GitHub Actions Automation

- [x] Add pull-request linting, formatting, and tests.
- [x] Add guarded daily and manual collection workflows.
- [x] Prevent overlapping runs and preserve successful output.
- [x] Verify pull-request checks and a manual default-branch run on GitHub.

Both workflow definitions passed Actionlint. In the Dev Container, both Ruff
checks and all 53 offline tests passed. A live collection into an isolated
directory produced 119 events and passed the workflow's JSON validator.
The project maintainer confirmed that both GitHub-hosted workflows passed.
[Artifact retention](../README.md#github-actions) defaults to off.

## Phase 8: MVP Engineering Review

- [x] Run the complete test and quality suite.
- [x] Review data contract, source assumptions, operational behavior, and
      documentation.

On December 3, 2026, the existing Dev Container ran as UID 1000 with
Python 3.12.11, Scrapy 2.20.0, and an editable install in the writable
workspace. Scrapy discovered `bayonne_public_library`. All 53 offline
tests passed, both Ruff checks passed, and Actionlint 1.7.11 accepted both
workflows. The snapshot validator accepted the checked-in data and a fresh
live collection of 119 events written to a temporary directory.

The review confirmed the version 1 contract, the LibCal mappings, and the
distinction between a valid empty collection and a failed crawl. Local
replacement is atomic per file. Use one collector per output directory,
and account for possible mixed generations when reading across files
during publication. See the [operational assumptions](architecture.md#operational-assumptions).

The separate Git remote-access check from the container failed with SSH
`Permission denied (publickey)`. Fresh rebuild and mount-persistence
verification were outside this review of the running container.

## Phase 9: Bayonne Board of Education iCalendar Source

- [x] Retrieve the [district iCalendar feed](sources.md#bayonne-board-of-education)
      in the Dev Container, verify crawl access, and document observed field
      mappings, timezone behavior, and any source-specific quirks.
- [x] Add the `bayonne_board_of_education` spider using the shared iCalendar
      parser and the existing event contract.
- [x] Register the source for collection and validation, and include its source
      snapshot in the consolidated feed and collection metadata.
- [x] Add offline fixture tests for the feed mappings and verify two-source
      publication, including preservation of successful snapshots on failure.
- [x] Validate a live collection in the Dev Container and document how to
      collect the district feed on its own and alongside the library feed.

On December 3, 2026, Scrapy retrieved the district subscription with robots
checks enabled. The live district-only run published 16 events to a temporary
directory. The combined run published 135 events, with 16 from the district
and 119 from the library. Both outputs passed snapshot validation. Scrapy
discovered both spiders, all 54 offline tests passed, and both Ruff checks
passed in the Dev Container. See the [collection commands](../README.md#collect-bayonne-events).
