# Creating a new integration from the blueprint

This guide assumes you start from a blueprint repository (e.g.
`ha-integration-blueprint`) — a pre-wired skeleton that already follows the
patterns in [architecture.md](./architecture.md) and
[coding-conventions.md](./coding-conventions.md).

Throughout this guide, `<new-name>` is the kebab-case integration name
(`my-device`), `<new_domain>` is the snake_case Home Assistant domain
(`my_device`), `<NewDomain>` is the PascalCase class prefix (`MyDevice`), and
`<New Name>` is the human-readable label (`My Device`).

## Step 1: Fork the blueprint

```bash
cp -r ha-integration-blueprint ha-<new-name>
cd ha-<new-name>
rm -rf .git
git init
```

## Step 2: Clean blueprint artifacts

These files carry state from the blueprint's release history and must be
reset — the global rename in Step 3 will not fix them:

- **`CHANGELOG.md`** — empty the file (keep only the `# Changelog` heading).
  The first release PR will populate it.
- **First version** — there is no release manifest to reset: the version
  comes from the `vX.Y.Z` tags, and a fresh repository has none, so the first
  release is `1.0.0`. To start pre-1.0, add `.release-autopilot.yml` with
  `initial_version: 0.1.0`.
- **`README.md`** — rewrite from scratch for the new integration. The
  blueprint's README describes setup steps, entity tables, and architecture
  specific to the blueprint; none of that applies. At minimum include: what
  the integration does, how to install, and how to configure. Follow
  [documentation.md](./documentation.md).
- **`CLAUDE.md`** — rewrite its prose sections too, not just the README. The
  blueprint's CLAUDE.md describes a username/password config flow with reauth,
  an `AuthenticationError`, a `_credentials_schema` builder, and a populated
  `TO_REDACT`. If your integration's surface differs (e.g. a local socket or
  any unauthenticated source), those paragraphs become **actively wrong
  documentation** that sends the next agent looking for steps and helpers that
  don't exist. Update the config-flow / API-client / diagnostics sections to
  match what you actually build — the Step 3 rename only swaps identifiers, it
  does not touch prose describing behaviour you removed.
- **Unused blueprint subsystems** — the blueprint ships `repairs.py`, reauth
  steps, a redaction-driven `diagnostics.py`, a sample API client with its
  `<Domain>Post` type and a sample sensor. Delete the ones your integration
  doesn't use, **with their tests, translation keys, icons and the doc
  examples that name them** (e.g. drop `repairs.py` + `test_repairs.py` + the
  `issues.deprecated_api` strings + the `CODE_STYLE.md` pointer if you
  register no issues). Dead sample code inflates the surface, drifts from the
  docs, and muddies the coverage report. The full list is "Dead code and
  template leftovers" in [code-review.md](./code-review.md).
- **`brand/`** — **ask the user** for the icon and logo images (or a URL to
  download them from). Do not generate placeholder artwork or reuse the
  blueprint's assets. The two assets have different aspect ratios:
  - **`icon.png`** + **`icon@2x.png`** — must be **square** (256×256 and
    512×512). This is the small symbol shown in device lists and entity
    cards. Crop or pad the source image to a 1:1 ratio.
  - **`logo.png`** + **`logo@2x.png`** — must be **rectangular / landscape**
    (e.g. 256×128 and 512×256). This is the wider mark shown in the
    integrations page and HACS. Keep the original aspect ratio of the brand
    wordmark; do not force it into a square.
  - **`icon.svg`** — vector version of the icon (square).
  If the user provides a single image, ask whether it should be used as icon,
  logo, or both (and which crop to apply). If you **cannot** ask (autonomous
  run), keep the blueprint placeholders only as a stopgap so validation
  passes, add a tracked TODO to the README, and flag it prominently in your
  final report — never cut a release that still ships the blueprint's artwork.
  Shipping this directory is the **whole** job: HA 2026.3+ serves it directly
  and nothing is submitted to `home-assistant/brands` any more (see
  [architecture.md](./architecture.md)). The only TODO worth tracking is
  getting the *right artwork*, never "register the brand upstream".
- **`.idea/`** — either delete the directory entirely (it can be regenerated
  by the IDE) or rename `ha-integration-blueprint.iml` →
  `ha-<new-name>.iml` and update `modules.xml` to match.
- **`uv.lock`** — delete it; `uv sync` will regenerate it with the correct
  dependencies after you edit `pyproject.toml`.

Files that **stay** (the blueprint ships them and they must survive the fork —
don't delete them, but review them against the new integration):

- **`CODE_STYLE.md`** — keep it; it's the per-repo source of truth this skill
  defers to. Update any prose that no longer matches (same rule as CLAUDE.md).
- **`CONTRIBUTING.md`** — keep it; update repo name / URLs.

### README

Follow [documentation.md](./documentation.md): the header with the
Marketplace exclusion markers and the open in Home Assistant button, the
section order, the writing rules, and the description and topics the catalog
checks. `repository=` in the button is the repository name and `owner=` its
GitHub owner; the Step 3 find-and-replace rewrites the name but not the owner,
so check the link by hand.

**A private repository gets no open in Home Assistant button**, see the
private repository variant in Step 14.

## Step 3: Rename the domain

The blueprint uses `integration_blueprint` as domain and `IntegrationBlueprint`
as the class prefix. Replace globally:

1. Rename `custom_components/integration_blueprint/` →
   `custom_components/<new_domain>/`
2. Find-and-replace in all `.py`, `.json`, `.yaml`, `.md` files:
   - `integration_blueprint` → `<new_domain>`
   - `IntegrationBlueprint` → `<NewDomain>`
   - `Integration Blueprint` → `<New Name>`
   - `ha-integration-blueprint` → `ha-<new-name>`

## Step 4: Update manifest.json

```json
{
  "domain": "<new_domain>",
  "name": "<New Name>",
  "codeowners": ["@<your-github-handle>"],
  "config_flow": true,
  "documentation": "https://github.com/<your-github-org>/ha-<new-name>",
  "integration_type": "<device|hub|service>",
  "iot_class": "<local_polling|cloud_polling|cloud_push|local_push>",
  "issue_tracker": "https://github.com/<your-github-org>/ha-<new-name>/issues",
  "loggers": ["<sdk_package>"],
  "requirements": ["<sdk-package>==<version>"],
  "version": "0.1.0"
}
```

## Step 5: Update hacs.json

```json
{
  "name": "<New Name>",
  "homeassistant": "<latest-ha-version>",
  "hacs": "<min-hacs-version>"
}
```

**Decide `country` here, not later.** The blueprint ships without it because
the sample integration is not tied to any country — a fork has to make the
call. Add the key when the device or service only exists in specific
countries (a national postal service, a regional utility, a city transit
feed):

```json
{
  "name": "<New Name>",
  "country": ["BR"],
  "homeassistant": "<latest-ha-version>",
  "hacs": "<min-hacs-version>"
}
```

- Values are **ISO 3166-1 alpha-2** codes. HACS accepts a single string
  (`"BR"`) or a list (`["NO", "SE", "DK"]`) and rejects anything outside its
  own country list; prefer the list form even for one country so adding a
  second is a one-line diff.
- HACS users can set a country in the HACS options. When they do, a
  repository whose `country` does not include it is **hidden from the
  store** (already-installed repositories stay visible). A repository with no
  `country` is shown to everyone.
- So **omit the key for anything usable worldwide** (a device sold globally,
  a local-protocol integration). Tagging a global integration with the
  author's own country hides it from everyone else; leaving a national
  service untagged only adds noise to other countries' stores.
- Setting `country` also sets the **repository language**: documentation,
  comments, commits, PRs, changelog, issue/PR templates and every public reply
  are written in that country's language, code stays English, and native
  domain terms are never translated — see "Language" in
  `coding-conventions.md`. Translate the forked `.github/` templates and the
  README at fork time, before the first commit. Release notes and
  `CHANGELOG.md` follow on their own: Release Autopilot writes them in pt-BR
  for `["BR"]` (set `language` in `.release-autopilot.yml` for any other
  country).

## Step 6: Update pyproject.toml

- Change `name`, `version` (to `"0.1.0"`), `description`.
- Add the SDK to dev dependencies.
- Update `--cov=custom_components/<new_domain>` in pytest addopts.
- Update `files = ["custom_components/<new_domain>"]` in the mypy section.

## Step 7: Implement the API client

Replace the sample `api/client.py` with a wrapper around the real SDK. The wrapper
must:

1. Map SDK exceptions to the custom exception hierarchy.
2. Use `hass.async_add_executor_job()` for sync SDKs.
3. Never expose raw SDK exceptions above the API boundary.
4. **Make `async_connect` actually prove the connection works.** Many clients
   are lazy — constructing them (`SomeClient(url=...)`) never touches the
   network, so a bad host/path/socket only fails on the first real request. If
   the config flow calls `async_connect()` to validate input, issue a cheap
   round-trip there (a `version()`/`ping()`/list call) and map its failure to
   `CommunicationError`. A bare `try/except` around a lazy constructor is dead
   code and gives false "valid" results. Close the client if the probe fails.
5. **Read SDK data through its public API, not private attributes.** Reach for
   the documented accessor (`obj["field"]`, a property, a method) rather than
   `obj._internal_dict.get(...)`. Private access needs a `# noqa: SLF001`,
   breaks on SDK upgrades, and is a review finding.
6. **Don't carry dead data in the payload.** Every field you compute and put in
   a model should be consumed by an
   entity, attribute, or diagnostic. A value that is computed, typed, and
   redacted but never surfaced is dead weight — either expose it (e.g. as an
   `extra_state_attributes` entry) or stop computing it.

## Step 8: Define data types

In `models/`, one class per file (see "Models" in
[architecture.md](./architecture.md)):
- `config/config_data.py`: `<NewDomain>ConfigData(TypedDict)`, what the config
  flow persists (credentials, or just a host for an unauthenticated source)
- `config/options_data.py`: `<NewDomain>OptionsData(TypedDict, total=False)`
- `runtime_data.py`: `<NewDomain>Data` (client and coordinator) and
  `<NewDomain>ConfigEntry = ConfigEntry[<NewDomain>Data]`
- `<concept>/`: the frozen dataclasses the coordinator returns, with a parser
  for each in `api/parsers/`

**Narrowing `coordinator.data`:** the generic types `coordinator.data` as the
payload type (non-`Optional`), but it is `None` until the first successful
refresh. In the base entity's `available` / accessor properties, assign it to a
local annotated `<NewDomain>Payload | None` and guard `is None` before indexing.
Without the annotation, `strict` mypy flags the `is None` branch as
`unreachable`; with it, the guard type-checks and entities don't crash on the
pre-refresh tick.

## Step 9: Implement the coordinator

In `coordinators/<purpose>_coordinator.py`:
- Set the return type: `DataUpdateCoordinator[PayloadType]`
- Implement `_async_update_data()` → call API client, return typed payload
- Map auth errors → `ConfigEntryAuthFailed`
- Map comms errors → `UpdateFailed`

## Step 10: Add entity platforms

For each platform:
1. Create entity class(es) — one class per entity.
2. Implement `async_setup_entry()` that instantiates and registers entities.
3. Set `PARALLEL_UPDATES` in the platform module: `0` for read-only
   platforms on a coordinator, `1` when the entities send commands.
4. Add the platform to `PLATFORMS` in `__init__.py`.
5. Add translations for entity names and enum states, and icons in
   `icons.json`, never in `_attr_icon`.

## Step 11: Add translations

Update every supported locale file under `translations/` with:
- Config flow step titles, descriptions, data labels
- Error and abort messages
- Entity names and state labels

At minimum ship `en.json`; add other locales as needed. Whatever set you ship,
`test_translations.py` should enforce key parity across all of them.

## Step 12: Write tests (same pass as Steps 7–11)

Tests are not a separate step — write them alongside each module as you
implement it. By the time you reach this checklist item, every `.py` file
under `custom_components/<new_domain>/` should already have its test
counterpart. This step is a verification that nothing was missed.

Mirror the production layout in `tests/`. Target 90% coverage. At minimum:
- `test_init.py` — setup, unload, reload
- `test_config_flow.py` — all flow steps and error paths
- `coordinators/test_<purpose>_coordinator.py` — data fetch and error mapping
- `api/test_client.py` and one file per parser — exception translation
- `test_versions.py` — one Home Assistant version everywhere
- One `test_<platform>.py` per platform
- `test_translations.py` — locale key parity
- `test_diagnostics.py` — redaction

## Step 13: Verify

Run the repo's thin `scripts/lint` wrapper, or the same commands directly:

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy custom_components/<new_domain>
uv run pytest
```

Run the audit script (see "Automated audit" in
[code-review.md](./code-review.md)) until it reports nothing, then the leftover
sweep in "Dead code and template leftovers"
([code-review.md](./code-review.md)): nothing copied from the blueprint may
survive without a consumer, docs included.

Then install it on a live Home Assistant instance with debug logging enabled
for `custom_components.<new_domain>` from the very first run — see
[Validating on a live Home Assistant](./maintenance.md#validating-on-a-live-home-assistant).

## Step 14: Set up GitHub

1. Create the repo at `<your-github-org>/ha-<new-name>` (**public**).
2. Add GitHub topics — at minimum `home-assistant` and `hacs` (HACS
   validation will fail without valid topics).
3. Add the two secrets `release.yml` passes to Release Autopilot:
   `RELEASE_TOKEN` (a PAT with contents and pull-requests write) and
   `ANTHROPIC_API_KEY` (writes the release notes). Use a PAT rather than the
   default `GITHUB_TOKEN`: pushes made with `GITHUB_TOKEN` do not trigger
   workflows, so the release PR would open with **no checks** and branch
   protection would block its merge.
   `gh secret set RELEASE_TOKEN --repo <org>/ha-<new-name> --body "$RELEASE_TOKEN"`
   Verify each value landed **non-empty**: `gh secret set` accepts an empty
   string and still reports success. If reading a token from a `.env`, grep
   the single line (`grep '^<NAME>=' .env | cut -d= -f2-`) instead of sourcing
   the whole file (a `. .env` can silently set the var empty), then confirm
   with `gh secret list`.
4. Push the initial commit.
5. Add branch protection on `main` requiring CI green.
6. `.github/workflows/ci.yml` is already in the blueprint.
7. Enable Dependabot.
8. Cut the first release by merging the release PR Release Autopilot opens
   after the first user-facing commit lands on `main`.

### Private repository variant

An integration may start (or stay) **private** — the flow above changes in
three places:

- **The catalog checks cannot run**: they read the repository through the
  public GitHub API. Home Assistant Autopilot skips them on its own for a
  private repository and runs everything else, so `ci.yml` stays the same and
  they start the day the repository goes public.
- **GitHub topics are not needed** (they exist for the HACS checks).
- **The README header carries no open in Home Assistant button.**
  `my.home-assistant.io` resolves the repository through the same public
  GitHub API, so on a private repository the button lands on something the
  Marketplace cannot install, the same reason the catalog checks are skipped.
  Keep the title and the badges inside the exclusion markers and drop the
  button.
- CodeQL is unavailable on private repos without GitHub Advanced Security —
  skip the `codeql.yml` workflow.

Everything else stays: branch protection, PRs, Release Autopilot,
Dependabot.
Leave a tracked note (README or issue) to flip `hacs: true`, add the topics,
restore the open in Home Assistant button in the README header, and add CodeQL when the repo goes
public — publishing with validation still disabled is a release blocker.
