# Code review checklist

Use this when reviewing a PR against a HA integration that follows the
conventions in this skill. Items are grouped by area; cite the file and line
when flagging a violation. Hard rules first, judgment-calls later.

## Automated audit

Run the audit first; it settles the mechanical items, so the review can go to
what needs reading:

```sh
python3 <skill directory>/scripts/audit_integration.py <repository>
```

It lists one finding per line and exits 1 when there is any. It needs a Python
at least as new as the syntax of the repository. A finding outside the scope of
the PR is a note for the maintainer.

## Lifecycle and failure paths

Read [lifecycle.md](./lifecycle.md) for any change that touches a task, a
connection, a subprocess or a timer. Then look for these, the most frequent
real defects:

- A resource acquired before its release is registered.
- `entry.async_create_task` on something that sleeps or loops.
- An error swallowed into `[]`, 0 or `False`, which the caller takes for a real
  answer.
- A transient failure classified as an authentication error, or one that
  discards a refresh token.
- A payload parsed outside the `try` that maps the client errors.
- Devices or entities removed because one poll came back empty.
- An entity command that lets the client error escape.
- An update listener next to `async_update_reload_and_abort`.
- An editable host used as `unique_id`.
- A secret or identifier in a log line, a `repr`, a chained traceback, the
  diagnostics or a fixture.

## Coordinators (`coordinators/`)

- Return type is `DataUpdateCoordinator[PayloadType]` with a concrete
  frozen dataclass — never `Any` or bare `dict`.
- `_async_update_data()` maps auth errors → `ConfigEntryAuthFailed` and
  comms errors → last known data within `FAILURE_GRACE_PERIOD`, then
  `UpdateFailed`. No raw upstream/SDK exception escapes.
- First setup uses `await coordinator.async_config_entry_first_refresh()`,
  not `async_refresh()`. **Accepted local-push variant:** a non-blocking
  `entry.async_create_task(hass, coordinator.async_refresh())` when the
  transport is slow/intermittent by nature (e.g. passive BLE via proxies) and
  the degradation strategy is documented — don't flag it in that case.
- `always_update=False` whenever the payload supports `__eq__` cleanly.
- Setup failures use the exception that matches the cause: `ConfigEntryNotReady`
  when a retry can fix it, `ConfigEntryAuthFailed` for credentials,
  `ConfigEntryError` when neither can (see "Setup failures" in
  `architecture.md`). Flag a permanent condition raised as `ConfigEntryNotReady`,
  any of the three raised from a platform's `async_setup_entry`, and a setup
  failure that is also logged by hand.
- A PR adding a second coordinator must justify it by **different polling
  cadence** (not per-entity or per-platform splitting), put it in its own
  file under `coordinators/`, and surface it as a distinct field in
  `runtime_data`.

## API client (`api/`)

- SDK exceptions are mapped to the `<Domain>ApiClientError` hierarchy; no raw
  SDK exception escapes the wrapper.
- `async_connect` (or whatever the config flow calls to validate) issues a
  real round-trip, not just a lazy constructor. Flag a `try/except` wrapping
  only `SomeClient(url=...)` — lazy clients never raise there, so it's dead
  code and the flow reports invalid input as valid.
- SDK data is read through the public API (`obj["field"]`, a property, a
  method), not private attributes. Flag `obj._private...` with a `# noqa:
  SLF001` where a documented accessor exists.
- No dead fields in the payload: every value computed into the coordinator
  payload / data TypedDict is consumed by an entity, attribute, or diagnostic.
  Flag a field that is computed and typed but never surfaced.

## Authentication and sessions

See "Authentication and sessions" in [architecture.md](./architecture.md).

- The runtime doesn't log in with the password on every start or on every
  token expiry when the upstream offers OAuth2, an API key or a refresh
  token. Flag a client that keeps only the password and a session held in
  memory.
- A rotating refresh token is persisted on every rotation, in a private
  `Store` (or in `entry.data` only when nothing reloads the entry on data
  changes). The store is removed in `async_remove_entry`.
- Renewal is driven by the token's expiry, under a lock, not by the polling
  interval.
- Reauth is reachable only from a real credentials rejection. Flag a 401 from
  a token exchange, or a second 401 with a fresh token, mapped to the
  authentication error.

## Config flow (`config_flow.py`)

- Steps wired where applicable: `async_step_user`, `async_step_reauth` →
  `async_step_reauth_confirm`, `async_step_reconfigure`, and
  `async_get_options_flow`. **Reauth is not mandatory** — an unauthenticated
  source (local socket, anonymous HTTP) legitimately omits the reauth steps and
  the `AuthenticationError` type. Don't flag their absence; do flag reauth
  scaffolding left in for a source that can't authenticate.
- `unique_id` set from a stable identifier; aborts on duplicate.
- Entry **title** is a stable, human-distinguishing value (the host, socket
  path, account, or device name) — not a hard-coded constant. Two entries of
  the same integration must be tellable apart in the UI. Flag a fixed string
  literal as the title when the integration supports multiple entries.
- `_validate` and the schema-builder helper are extracted, not inlined per
  step. The builder is often credential-shaped, but may instead build a
  host/socket field — match the integration's actual input.
- Every error/abort string resolves through `translations/`, not hardcoded.

## File organisation

- One class per file, with no exceptions. Flag any module with two or more
  top-level classes, private ones included (migration debt, not a blocker, when
  the PR does not touch that file).
- The root of the integration holds only what Home Assistant looks up by name,
  plus `const.py`. Flag a new helper module there: it belongs to the package of
  its concept.
- Every platform is a package, and its `__init__.py` has only
  `PARALLEL_UPDATES` and `async_setup_entry`.
- A package mixes no subjects, and the names in it do not repeat its name.

## Models

- Frozen dataclass with slots, holding fields and properties that only read
  them. Flag `from_api`, `from_json`, `to_dict` or any I/O in a model: the
  conversion goes to `api/parsers/`.
- `TypedDict` only for real JSON: entry data, options, diagnostics, raw
  responses.

## Entities

- One class per entity. No generic class parametrised by an
  `EntityDescription` subclass with `value_fn` / `action_fn` callables.
- Naming `<Domain><Name><Platform>` (e.g. `<Domain>BatterySensor`).
- A fixed value is an `_attr_*` constant of the class, and a value that can
  change is a `@property`. Flag any `_attr_*` assigned in `__init__` or in a
  method, and a property that returns a constant. State the entity owns is a
  private field with a property (see "Properties and `__init__`" in
  `coding-conventions.md`).
- `__init__` omitted when it would only call `super().__init__(...)`.
- Icons in the entity class. Flag an `entity` section in `icons.json`, and an
  `entity_description` that only holds fixed values.
- Base entity sets `_attr_has_entity_name = True` and `device_info` as a
  `@property`; `_attr_attribution` only when the integration has a
  third-party data source to credit — don't demand an attribution string
  from a purely local device integration.
- Maintenance/telemetry entities (signal strength, firmware version,
  secondary battery) carry `_attr_entity_category = EntityCategory.DIAGNOSTIC`.
  User-tunable settings exposed as entities use `EntityCategory.CONFIG`.
- Rarely-useful entities set `_attr_entity_registry_enabled_default = False`.
- No explicit `_attr_should_poll = False` — already inherited from
  `CoordinatorEntity`.
- Accessors that read `coordinator.data` narrow it through a local
  `<Domain>Payload | None` and guard `is None` (it is `None` before the first
  refresh, despite the non-`Optional` generic). Flag direct
  `self.coordinator.data["..."]` indexing with no guard, and flag a guard
  written without the `| None` annotation (strict mypy marks it `unreachable`).
- Member order inside the class: `_attr_*` constants → `__init__` (if any)
  → `@property`s → HA lifecycle coroutines (`async_added_to_hass`, ...)
  → other public methods → private methods.

## Automation triggers and conditions

- New triggers and conditions live on the `trigger.py` / `condition.py`
  platforms with matching `triggers.yaml` / `conditions.yaml`, translated
  names and descriptions, and icons. Flag any new `device_trigger.py`,
  `device_condition.py` or `device_action.py` — device automations accept no
  new implementations.
- `async_attach_runner` returns its unsubscribe callback, and tests cover
  validation, firing and removal.

## Async patterns

- No blocking I/O inside a coroutine — sync SDK calls wrapped in
  `await hass.async_add_executor_job(fn, *args)`.
- `await asyncio.sleep(...)` only — never `time.sleep()` in a coroutine.
- No bare `asyncio.create_task(coro)`. Per-entry work uses
  `entry.async_create_task(...)`; long-lived per-entry listeners/supervisors
  use `entry.async_create_background_task(...)`; only entry-independent work
  uses `hass.async_create_task(...)`. Flag a push listener or reconnect
  supervisor started with anything else.
- `homeassistant.util.dt.utcnow()` over `datetime.now(UTC)` (HA helper is
  patchable in tests).

## Runtime data

- All state lives on `entry.runtime_data: <Domain>Data`. No
  `hass.data[DOMAIN]`.
- `<Domain>Data` is a frozen dataclass in `models/runtime_data.py`.

## Typing

- No `typing.Any`, `object` as a value, bare `dict`/`list`/`tuple`/`set`,
  `dict[str, Any]`, or `Mapping[str, Any]`.
- `cast("TypedDictName", value)` at HA framework boundaries that return
  permissive types (`entry.data`, etc.).
- Any `# type: ignore[override]` carries a one-line reason.
- `except A, B:` without parentheses (PEP 758) is valid — do not flag it as a
  bug.

## Imports & module hygiene

- No `from __future__ import annotations`; it is redundant on Python 3.14.
- Type-only imports live inside `if TYPE_CHECKING:`.
- Same-package imports are relative (`from .module import ...`).
- `noqa` only for unavoidable framework constraints (e.g. `ARG001`).

## Constants

- New values reused across modules or representing a domain concept (default
  scan interval, MIN/MAX bounds, multi-file payload keys) live in `const.py`.
- One-shot literals stay inline — no premature extraction.

## Docstrings & comments

- Every new public class, function, method, and `@property` has a docstring.
- Single-line preferred. Multi-line docstrings put the summary on the
  **second** line (D213) and have no blank line before a class docstring
  (D211).
- New comments only explain *why* a non-obvious choice was made. Comments
  describing *what* the code does, or section dividers like
  `# --- section ---`, should be flagged.

## Logging

- Uses package-level `LOGGER` from `const.py`.
- Lazy `%`-formatting, never f-strings. No secrets in any log line.
- Level matches the event: `debug` (poll summaries), `info` (lifecycle),
  `warning` (recoverable), `error`/`exception` (unrecoverable).
- Inside `except:` blocks, prefer `LOGGER.exception("msg")` over
  `LOGGER.error("msg", exc_info=True)`.

## Translations

- Every new user-facing string has an entry in `en.json` AND every other
  locale file under `translations/`.
- `test_translations.py` still passes (locale key parity).

## Diagnostics & repairs

- Any new sensitive field added to the payload appears in `TO_REDACT` in
  `diagnostics.py`, and identifiers count as sensitive (see "Diagnostics" in
  `architecture.md`). An **empty `TO_REDACT` is valid** when the entry holds no
  secrets (e.g. just a socket path) — don't demand redaction of non-secrets.
- `repairs.py` and `test_repairs.py` exist only if the integration actually
  registers issues. If it doesn't, both should have been deleted, with the
  `issues.*` strings and any doc pointing at them (see "Dead code and template
  leftovers" below). Flag a `repairs.py` that registers nothing.
- New issues registered via the repairs flow have translated strings under
  `issues.<issue_id>`.
- The issue id contains the entry id, and the issue is deleted in
  `async_remove_entry`. `is_fixable=True` only when the flow fixes something.

## Exception hierarchy

- New exceptions subclass `<Domain>ApiClientError` (or one of its
  `Authentication` / `Communication` subclasses), live one-per-file under
  `exceptions/`, and are re-exported from `exceptions/__init__.py`.

## Tests

- New code is covered — the coverage gate in `pyproject.toml` still passes.
- No real network calls. The API client is mocked at class level at both
  the `__init__` and `config_flow` import sites.
- Async methods mocked with `AsyncMock`.

## Dead code and template leftovers

Nothing ships without a consumer, whether it came from the blueprint or was
left behind by a removed feature. Check this on every review and in the same
PR that removes or replaces a feature: when a login flow, an endpoint or a
platform is replaced, its types, constants, strings, tests and docs go in
that PR too.

What counts as a leftover:

- **Code.** A module nothing imports; a class, TypedDict or dataclass nothing
  references (and its re-export); a constant in
  `const.py` used only by itself; an exception class never raised; a helper
  only its own test calls.
- **Blueprint samples.** The sample API client and its `<Domain>Post`
  model (`models/post/`, `API_BASE_URL` pointing at jsonplaceholder),
  the sample `title` sensor, `repairs.py` with the `deprecated_api` issue,
  reauth/reconfigure steps for a source that cannot authenticate, and, in an
  integration repo, `sdk-template/` with `tests/test_sdk_template.py`.
- **Strings and assets.** Translation keys no code path reaches, in every
  locale: `issues.<id>` with no `async_create_issue`, `exceptions.<key>` with
  no raise site, `config.error.<reason>` the flow never returns,
  `entity.<platform>.<key>` with no matching `_attr_translation_key`.
  `icons.json` keys without an action, and the blueprint's brand
  placeholders. Keep the `config.abort` keys Home Assistant's helpers use
  implicitly (`already_configured`, `reauth_successful`,
  `reconfigure_successful`, `unique_id_mismatch`) even though no literal
  appears in the code.
- **Tests and fixtures** for code that no longer exists, and fixtures no test
  requests.
- **Dependencies** in `pyproject.toml` or `manifest.json` `requirements` that
  nothing imports any more.
- **Docs.** `CODE_STYLE.md`, `CLAUDE.md`, `CONTRIBUTING.md` and `README.md`
  examples that name identifiers the repo doesn't have: `<Domain>Post`,
  `post.py`, `DataUpdateCoordinator[<Domain>Post]`, `<Domain>Switch` or
  `<Domain>CancelButton` in a sensor-only integration, a "see the example
  helper in `repairs.py`" pointer after `repairs.py` is gone. Replace them
  with the repo's real names, or drop the sentence. A doc that points at a
  missing file or class sends the next agent looking for it.

A quick sweep (quote the `--include` globs: zsh expands them otherwise):

```sh
# blueprint sample identifiers anywhere in the repo
grep -rnI -E 'integration_blueprint|IntegrationBlueprint|Post\b|post\.py|jsonplaceholder|API_BASE_URL|deprecated_api|sdk_template' \
  --exclude-dir={.git,.venv,.pytest_cache,.mypy_cache,.ruff_cache} --exclude=uv.lock --exclude=CHANGELOG.md .

# models with no consumer (the audit script covers the constants)
cd custom_components/<domain>
find models -name '*.py' ! -name '__init__.py' | while read -r file; do
  class=$(grep -oE '^class [A-Za-z]+' "$file" | cut -d' ' -f2)
  [ -n "$class" ] && ! grep -rlw "$class" --include='*.py' . | grep -v "^./$file$" | grep -qv '__init__.py$' \
    && echo "unused model: $class ($file)"
done
```

Then check by hand what grep can't: every backticked identifier in the docs
exists in the code, and every translation and icon key has the consumer
listed above.

## Manifest & release metadata

- `manifest.json` `version` is **not** bumped in a feature PR — the release
  PR writes it, with the version derived from the Conventional Commit types,
  so the commit type must match the change (`feat` / `fix` / `!`).
- `codeowners` still accurate.
- `hacs.json`, the dev pin and the harness hold the same, latest, Home Assistant
  version.
- `hacs.json` `country` matches reality: present (ISO 3166-1 alpha-2) when the
  device or service only exists in specific countries, absent when the
  integration works worldwide. A wrong tag hides the repository from HACS
  users who filter by another country.
- When `country` is set, docs, comments, commits, PR text, changelog headings
  and `.github/` templates are in that country's language, identifiers are
  English, and native domain terms are left untranslated ("Language" in
  `coding-conventions.md`). Write the review itself in that language too.

## Quality scale

- After the per-area checks, run the change through the quality scale rules in
  [quality-scale.md](./quality-scale.md) and list the rules it misses with
  their tier. Gaps outside the scope of the change are a note for the
  maintainer, not a blocker; a rule the change itself breaks (a new platform
  without `PARALLEL_UPDATES`, a new user-facing error without a translation)
  is a finding.

## Commit message

- Conventional Commits format: `feat`/`fix`/`perf`/`refactor`/...
- Subject line is imperative, lowercase, no trailing period — in the
  repository language (the `country` language when set, English otherwise);
  type and scope are always English.
- `BREAKING CHANGE:` footer present for any major-bump change.

## Verification gate

- The lint commands and `pytest` were run locally and passed before review —
  via the repo's thin `scripts/lint` wrapper (which only chains
  `ruff format --check`, `ruff check`, `mypy <path>`, `pytest`) or by
  invoking the same commands directly, prefixed with `uv run` in uv-managed
  repos.
