# NJ Bayonne Events

`nj-bayonne-events` is a standalone Scrapy application that collects public
community events in Bayonne, New Jersey, normalizes them into a shared event
contract, and publishes deterministic application-independent JSON.

This repository is currently in **Phase 0: Development Environment**. Application
spiders and event publication are not implemented yet.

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

The container runs as the non-root `vscode` user. The repository workspaceg
remains mounted at `/workspaces/nj-bayonne-events` in the standard Dev
Containers layout.

Run **Dev Containers: Rebuild Container** after changes to the container
configuration. To refresh dependencies after editing `pyproject.toml`, run
`python -m pip install -e '.[dev]'` in the container terminal.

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
pytest --version
ruff check .
ruff format --check .
```

Expect Python 3.12, a nonzero user ID, and an editable `nj-bayonne-events`
installation pointing to the mounted checkout. To verify workspace access and
persistence, run `mktemp .phase0-workspace.XXXXXX` from the repository root in the
container. Check that the generated file appears in the host checkout, rebuild
the container, then confirm the file is still present and remove it.

Once the Scrapy project and tests are added in Phase 2, also run `scrapy list`
and `pytest`.

## Debugging and testing

- Once tests exist, open **Run and Debug** in the container window and select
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

## Project roadmap

See [docs/roadmap.md](docs/roadmap.md) for implementation phases.
