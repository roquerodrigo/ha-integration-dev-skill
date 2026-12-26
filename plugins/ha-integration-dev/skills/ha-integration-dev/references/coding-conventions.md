# Coding conventions

## Language

- Code is written in English: file names, class names, variable names,
  dictionary keys, identifier strings.
- User-facing strings live in `translations/<locale>.json` only. `en.json` is
  always present; a country-specific integration also ships its country's
  locale.
- **A country-specific repository speaks that country's language everywhere a
  human reads prose.** When `hacs.json` declares `country`, everything below is
  written in the language of that country (`["BR"]` → Brazilian Portuguese).
  Without `country` — or when the listed countries do not share a language —
  all of it stays English.
  - Documentation: README, `CONTRIBUTING.md`, `SECURITY.md`, every other
    Markdown doc, docstrings and code comments.
  - Git history: commit subjects and bodies, PR titles and descriptions.
  - Releases: release notes and `CHANGELOG.md`. Release Autopilot writes
    them in pt-BR on its own when `hacs.json` declares `["BR"]`; for another
    country set `language` (or `changelogs`) in `.release-autopilot.yml`.
  - Public communication: issues, issue and PR comments, review comments,
    discussions, the issue templates and the PR template under `.github/`.
  - Repository metadata: the GitHub description, and `description` in
    `pyproject.toml`.
- **Code stays English regardless of `country`**: the language of the prose
  never leaks into identifiers, file names, branch names, keys or log
  messages. Whatever a tool parses is code too: the Conventional Commits type
  and scope (`feat(sensor): adiciona a bandeira tarifária`), the
  `BREAKING CHANGE:` footer, workflow and job ids, labels. `translations/en.json`
  is still required next to the country's locale.
- **Native domain terms keep their original language, in code and in prose.**
  They are the ubiquitous language shared with the users and with the upstream
  service, and a translation only forces everyone to map it back: write
  `bandeira_tarifaria`, `unidade_consumidora`, `cep`, `Linha`, not
  `tariff_flag`, `consumer_unit`, `zip_code`, `Line`. Everything around the
  term is English (`fetch_bandeira_tarifaria`, `UnidadeConsumidoraSensor`).
  Identifiers drop diacritics (`estacao`); prose and translated strings keep
  them (`estação`).

## Typing

Strict typing is the bar, enforced by mypy. Integrations enable a curated set
of strict flags in `pyproject.toml` (see the template below) rather than
`strict = true`, which fights HA's framework types; SDKs, which own their whole
type surface, should run `strict = true`.

Banned: `typing.Any`, `object` as a value type, bare `dict` / `list` /
`tuple` / `set`, `dict[str, Any]`, `Mapping[str, Any]`.

Required:
- `@dataclass(frozen=True, slots=True)` for the models, and `TypedDict` only for
  what really is JSON (see "Models" in `architecture.md`).
- Named `type` aliases for recursive / shared shapes: `JsonPrimitive`,
  `JsonValue`, `JsonObject` in `models/json_types.py`.
- `frozenset[str]` / `tuple[str, ...]` for fixed string collections.
- `cast("TypedDictName", value)` at HA framework boundaries that hand us a
  permissive type (e.g. `entry.data` → `MappingProxyType[str, Any]`).

When narrowing an HA callback signature, add `# type: ignore[override]` with
a one-line comment.

## Naming

- Public classes prefixed with `<Domain>` — a PascalCase form of the
  integration's domain (e.g. `IntegrationBlueprint` for domain
  `integration_blueprint`).
- Platform entities end with the platform type: `…Sensor`,
  `…BinarySensor`, `…Switch`, `…Button`, `…Lock`.
- Exception classes end with `Error`.
- Private attributes / functions prefixed with `_`.

## File organisation

The layout, the packages and the rules for models are in
[architecture.md](./architecture.md). The three load-bearing rules:

- **One class per file, with no exceptions**, grouped in packages by concept.
- **Models are clean**: frozen dataclasses with fields and properties that only
  read them. Conversion lives in `api/parsers/`.
- **One entity per class.** Never share a generic class parametrised by an
  `EntityDescription` subclass with callable fields like `value_fn` or
  `action_fn`. Encode behaviour directly via `@property` and class-level
  `_attr_*` constants.

## Constants

- A value lives in `const.py` if it is **reused across modules** or is a
  **domain concept** (e.g. `DEFAULT_SCAN_INTERVAL`, `MIN_TEMPERATURE`,
  payload keys read in more than one file).
- Literals used exactly once stay inline — no premature extraction.
- `DOMAIN` and `LOGGER` always live in `const.py`; `ATTRIBUTION` too, but
  only when the integration has a third-party data source to credit (see
  "Properties and `__init__`" below).

## File / class member order

Within an entity class, declare members top-to-bottom in this order:

1. Class-level `_attr_*` constants (`_attr_has_entity_name`,
   `_attr_attribution`, etc.).
2. `__init__` (only when needed — see "Properties and `__init__`" below).
3. `@property` methods, public first then private.
4. HA lifecycle coroutines (`async_added_to_hass`, `async_will_remove_from_hass`).
5. Other public methods.
6. Private methods (`_method`).

## Properties and `__init__`

One rule decides the form of every entity property: **a fixed value is an
`_attr_*` constant of the class; a value that can change is a `@property`.**

```python
class <Domain>ModeSensor(<Domain>Entity, SensorEntity):
    """Current mode of the device."""

    _attr_translation_key = "mode"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = MODES

    @property
    def unique_id(self) -> str:
        """Return a stable unique id for this entity."""
        return f"{self.coordinator.config_entry.entry_id}_mode"

    @property
    def native_value(self) -> str | None:
        """Return the mode the device last reported."""
        return self.coordinator.data.mode
```

- **A state value is the same in every language.** Automations compare it. An enum
  returns its key and the translation files hold the label; a text built in the
  code is never translated.
- **Always constants**: `translation_key`, `icon`, `device_class`, `state_class`, units,
  `options`, `entity_category`, `supported_features`, minimum, maximum and step.
  A list goes in a module constant, since ruff rejects a literal one in a class
  (`RUF012`). They become a property only when they depend on the instance, such as the
  device class of a meter that may be gas or water.
- **Always properties**: `unique_id`, `device_info`, `available`, the state and
  `extra_state_attributes`.
- **Never assign `_attr_*` in `__init__` or in a method.** State the entity owns
  itself, in a push-driven or assumed-state entity, is a private field read by
  a property:

  ```python
  def __init__(self, coordinator: <Domain>Coordinator) -> None:
      """Start with an unknown state."""
      super().__init__(coordinator)
      self._is_locked: bool | None = None

  @property
  def is_locked(self) -> bool | None:
      """Return whether the bolt is out."""
      return self._is_locked
  ```

- **Everything about an entity is declared in its class**, the icon included:
  `_attr_icon` when it is fixed, an `icon` property when it follows the state.
  No `entity` section in `icons.json`, and no `entity_description` object holding
  what a constant can say. Two things stay in files because Home Assistant reads
  them only there: names and state labels, which need a translation per
  language, and the icons of actions, triggers and conditions.
- When `__init__` would only call `super().__init__(...)`, omit it.
- `_attr_attribution` is required **only when the integration has a third-party
  data source** (a cloud service, a public API) to credit. A purely local
  integration does not invent one.

This is a **blueprint invariant**: it holds even if a repo's older
`CODE_STYLE.md` permits other forms.

## Entity categories and registry defaults

- Use `EntityCategory.DIAGNOSTIC` for maintenance/telemetry entities
  (signal strength, firmware version, secondary battery readings).
- Use `EntityCategory.CONFIG` for user-tunable settings exposed as entities.
- Set `_attr_entity_registry_enabled_default = False` for entities that are
  rarely useful (so they exist but stay hidden until enabled).
- Don't set `_attr_should_poll = False` explicitly — coordinator-based
  entities already inherit that from `CoordinatorEntity`.

## Async patterns

- Never call blocking I/O in a coroutine. Wrap sync SDK calls with
  `await hass.async_add_executor_job(fn, *args)`.
- Never `time.sleep()` in a coroutine — use `await asyncio.sleep(...)`.
- Never a bare `asyncio.create_task(coro)` — HA neither tracks nor cancels
  it. Pick the helper that matches the task's lifetime:
  - `entry.async_create_task(hass, coro)` for short work scoped to a config
    entry. Unload **awaits it for up to 10 s and does not cancel it**.
  - `entry.async_create_background_task(hass, coro, name)` for anything that
    sleeps, loops or waits (push listeners, reconnect supervisors): it does
    not block startup and is cancelled on unload.
  - `hass.async_create_task(coro)` only for work that outlives any single
    entry.
- Use `homeassistant.util.dt.utcnow()` over `datetime.now(UTC)`. The HA helper
  is patchable in tests.
- Tasks, connections, subprocesses and timers follow
  [lifecycle.md](./lifecycle.md).

## Schemas

From Home Assistant 2026.10 on, schemas use `probatio` (`probatio.Schema`,
`probatio.Required`, `probatio.In`). `voluptuous` still works at runtime
through a shim, but `async_show_form(data_schema=...)` and
`async_register(schema=...)` are typed with `probatio.Schema`, so mypy rejects
it. Below 2026.10, keep `voluptuous`.

## Imports

- No `from __future__ import annotations`: from Python 3.14 on, annotations are
  already evaluated only when read, so names imported under `TYPE_CHECKING` need
  no quotes and no import. Quotes remain where the name is evaluated right away:
  in `cast("Name", value)` and in the brackets of a base class
  (`DataUpdateCoordinator["<Domain>Status"]`).
- Relative imports (`from .module import …`, `from ..models import …`).
- Type-only imports inside `if TYPE_CHECKING:` block.
- `noqa` comments reserved for unavoidable framework constraints (e.g.
  `ARG001` for HA callback parameters). A rule the whole repo disagrees with is
  ignored once in `pyproject.toml`, never with a `noqa` on every line.

## Docstrings

Style: PEP 257 with the **D211 + D213** pair (which is what `ignore = ["D203", "D212"]` selects in ruff).

- Every public class, function, method (including `@property`), and
  `__init__` has a docstring (Ruff D102/D107).
- A single-line docstring is preferred:
  ```python
  def foo() -> int:
      """Return the current count."""
  ```
- A multi-line docstring puts the summary on the **second** line (D213):
  ```python
  def foo() -> int:
      """
      Return the current count.

      The count resets at midnight UTC.
      """
  ```
- Class docstrings start immediately after the `class` line (D211 — no
  blank line between).
- Module-level docstring at the top of every `.py` file.

## Comments vs docstrings

- **Docstrings document the public contract** — what callers can rely on.
  Always required on public APIs.
- **Comments document the *why*** behind a non-obvious choice in the
  implementation. Default to writing none.
- Never describe *what* the code does in a comment — well-named identifiers
  already do that.
- No section dividers (`# --- section ---`).

## Logging

- Use the package-level `LOGGER` from `const.py`
  (`LOGGER: Logger = getLogger(__package__)`).
- Lazy `%`-formatting, never f-strings:
  ```python
  LOGGER.warning("Refresh failed: %s", exception)  # correct
  LOGGER.warning(f"Refresh failed: {exception}")  # wrong
  ```
- Levels: `debug` (poll summaries, and every ambiguous response accepted
  instead of raised), `info` (lifecycle), `warning` (recoverable),
  `error`/`exception` (unrecoverable).
- Use `LOGGER.exception("msg")` inside `except:` blocks — it logs the
  traceback automatically. Don't use `LOGGER.error(..., exc_info=True)`
  when `.exception(...)` will do.
- Never log secrets, nor a whole request, response or payload that may carry
  them. This includes `debug`: users attach debug logs to public issues.
- **Sanitizing the message is not enough.** When the original exception may
  contain a credential (a URL with a token in the query string), raise the clean
  one `from None`: with `from exception` the traceback still prints it. Log
  the path of a URL at most: tokens travel in path parameters too.
- Secret fields of a dataclass use `field(repr=False)`, or any `%s` prints them.

## Error messages

Format: `"Failed to <verb> <object>: <cause>"`. Keep them short and
grep-able. Pre-validate inputs before network calls.

```python
raise <Domain>ApiClientError(
    f"Failed to fetch device status: {response.status}"
)
```

## Python version notes

- On `requires-python >= 3.14`, the parenthesis-free multi-type `except`
  (PEP 758, e.g. `except ValueError, TypeError:`) is valid syntax. Do **not**
  flag it as a bug or "Python 2 leftover" — it is equivalent to
  `except (ValueError, TypeError):`.
- The minimum Home Assistant in `hacs.json` is always the latest release (see
  "Home Assistant version" in [maintenance.md](./maintenance.md)), so every
  installation runs Python 3.14 and its syntax is available.

## Conventional commits

All repos use Conventional Commits. Release Autopilot derives the next
version from them; whether a release opens at all depends on what the commits
change for users, not on their type (see the notes below the table).

| Type | Bump | Notes |
|---|---|---|
| `feat` | minor | new user-visible functionality |
| `fix` | patch | bug fix |
| `perf` | patch | runtime performance |
| `deps` | patch | dependency bumps — not in the Conventional Commits spec but used by Dependabot |
| `refactor` | none | no behaviour change |
| `test` | none | test-only changes |
| `docs` | none | docs only |
| `build` | none | build system / packaging |
| `ci` | none | CI/CD config |
| `style` | none | formatting only |
| `chore` | none | catch-all maintenance |

Subject line: imperative mood, lowercase, no trailing period.
Use scopes when useful: `fix(sensor): handle None battery value`.
`BREAKING CHANGE:` footer bumps major (works with any type).

- **Before `1.0.0`** a breaking change bumps the minor and a `feat` the patch.
- **Every commit since the last tag is read** for the notes, whatever its
  type — there are no hidden types. A release opens only when something
  matters to users; a breaking commit always opens one. `ci`, `test`, dev
  dependencies and lockfile-only bumps wait, unreleased, for the next relevant
  change.
- **A dependency that reaches users opens a release on its own** — a change
  to `manifest.json` `requirements`, an SDK's `[project] dependencies`, or the
  lockfile of a shipped image.
- **An SDK bump that ships a user-facing fix is `fix(deps): bump <sdk> to
  X.Y.Z`**, with a body naming the fix, so the type says what users get;
  plain `deps` is for bumps with no user-visible effect.

## pyproject.toml standard

This is the **shape** to copy. Pin dev/lint dependencies exactly and bump via
Dependabot / Renovate — do not copy the literal version strings below, set
them to whatever is current when you scaffold. The exact-pin rule applies to
**development groups and integration repos only**: an SDK's runtime
dependencies (`[project] dependencies`) must use `>=` floors instead — see
`sdk.md` for why `==` there breaks installs inside Home Assistant.

Do **not** list `pytest` or `pytest-asyncio` in `dev`: the test harness
already pins them exactly, so a direct pin only duplicates it, and Dependabot
then proposes bumps that can never resolve. `pytest-cov` is listed because
`pytest-homeassistant` does not bring it.

```toml
[project]
# Align with the python_requires of your homeassistant pin below.
requires-python = ">=<X.Y>"

[tool.uv]
package = false

[dependency-groups]
# Two groups so CI can install lint-only on lint jobs (faster) and dev on
# test jobs.
dev = [
    "homeassistant==<current>",
    "pre-commit==<current>",
    "pytest-cov==<current>",
    "pytest-homeassistant[bluetooth]==<same as homeassistant>",
]
lint = [
    "ruff==<current>",
    "mypy==<current>",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
testpaths = ["tests"]
pythonpath = ["."]
addopts = [
    "-p", "no:respx",
    "--cov=custom_components/<domain>",
    "--cov-report=term-missing",
    "--cov-fail-under=90",
]

[tool.mypy]
python_version = "<X.Y>"           # must match requires-python
files = ["custom_components/<domain>"]
ignore_missing_imports = true
follow_imports = "silent"
strict_optional = true
warn_redundant_casts = true
warn_unused_ignores = true
warn_unreachable = true
no_implicit_optional = true
check_untyped_defs = true
disallow_untyped_defs = true
disallow_any_generics = true

# Relax inside tests so fixtures/mocks stay readable.
[[tool.mypy.overrides]]
module = "tests.*"
disallow_untyped_defs = false
check_untyped_defs = false

[tool.ruff]
target-version = "py<XY>"          # must match python_version above

[tool.ruff.lint]
select = ["ALL"]
ignore = [
    "ANN401",  # `typing.Any` — `mypy --strict` rejects it more precisely
    "D203",    # no-blank-line-before-class (incompatible with formatter)
    "D212",    # multi-line-summary-first-line — we use D213 instead
    "COM812",  # incompatible with `ruff format`
    "ISC001",  # incompatible with `ruff format`
    "CPY001",  # no copyright headers
    "TID252",  # relative imports are the convention inside the integration
]

[tool.ruff.lint.flake8-pytest-style]
fixture-parentheses = false

[tool.ruff.lint.pyupgrade]
keep-runtime-typing = true

[tool.ruff.lint.mccabe]
max-complexity = 25

[tool.ruff.lint.per-file-ignores]
"tests/**" = [
    "S101",     # assert is normal in pytest
    "S105",     # hardcoded-password-string is fine for fake test credentials
    "S106",     # hardcoded-password-func-arg is fine for fake test credentials
    "D",        # no docstrings required in tests
    "ANN",      # no type annotations required in tests
    "ARG001",   # fixtures are used implicitly by pytest
    "PLC0415",  # local imports inside fixtures are intentional
    "SLF001",   # testing private HA attrs is intentional
    "PLR2004",  # magic numbers in test assertions are fine
]
```

## Pre-commit

`.pre-commit-config.yaml` runs the lint tools as **local `uv run` hooks**, so
the hook always uses the exact tool versions pinned in `uv.lock` — a remote
`ruff-pre-commit` hook carries its own `rev` that silently drifts behind the
project pin and formats differently from CI. Repo-hygiene hooks (which have
no project pin to drift from) stay as a remote repo.

```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: ruff-format
        name: ruff format
        entry: uv run ruff format
        language: system
        types_or: [python, pyi]
        require_serial: true

      - id: ruff-check
        name: ruff check
        entry: uv run ruff check --fix
        language: system
        types_or: [python, pyi]
        require_serial: true

      - id: mypy
        name: mypy
        entry: uv run mypy
        language: system
        pass_filenames: false
        types: [python]

  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v<current>
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-json
      - id: check-toml
      - id: check-merge-conflict
      - id: mixed-line-ending
        args: [--fix=lf]
```

The local `uv run mypy` hook reuses the project venv (which already has
`homeassistant` installed from the dev group), so it costs nothing extra.
Never use the `mirrors-mypy` remote hook with
`additional_dependencies: [homeassistant==...]` — that installs all of Home
Assistant into the hook's isolated environment, which is prohibitively heavy.
A repo where the mypy hook is still too slow per-commit may drop it and rely
on CI plus the local verification workflow instead.
