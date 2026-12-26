# Testing patterns

## Structure

Tests live in `tests/`, mirroring the production layout:

```
tests/
├── conftest.py              # shared fixtures
├── __init__.py
├── test_init.py             # setup, unload, removal hooks
├── test_config_flow.py      # user/reauth/reconfigure flows
├── test_diagnostics.py      # redaction, payload shape
├── test_repairs.py          # only if repairs.py exists (issue registry)
├── test_translations.py     # locale key parity + no-empty-values
├── test_versions.py         # one Home Assistant version everywhere
├── api/
│   ├── test_client.py       # requests, exception mapping
│   └── parsers/             # one test file per parser
├── coordinators/            # data update, error mapping
├── entities/                # base entity classes
├── flows/                   # options flow
└── sensor/, switch/, ...    # one test file per entity
```

`test_versions.py` keeps the Home Assistant version in one piece:

```python
def test_home_assistant_version_is_the_same_everywhere() -> None:
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    minimum = json.loads(Path("hacs.json").read_text(encoding="utf-8"))["homeassistant"]
    development = pyproject["dependency-groups"]["dev"]
    assert f"homeassistant=={minimum}" in development
    assert f"pytest-homeassistant[bluetooth]=={minimum}" in development
```

## Coverage gate

Enforce a minimum coverage via `pyproject.toml` (`--cov-fail-under=N`).

- **Default target: 90%** for integrations and companion SDKs alike, including
  hardware-heavy paths (BLE, USB, proprietary binary protocols) — mock the
  transport/byte layer rather than lowering the bar.
- **The repo's own configured gate is the source of truth.** Whatever
  `--cov-fail-under` the repo's `pyproject.toml` / `CODE_STYLE.md` sets wins —
  a higher gate (e.g. 95) *or* a lower one (e.g. an SDK at 60). The blueprint
  itself sets 90.
  In review, treat a gate below 90 as drift worth flagging (debt to repay), not
  a failure to block on; never "fail" a repo for honouring its own lower gate.

## conftest.py pattern

```python
import copy
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest

if TYPE_CHECKING:
    from collections.abc import Generator

SAMPLE_PAYLOAD = { ... }  # realistic sample data

@pytest.fixture
def sample_payload() -> dict:
    return copy.deepcopy(SAMPLE_PAYLOAD)

@pytest.fixture(autouse=True)
def fail_on_deprecated_usage(caplog) -> Generator:
    yield
    assert not [
        record.getMessage()
        for phase in ("setup", "call")
        for record in caplog.get_records(phase)
        if record.name == "homeassistant.helpers.frame"
    ]

@pytest.fixture
def mock_api_client(sample_payload) -> Generator:
    with patch(
        "custom_components.<domain>.<Domain>ApiClient"
    ) as mock_class:
        instance = mock_class.return_value
        instance.async_get_data = AsyncMock(return_value=sample_payload)
        yield instance

@pytest.fixture
async def setup_integration(hass, mock_api_client):
    from pytest_homeassistant.common import MockConfigEntry
    from custom_components.<domain>.const import DOMAIN

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={...},
        unique_id="...",
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
```

This is the harness of Home Assistant 2026.11 and later. How it differs from
the previous one, `pytest-homeassistant-custom-component`, is in
[maintenance.md](./maintenance.md).

Import something from the integration at the top of `conftest.py`. Without it, a
test file run alone may fail with `Integration not found`.

`fail_on_deprecated_usage` turns every deprecation or misuse that Home
Assistant reports into a failure, so it is found here and not on the release
that removes the API.

## Mocking strategy

- Mock the API client at class level via `patch()`.
- Use `AsyncMock` for all async methods.
- For integrations with SDKs, patch both `__init__.<Domain>ApiClient` AND
  `config_flow.<Domain>ApiClient` (the import site).
- Use factory functions for SDK data objects (e.g. `make_client()`,
  `make_node()`) when the SDK exposes dataclasses.
- Never call real network APIs in tests.
- Prefer to fake the edge (the methods of the library, or a local server that
  speaks the protocol) over the integration's own client: those tests survive a
  restructuring and also cover the client.
- **A mock only fails in ways the real collaborator can.** Raise the exception
  class and shape the SDK really raises (a bare `TimeoutError()`, not
  `TimeoutError("timed out")`), and never make a method raise when the real one
  swallows the error and returns. Otherwise the test passes over the bug.

## Check that the test can fail

A new test is worth something only if it fails without the code it covers: undo
that line, see it fail, put it back. The ones that most often survive are:

- the polling interval (assert its value, not that one poll happened);
- the timeout (use a request that never answers, not an injected
  `TimeoutError`) and the status threshold (test a 404, not only a 503);
- what runs before the first refresh (set up with the upstream offline);
- the listener removed on unload, and the set of already known items;
- one cookie jar per account (two entries that must not share a session);
- grace periods and timeouts, when the test derives from the same constant:
  assert the value once.

`freezer` also stops the clock of the event loop: a test with a live connection or
a child process hangs under it, and waits for real, short times instead. Freeze
the time before the setup, or every timer started before it fires at once.

In the teardown of a fixture `caplog.messages` is empty, so a check there always
passes: use `caplog.get_records("call")`.

`async_block_till_done(wait_background_tasks=True)` never returns while a
supervisor runs. Wait for the effect instead.

Home Assistant gives a device that was deleted and comes back its name and area
again, so comparing the registry before and after misses the removal. Listen to
`EVENT_DEVICE_REGISTRY_UPDATED` and assert that there was none.

## Failure paths every integration tests

- The poll **after** a failed one recovers without a reload.
- Diagnostics of an entry whose setup failed.
- The coordinator built outside of a setup, to prove that it passes
  `config_entry`: inside one, Home Assistant fills it in from the context.
- A malformed payload, a missing field and an empty list on the first refresh.
- A timeout during a token renewal keeps the refresh token.
- Every entity command when the client fails: a translated
  `HomeAssistantError`.
- Reauth with another account aborts.
- Reauth, reconfigure and options run on a **loaded** entry and set it up
  exactly once more. On an entry that was never loaded, a double reload is
  invisible.
- An item that disappears and returns gets all of its entities back, with every
  platform loaded.
- Removing a device from an entry that is **unloaded**, not from one whose data
  was set to `None`.
- Diagnostics: no secret or identifier of the fixture appears anywhere in
  `json.dumps(result)`. Checking key by key misses the ones nobody listed.
- What [lifecycle.md](./lifecycle.md#what-to-test) lists, when it applies.

The test configuration folder has no `.storage` on a clean clone. A test that
writes a file there creates the folder first, or it only passes where the suite
ran before.

## Fixtures never contain real secrets

Fixtures, captures, and sample payloads use **synthetic values only** — never
real device credentials, cryptographic keys, unlock codes, tokens, MAC
addresses, or account/device nicknames. These repos are public and published
(GitHub, PyPI): a real key in a fixture is a credential leak, and the only
remediation is rotating the credential on the physical device — long after
every mirror has a copy.

- Build fixtures with realistic **shapes** and obviously fake values.
- When a real protocol capture seeds a fixture (golden tests), re-key and
  redact it before committing, and verify the parser still round-trips the
  sanitised bytes.
- **The MAC, IP, device id, key or token of the maintainer's own device is
  real data**, even when it is only a handy value to paste in a test. When the
  device is configured in a reachable Home Assistant, compare the fixtures
  with its config entries and device registry before committing, without
  printing the values.
- If a real credential was ever committed, rotating it is part of the fix —
  rewriting git history alone does not un-leak it.

## Translation tests

`test_translations.py` parametrises over every locale file in `translations/`
and asserts its flattened key set is identical to `en.json`:

```python
@pytest.mark.parametrize("locale", OTHER_LOCALES)  # discovered from translations/
def test_translation_keys_match(locale):
    # load en.json and the locale file
    # assert flatten_keys(en) == flatten_keys(locale)
```

Also assert there are **no empty translation values** across every locale — an
empty string passes key-parity but renders as a blank label in the UI:

```python
def test_no_empty_translation_values():
    for path in translation_files():
        data = load(path)
        for key in flatten_keys(data):
            assert resolve(data, key), f"{path.name}: empty value for {key}"
```

## CI/CD pipeline

CI is composed from the **reusable workflows in `roquerodrigo/workflows`** and
the **Home Assistant Autopilot action** — do not hand-roll the jobs in each repo. A standard integration `ci.yml` calls:

- **lint** — `roquerodrigo/workflows/.github/workflows/python-lint.yml@main`:
  `uv run ruff check`, `uv run ruff format --check`, and `uv run mypy` (the
  mypy target comes from `[tool.mypy] files` in the consumer's
  `pyproject.toml`, so CI and local runs check the same paths).
- **tests** — `python-test.yml@main`: `uv run pytest`; the coverage gate lives
  in the consumer's `pyproject.toml`.
- **validate** — a job named `Home Assistant Marketplace` that checks out the
  repository and runs [Home Assistant Autopilot](https://github.com/marketplace/actions/home-assistant-autopilot)
  (`roquerodrigo/home-assistant-autopilot@latest`), the action from the GitHub
  Marketplace: layout, `hacs.json`, agreement of the declared versions,
  download size, hassfest and the catalog checks of the Home Assistant
  Marketplace. It takes **no inputs**: it reads the domain and the category
  from the repository, and skips the catalog checks of a **private** repo,
  which the Marketplace cannot list.
- **update-pr-branch** — `update-pr-branch.yml@main` keeps PRs in sync with
  `main`.

`lint` gates `tests` and `validate` via `needs:` so a single style issue
doesn't waste downstream minutes, and a `concurrency` block cancels superseded
pull-request runs.

Separate workflows in the same repo:

- **codeql** — `codeql.yml@main`, weekly security scan.
- **auto-assign** — `auto-assign.yml@main`, assigns issues/PRs to the owner.
- **release** (`release.yml`) — gated on a **successful CI run** rather than on
  the push itself (`workflow_run` on CI completion, `push` event only, so a
  green PR run cannot cut a release). The `release` job runs Release
  Autopilot, which keeps the release PR (`release/main`) up to date and, on
  its merge, tags the version and publishes the GitHub release; a second step
  of Home Assistant Autopilot, `command: publish`, then attaches the zip that
  `hacs.json` names, refusing a tag the manifest version disagrees with.
  `RELEASE_TOKEN` is a PAT — pushes made with `GITHUB_TOKEN` trigger no
  workflows, leaving the release PR without checks.
  The version files (`manifest.json`, `pyproject.toml`, `uv.lock`) are
  detected on their own; `.release-autopilot.yml` is only needed for
  anything else.

```yaml
# .github/workflows/release.yml (jobs)
  release:
    if: >-
      github.event.workflow_run.event == 'push' &&
      github.event.workflow_run.conclusion == 'success'
    runs-on: ubuntu-latest
    timeout-minutes: 15
    permissions:
      contents: write
      pull-requests: write
    steps:
      - id: release
        uses: roquerodrigo/release-autopilot@latest
        with:
          token: ${{ secrets.RELEASE_TOKEN }}
          anthropic-api-key: ${{ secrets.ANTHROPIC_API_KEY }}

      - if: steps.release.outputs.released == 'true'
        uses: roquerodrigo/home-assistant-autopilot@latest
        with:
          command: publish
          tag: ${{ steps.release.outputs.tag }}
```

```yaml
# .github/workflows/ci.yml (the validate job)
  validate:
    name: Home Assistant Marketplace
    needs: lint
    runs-on: ubuntu-latest
    timeout-minutes: 20
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      - uses: roquerodrigo/home-assistant-autopilot@latest
```

## Running tests locally

```bash
# first time setup
uv sync --group dev --group lint

# verify — scripts/lint is a thin wrapper that only chains these commands;
# use it when the repo ships one, or run them directly:
uv run ruff format --check .
uv run ruff check .
uv run mypy custom_components/<domain>   # or src/ for an SDK
uv run pytest
```
