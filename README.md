# NJ Bayonne Events

`nj-bayonne-events` is a standalone Scrapy application that collects public
community events in Bayonne, New Jersey, normalizes them into a shared event
contract, and publishes deterministic application-independent JSON.

The Bayonne Public Library spider collects LibCal events using the shared
Pydantic model and [JSON Schema](schemas/event.schema.json).

## Prerequisites

- Windows, macOS, or Linux
- Docker with Docker Desktop or Docker Engine running
- Visual Studio Code
- The VS Code **Dev Containers** extension
- Git

Host Python and host package installation are intentionally not required.

## Open in the Dev Container

1. Clone or open this repository in VS Code.
2. Install the Dev Containers extension if it is not already available.
3. Run **Dev Containers: Reopen in Container** from the Command Palette.
4. On first creation, VS Code builds the container and runs
   `python -m pip install --upgrade pip && python -m pip install -e '.[dev]'`.

The container runs as the non-root `vscode` user. The repository workspace
remains mounted at `/workspaces/nj-bayonne-events` in the standard Dev
Containers layout.

Run **Dev Containers: Rebuild Container** after changes to the container
configuration. To refresh dependencies after editing `pyproject.toml`, run
`python -m pip install -e '.[dev]'` in the container terminal.

## Use host Git credentials

Open the workspace with **Dev Containers: Reopen in Container**. VS Code
copies the host `.gitconfig` on startup and reuses a configured host credential
helper for HTTPS remotes. The container also registers this workspace path in
its own Git configuration so Git accepts the mounted checkout when file
ownership differs from the container user. For SSH remotes, start the SSH agent on the host and load
the key you already use for Git with `ssh-add` before opening the container.
On Windows, the agent is the **OpenSSH Authentication Agent** service.
[VS Code guide to sharing Git credentials](https://code.visualstudio.com/remote/advancedcontainers/sharing-git-credentials)

In the VS Code container terminal, check your Git identity and remote access:

```sh
git status
git var GIT_AUTHOR_IDENT
git ls-remote origin HEAD
```

For SSH, `ssh-add -l` in the container terminal also shows whether the
forwarded agent has a key loaded.

## Installed development tools

The container installs the project dependencies and development tools defined
in `pyproject.toml`:

- Python 3.12
- Scrapy
- Pydantic
- `icalendar`
- `recurring-ical-events`
- Pytest
- Ruff
- Git

No dependencies should be installed directly on the host.

## Validation commands

Run the following commands inside the Dev Container:

```sh
python --version
id -u
python -m pip list --editable
scrapy version
scrapy list
pytest
ruff check .
ruff format --check .
```

Expect Python 3.12, a nonzero user ID, and an editable `nj-bayonne-events`
installation pointing to the mounted checkout. To verify workspace access and
persistence, run `mktemp .phase0-workspace.XXXXXX` from the repository root in the
container. Check that the generated file appears in the host checkout, rebuild
the container, then confirm the file is still present and remove it.

Run `scrapy list` from the repository root. It should list
`bayonne_board_of_education` and `bayonne_public_library`. The offline Pytest
suite covers project discovery, the event contract, calendar parsing, crawl
outcomes, JSON publication, and rollback. To validate an existing successful snapshot, run
`python -m bayonne_events.exporters.validate data`. The GitHub Actions section
below shows how to validate a fresh live collection in a temporary directory.
Run `pytest tests/test_event.py` for model and schema tests or
`pytest tests/test_ical.py` for the offline calendar fixtures. See the
[parser documentation](docs/architecture.md#icalendar-parser) for the
Python entry point and window arguments.

## Collect Bayonne events

Run from the repository root inside the Dev Container.

```sh
scrapy crawl bayonne_public_library
scrapy crawl bayonne_board_of_education
python -m bayonne_events.collect --source bayonne_board_of_education
python -m bayonne_events.collect --source bayonne_public_library
python -m bayonne_events.collect
```

Use the Python command in scripts that need a nonzero exit status on collection
failure. A valid empty calendar succeeds. Both commands default to a 90-day
window beginning today in `America/New_York`. To set inclusive start and
exclusive end dates, pass `-a window_start=YYYY-MM-DD -a window_end=YYYY-MM-DD`
to Scrapy or `--window-start YYYY-MM-DD --window-end YYYY-MM-DD` to the Python
command. An omitted end defaults to 90 days after the selected start.

The Scrapy commands emit standardized items. The Python command defaults to
both sources. Use `--source` to select a source or repeat it to select several.
The command writes refreshed source arrays to
`data/events/bayonne_board_of_education.json` and
`data/events/bayonne_public_library.json` and combines validated snapshots in
`data/events/all.json`. A single-source refresh carries forward any previously
published snapshot for the other source. Use `--data-dir PATH` to isolate a
run's output. The command records source status, event count, and the last
successful collection time in `data/metadata.json`.

A successful empty collection writes an empty array for that source. If any
requested source fails, the command returns nonzero and preserves the last
successful event files, counts, and timestamps while recording the failure in
metadata. See the
[publication contract](docs/data-contract.md#publication) for the output
format.

## GitHub Actions

**Pull request checks** runs Ruff linting, the Ruff format check, and offline
Pytest on Python 3.12. **Collect Bayonne events** runs on the default branch
daily at 11:23 UTC. To trigger it manually, open **Actions → Collect Bayonne
events → Run workflow** and select the default branch. Scheduled and manual runs
share one concurrency group. An active run finishes before another starts.
GitHub may replace an older pending run when a new one enters the group.

The workflow collects both sources into a temporary runner directory and
validates the source arrays, consolidated array, and metadata. To run those
same steps in the Dev Container:

```sh
snapshot_dir=$(mktemp -d)
python -m bayonne_events.collect --data-dir "$snapshot_dir" &&
  python -m bayonne_events.exporters.validate "$snapshot_dir"
```

By default the runner discards its temporary output. With explicit approval
for artifact retention, set the repository Actions variable
`ENABLE_EVENT_ARTIFACTS` to `true`. Each successful run then retains its
validated snapshot as a distinct run artifact for up to 30 days. A failed or
invalid collection leaves existing artifacts and tracked data untouched.
Check the failed run's logs in Actions for the collection or validation error.
The workflows use a read-only repository token.

## Debugging and testing

- Open **Run and Debug** in the container window and select
  **Python: Pytest** to launch the test suite with the debugger.
- Pytest discovery is configured for the `tests/` directory.
- Ruff is configured as the Python formatter, with formatting on save.
- Recommended VS Code extensions are declared in
  `.devcontainer/devcontainer.json`.

## Troubleshooting

If the container cannot build or reopen:

1. Run `docker version` on the host and confirm it reports a server version.
   If access is denied, use a session with access to the running Docker engine.
2. Reopen VS Code and retry **Dev Containers: Rebuild Container**.
3. Check Docker and Dev Container logs in the VS Code Output panel.
4. Do not fall back to installing project dependencies on the host.

### Codex in VS Code

The Dev Container creates a private Codex state directory in the container
user's home. If an existing container shows “ChatGPT hit a snag” and the
**Codex** Output channel says `CODEX_HOME` does not exist, run
`mkdir -p -m 700 /home/vscode/.codex` in the Dev Container terminal, then run
**Developer: Reload Window**. Open Codex and sign in with ChatGPT when prompted.

## Project documentation

- [Architecture](docs/architecture.md) covers the collection flow, repository
  layout, and operational assumptions.
- [Event data contract](docs/data-contract.md) defines the public JSON records.
- [Event sources](docs/sources.md) documents the live library and district
  feeds and their field mappings.
- [Roadmap](docs/roadmap.md) tracks implementation phases.
