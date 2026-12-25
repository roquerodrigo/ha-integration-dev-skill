# Architecture patterns

## File organisation

All integrations live under `custom_components/<domain>/`. The full possible
layout (legend: **required**, *conditional*, _optional_):

```
custom_components/<domain>/
├── __init__.py              # required — setup, unload and removal hooks only
├── const.py                 # required — DOMAIN, LOGGER, ATTRIBUTION, defaults
├── data/                    # required — one TypedDict/dataclass per file, type aliases in __init__.py
│   ├── __init__.py          #   re-exports + type aliases (ConfigEntry, JsonPrimitive, etc.)
│   └── <type_name>.py       #   one file per TypedDict or dataclass
├── entity.py                # required — base entity (CoordinatorEntity subclass when polling)
├── coordinator.py           # standard for polling — DataUpdateCoordinator[PayloadType]
├── <purpose>_coordinator.py # *conditional — when polling cadences differ (e.g. map_coordinator.py)
├── api.py                   # standard for polling — SDK wrapper / HTTP client
│                            #   OR api/ package (client.py + errors.py + responses.py + ...)
├── <subsystem>/             # *conditional — auxiliary SDK-like subpackages
│                            #   (e.g. cloud/, bluetooth/) with own client + errors + types
├── config_flow.py           # required — user, reauth, reauth_confirm, reconfigure steps
├── options_flow.py          # *conditional — only when there are user-tunable options
├── diagnostics.py           # *conditional — add when the entry holds data worth dumping/redacting
├── repairs.py               # *conditional — only when registering repair issues
├── trigger.py, triggers.yaml      # *conditional — integration-provided automation triggers
├── condition.py, conditions.yaml  # *conditional — integration-provided automation conditions
├── icons.json               # _optional — custom MDI icons per entity
├── manifest.json            # required
├── exceptions/              # *conditional — central exception package:
│   ├── __init__.py          #   re-exports
│   ├── api_client_error.py  #   one file per exception
│   ├── api_client_authentication_error.py
│   └── api_client_communication_error.py
│                            #   OR per-subsystem errors files (api/errors.py, cloud/errors.py)
│                            #   when the integration has multiple subpackages
├── translations/
│   ├── en.json              # required
│   └── <locale>.json        # _optional — one per additional locale
├── brand/                   # required — icon.png, logo.png (+ @2x), icon.svg — always shipped in-repo
└── <platform>/              # *conditional — one directory per platform when >1 entity
    ├── __init__.py          # async_setup_entry only
    └── <entity_name>.py     # one file per entity class
```

When a platform has a single entity (e.g. `switch.py`, `number.py`), a flat
file is fine. When it has multiple entities (e.g. `sensor/temperature.py`,
`sensor/battery.py`), group them into a package directory with `__init__.py`
containing only `async_setup_entry`.

## Layout variants

The skeleton above lists **all** files an integration might have — most repos
do not have every one. The variants worth knowing:

- **`api.py` vs `api/` package.** A flat `api.py` works when the client is
  one class with a handful of helpers. Split into `api/client.py` +
  `api/errors.py` (+ `api/responses.py`, ...) the moment there are multiple
  top-level classes — same "one class per file" rule that applies to
  platforms.
- **Auxiliary `<subsystem>/` packages.** Integrations that talk to more than
  one protocol or cloud (e.g. local LAN + vendor cloud for map decoding)
  isolate each in its own subpackage with its own `client.py` and
  `errors.py`. Keeps blast radius small per subsystem.
- **Central `exceptions/` vs per-subsystem errors files.** Both layouts are
  valid:
  - Central: every error lives in `exceptions/<error>.py`, re-exported from
    `exceptions/__init__.py`. Good for single-API integrations.
  - Per-subsystem: each subpackage owns its own `errors.py`
    (`api/errors.py`, `cloud/errors.py`). Good when subsystems have
    genuinely distinct failure modes.
  Pick one per integration and stick with it.

## One class per file

Every file contains one top-level class — this includes TypedDicts and
dataclasses, which each get their own file under `data/` (a package with an
`__init__.py` re-exporting the public symbols). `type` aliases live in
`data/__init__.py` alongside the re-exports. Helper functions may live
alongside the single class that uses them (e.g. `_verify_response_or_raise`
in `api.py`).

This is a **blueprint invariant**, like `unique_id`-as-property: a legacy
repo carrying a flat multi-class `data.py` is drift to migrate when you touch
that area — not a repo-style override, even if the repo's own `CODE_STYLE.md`
predates the rule.

Two deliberate relaxations (see coding-conventions.md): a TypedDict or `type`
alias with a single consumer may live in that consuming module, and leaf
dataclasses decomposing one payload may share a module — don't force dozens
of micro-files for one response shape.

## Runtime data

All integration state lives on `entry.runtime_data: <Domain>Data`, a
`@dataclass` defined in `data/runtime.py` (re-exported from
`data/__init__.py`). Never use `hass.data[DOMAIN]`. The
`runtime_data` is automatically discarded on unload.

```python
type <Domain>ConfigEntry = ConfigEntry[<Domain>Data]

@dataclass
class <Domain>Data:
    client: <Domain>ApiClient
    coordinator: <Domain>DataUpdateCoordinator
    integration: Integration
```

## Coordinator

- Typed as `DataUpdateCoordinator[PayloadType]` where PayloadType is a
  TypedDict or dataclass.
- `_async_update_data()` returns the typed payload.
- Use `await coordinator.async_config_entry_first_refresh()` during setup
  (not `async_refresh()`). A failed first refresh raises `ConfigEntryNotReady`.
  **Local-push variant:** when the transport is slow or intermittent by nature
  (e.g. passive BLE through proxies) and the integration has a documented
  degradation strategy, a non-blocking
  `entry.async_create_task(hass, coordinator.async_refresh())` is the accepted
  alternative — blocking setup on a device that is legitimately out of reach
  would keep the entry from ever loading.
- Pass `always_update=False` when the payload compares cleanly with `__eq__`.
- Error mapping inside `_async_update_data`:
  - Authentication errors → `raise ConfigEntryAuthFailed(...)` (starts reauth)
  - Communication errors → return the last known data while the outage is
    shorter than `FAILURE_GRACE_PERIOD` (the blueprint's five minutes;
    `timedelta(0)` opts out), then `raise UpdateFailed(...)`. With no previous
    data there is nothing to serve, so the first refresh always raises.
  - Rate limits → `raise UpdateFailed(retry_after=<seconds>)`; during the first
    refresh the delay carries over to the setup retry.

- Don't log a failure that is raised: the coordinator logs it once when the
  source is lost and once when it returns. A log line per failed poll fills the
  log.
- `UpdateFailed` and `ConfigEntryAuthFailed` reach the user, so they carry a
  translated message like any other (see "Setup failures").
- Pass `config_entry=entry` to `super().__init__`, always.
- **Never delete devices or entities based on the first refresh or on an empty
  payload.** Upstreams return an empty list for a valid session now and then,
  and the deletion takes the user's names, areas and history with it. Require
  the item to be missing from several successful polls.

### Multiple coordinators

Use more than one coordinator when different parts of the device need
**different polling cadences** (e.g. fast state poll + slow / on-demand
heavy fetch like a cleaning map). Each one:

- Lives in its own file: `coordinator.py` for the primary one,
  `<purpose>_coordinator.py` (e.g. `map_coordinator.py`) for the others.
- Has its own `PayloadType` and its own `update_interval`.
- Is held in `runtime_data` as a separate field
  (`coordinator`, `map_coordinator`, ...).
- Entities subscribe to whichever coordinator drives their state — never
  conflate two coordinators behind one entity.

Do not split coordinators by entity or by platform — split only when the
underlying data has a different freshness need.

## Push and local-transport variants

The coordinator/api/entity trio above is the **standard shape for polling
integrations** — it is not mandatory when data arrives by push or the device
cannot report state at all. Three recurring variants, all legitimate:

- **Passive BLE (advertisement-driven).** State arrives through HA's
  Bluetooth advertisement feed (possibly relayed by ESPHome/Shelly proxies),
  not through requests the integration initiates. Connections are slow and
  intermittent, so a blocking first refresh is wrong here — see the
  local-push note under "Coordinator" and document the degradation strategy
  (last-known state, availability windows).
- **MQTT / cloud push with a supervisor.** A long-lived listener task
  receives events and pushes them into entities. Run it via
  `entry.async_create_background_task(hass, coro, name)` — never a bare
  `asyncio.create_task` — so HA cancels it on unload and it doesn't block
  startup. Pair it with an explicit reconnect/backoff supervisor and a
  documented behaviour for the connection-lost window. The rules for the
  supervisor, and for mixing push with polling, are in
  [lifecycle.md](./lifecycle.md).
- **Assumed state (one-way transports such as IR).** The device cannot
  report state; entities set `_attr_assumed_state = True` and keep an
  optimistic local state updated on each command sent. There may be no
  coordinator and no API client at all — a thin encoder plus the transport
  service is the whole integration. Since the entity state is mutable and
  locally owned, mutable `_attr_*` assigned in `__init__` is the accepted
  form here (see coding-conventions.md).

What stays mandatory in every variant: config flow, typed payloads,
`entry.runtime_data`, translations, and the error-mapping boundary.

## Config flow

All integrations share a four-step pattern with one `_validate` helper and one
`_credentials_schema` builder:

1. `async_step_user()` — initial setup
2. `async_step_reauth()` → `async_step_reauth_confirm()` — rotate credentials
3. `async_step_reconfigure()` — edit via three-dot menu
4. `async_get_options_flow()` — returns the options flow class

`unique_id` is set from a stable identifier (e.g. slugified username,
device_id). Aborts on duplicate.

- Reauth calls `_abort_if_unique_id_mismatch()`, so the credentials of another
  account or device never land in the entry. Reconfigure does the same when the
  id comes from the account or the device.
- **An editable address is not an identity.** Use the serial, the MAC or the
  account id. When the host is all there is, reconfigure aborts if another
  entry has the new one, and otherwise passes `unique_id=` to
  `async_update_reload_and_abort`; an id left on the old host makes every later
  reauth abort.
- Reauth and reconfigure end in `async_update_reload_and_abort`, which already
  reloads the entry (see "Options flow" for what must not coexist with it).
- Every field has a `data_description`.
- A session created only to validate credentials uses
  `async_create_clientsession(hass, auto_cleanup=False)` and `detach()` in a
  `finally`. Never `close()` a session from Home Assistant: the method is
  replaced by one that only logs a warning, and the session stays open.

## Authentication and sessions

Avoid using the user's e-mail and password at runtime whenever the upstream
offers something better. Every password login is another chance to hit a
captcha, a WAF challenge or a lockout, and an upstream that tightens its login
breaks the integration on the next restart. In order of preference:

1. **Official OAuth2.** Use Home Assistant's framework
   (`application_credentials` + `config_entry_oauth2_flow`): the flow stores
   the token in `entry.data["token"]` and `OAuth2Session` refreshes it. See
   the OAuth2 page in [upstream-docs.md](./upstream-docs.md).
2. **A long-lived API key or token** the user can generate in the vendor's
   app or portal.
3. **A refresh token obtained from a login.** The password (or a one-time
   browser login, when the login page has a captcha) is used once to get a
   refresh token. From then on the session is renewed with the refresh token
   only.
4. **The password at runtime**, only as the fallback for when the refresh
   token stops working.

### Persist the session

A refresh token held only in memory is lost on every restart, which sends
the integration back to the password. Persist the session tokens:

- **Rotation.** Most refresh tokens rotate: every use returns a new one and
  invalidates the old one. Persist the new token the moment it arrives,
  before any further step of the renewal. If a later step fails after the old
  token was spent, the saved token is the only one that still works.
- **Where.** A private `Store`:
  `Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.tokens", private=True)`
  (file mode `0600`), loaded in `async_setup_entry` before the client is built
  and removed in `async_remove_entry`. Keeping them in `entry.data` (the OAuth2
  framework does) needs an entry with no update listener, or it reloads on
  every rotation; see "Options flow".
- **What.** Everything needed to resume without the identity provider: the
  refresh token, the access token with its absolute expiry, and any identity
  read from the ID token (account id, `sub`) that later calls need.
- **Keep the API client HA-agnostic.** The client takes the saved tokens and
  an async `on_tokens_changed(tokens)` callback in its constructor, and calls
  it on every change. `async_setup_entry` wires the callback to
  `store.async_save`. The client never imports `Store`.

### Renew from the token, not from the poll

- Decide when to renew from the token's own expiry (`exp` in a JWT,
  `expires_in` in the response) with a small margin, not from the polling
  interval. Then a shorter polling interval doesn't reduce renewals, and a
  longer one doesn't break them. Don't pick `update_interval` around a token
  lifetime.
- Measure token lifetimes against the real service before documenting them.
  A user's spec or memory may be wrong. The token that authorizes the data
  calls often lives longer than the ID token it was minted from.
- Guard renewal with an `asyncio.Lock` **and check the expiry again inside
  it**, so concurrent coordinator calls renew once.
- **Renewal has three outcomes: renewed, rejected, transient.** Only an
  explicit rejection by the server discards the refresh token. A timeout, a
  connection error or a 5xx keeps it, or one network drop forces a login.
- Replace the stored session only once the new one is complete. A client left
  half logged in must lead to a new sign-in on the next poll, not to a generic
  error that never recovers.

### Map failures so reauth means "credentials"

- A 401 from a data call: renew the session and retry the call once. If the
  freshly issued token is rejected again, that's an upstream problem: raise
  the plain `ApiClientError`, not the authentication error.
- A rejected refresh token (often a 400 `invalid_grant`, indistinguishable
  from other errors): drop it and fall back to the password if the entry
  keeps one. Otherwise raise the authentication error.
- Classify by an allowlist: only the codes known to mean "wrong credentials"
  are authentication errors, and an unknown code is retryable. A dropped
  connection, a checksum mismatch or a device missing from the account is
  never an authentication error, because `ConfigEntryAuthFailed` stops polling.
- Only a real credentials rejection from the identity provider raises
  `<Domain>ApiClientAuthenticationError`. That error becomes
  `ConfigEntryAuthFailed` and opens reauth. Failures while exchanging tokens
  (a 401 from the token endpoint) are not the user's password.
- Keep the password in `entry.data` as the reserve only when there is no
  other way back from a broken refresh chain. If the login needs a browser
  (captcha), store only the refresh token; reauth runs the browser login
  again.

### Session tests and live validation

- Tests: a valid saved session makes no auth calls; an expired one renews
  with the refresh token and without the password; the rotated refresh token
  is saved before the next step (make that step fail and assert what was
  saved); a rejected refresh token falls back or raises; concurrent calls
  renew once; the token store round-trips and ignores an unreadable file.
- Live: restart Home Assistant twice. The first start may use the password;
  the second must resume the saved session, with no login in the debug log.
  Then mark the saved access token as expired in the store file and restart
  again: the session must renew through the refresh token and rewrite the
  file.
- Never log a token, and keep tokens out of the coordinator payload and
  diagnostics.

## Options flow

One class per file (`options_flow.py`), extending **`OptionsFlowWithReload`**,
which reloads the entry when the options change.

**Never register `entry.add_update_listener(async_reload_entry)`.** The listener
also fires on data changes, so together with `async_update_reload_and_abort` it
sets the entry up twice on every reauth and reconfigure, and Home Assistant
logs "has an update listener and should use it for scheduling a reload". It
cannot coexist with `OptionsFlowWithReload` either, which raises. An
integration that still has it drops the listener and `async_reload_entry` in
the change that touches its flows.

## Automation triggers and conditions

When the integration offers its own automation triggers ("button pressed",
"fuel became low") or conditions, build them on the trigger and condition
platforms:

- `trigger.py` defines `Trigger` subclasses from
  `homeassistant.helpers.trigger` and returns them from `async_get_triggers`,
  keyed relative to the domain (`button_pressed` → `<domain>.button_pressed`).
  `async_attach_runner` returns the callback that stops listening.
- `condition.py` does the same with `async_get_conditions`.
- `triggers.yaml` / `conditions.yaml` describe the `target` and `fields` for
  the automation editor, like `services.yaml` does for actions.
- Names and descriptions go in `translations/en.json` under `triggers` /
  `conditions`; each gets an icon in `icons.json`.

**Never add a `device_trigger.py`, `device_condition.py` or
`device_action.py`.** Device automations are a legacy mechanism that no longer
accepts new implementations; a per-device trigger is a trigger with a
`device_id` option on the trigger platform. Existing device automations stay
until they are migrated deliberately.

The trigger API is young and still changes between releases. Before building
on it, fetch `core/integrations/triggers-and-conditions/index.md` (see
[upstream-docs.md](./upstream-docs.md)), read a current implementation in core
(`light`, `moon`, `fumis`), and check that the helpers exist in the repo's
minimum Home Assistant version.

## Entity design

**One class per entity.** Never share a generic class parameterised by an
`EntityDescription` subclass with `value_fn`-style callables. Naming:
`<Domain><Name><Platform>` — e.g. `<Domain>TemperatureSensor`,
`<Domain>DoorBinarySensor`.

Base entity always sets `_attr_has_entity_name = True` and `device_info` as a
`@property`; it also sets `_attr_attribution = ATTRIBUTION` **when the
integration has a third-party data source to credit** (a local-device
integration has nothing to attribute). Member order, property-vs-`__init__`,
the `unique_id` invariant and its push/optimistic exception, and entity
categories are defined in [coding-conventions.md](./coding-conventions.md).

**Entities that appear and disappear.** A platform that adds entities as items
show up keeps its own set of known keys, and drops a key when its entity is
removed; otherwise the item never comes back until a reload. It never decides
from the device registry, which another platform may have just filled.

**Name and firmware.** `device_info` is read only when the entity is added.
Push later changes to the device registry.

**Assumed state** is stored with `extra_restore_state_data`, since the state
string may be `unavailable` at shutdown, and changes only after the send
succeeds.

**Partial failures.** When one item of several fails, only that item becomes
unavailable; `UpdateFailed` is for when all of them fail.

## Setup failures

`async_setup_entry` signals a failed setup with one of three exceptions. They
lead to different outcomes, so pick by whether a retry or new credentials can
fix the problem:

| Exception | When | What Home Assistant does |
| --- | --- | --- |
| `ConfigEntryNotReady` | The device or service is offline or not ready yet | `SETUP_RETRY`, retried with a growing delay up to 10 minutes |
| `ConfigEntryAuthFailed` | The credentials no longer work | `SETUP_ERROR`, starts the reauth flow |
| `ConfigEntryError` | A retry will not fix it: unsupported firmware or API version, an account without the configured device, data in the entry that is no longer valid | `SETUP_ERROR`, no retry |

- Conflating them is a bug: `ConfigEntryNotReady` for a permanent problem
  retries forever, `ConfigEntryError` for an offline device never recovers
  without a manual reload, and an auth error raised as `ConfigEntryNotReady`
  never offers reauth.
- Raise them from the integration's own `async_setup_entry` (or from the
  coordinator's first refresh, which it awaits). A platform's
  `async_setup_entry` runs too late: there Home Assistant only logs the error
  and skips that platform.
- `ConfigEntryNotReady` accepts `retry_after=<seconds>` when the upstream says
  when it is back (rate limit reset, `Retry-After`).
- Give the exception a translated message (`translation_domain=DOMAIN`,
  `translation_key=...`, strings under `exceptions.<key>.message` in
  `translations/en.json`) and raise it `from` the API client error. It is
  shown on the integration page.
- Don't log the failure yourself — Home Assistant already logs the retry.

## Entity commands

Every command an entity or action sends goes through one helper that awaits
it, turns the client error into a translated `HomeAssistantError`, and requests
a refresh whether it worked or not. The client's own exceptions are plain `Exception`s, so one that
escapes shows the user "Unknown error" and logs a traceback. Input the user got
wrong raises `ServiceValidationError`.

```python
async def async_run_command(
    coordinator: <Domain>DataUpdateCoordinator, command: Awaitable[None]
) -> None:
    """Await a command and refresh, translating client failures."""
    try:
        await command
    except <Domain>ApiClientError as exception:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="command_failed",
            translation_placeholders={"error": str(exception)},
        ) from exception
    finally:
        # A command that failed may still have reached the device.
        await coordinator.async_request_refresh()
```

## Devices with parts

A device that is a logical part of another (a zone, a socket, a client of a
mesh) uses `ChildDeviceInfo` (Home Assistant 2026.9+), which nests it under
the parent. `via_device` keeps a separate top-level row.

- The parent is registered first, by the same config entry.
- `ChildDeviceInfo` has no `connections` or `via_device_id`; passing either
  fails the entity.
- `async_get_device_by_identifier(identifier, config_entry_id)` finds main
  devices only. Children need `async_get_child_device_by_identifier` and
  `async_update_child_device`.
- Since 2026.10 the registry is scoped per config entry: `async_get_device` is
  deprecated, and devices of different integrations no longer merge through a
  shared MAC.

## External statistics

For history the upstream publishes late (energy, gas, water), import with
`async_add_external_statistics` instead of a sensor state:

- `StatisticMetaData` sets `mean_type` and `unit_class`, and the manifest
  declares `recorder` in `dependencies`.
- Import a trailing window again on each run, so a revised period is corrected
  and a period published while Home Assistant was off is not lost.
- A period with no reading is skipped, never imported as 0.

## Exception hierarchy

```
<Domain>ApiClientError (base)
  ├── <Domain>ApiClientAuthenticationError
  └── <Domain>ApiClientCommunicationError
```

One file per exception class — either centrally under `exceptions/` (re-exported
from `exceptions/__init__.py`) or per-subsystem at `<subsystem>/errors.py`
(see "Layout variants" above). The API client wraps upstream SDK/library
exceptions at the boundary — nothing above catches raw upstream exceptions.

- **Parsing is inside the boundary.** A `KeyError`, `TypeError`, `ValueError`
  or `JSONDecodeError` from an unexpected payload becomes the client error too.
  `cast()` validates nothing.
- **A failure never looks like an empty result.** A wrapper that swallows an
  error returns `None` or raises, never `[]`.
- **A missing value is `None`, never 0, `False` or a default enum member.** A 0
  on a `TOTAL_INCREASING` sensor adds the whole counter to the statistics when
  the real reading returns, and a missing "closed" flag reads as an open door.
- **An error the device answered with is not a connection error.** Map the two
  apart, or the user is told that a reachable device is offline.
- `asyncio.timeout` raises a `TimeoutError` with no text. Write the cause into
  the message, or the log ends in a bare colon.

## Translations

Ship at least `en.json` under `translations/`; add other locales as needed. A
parametrised test (`test_translations.py`) verifies that every locale's nested
key set is identical to `en.json`.

Structure:
- `config.step.<step_id>` — flow UI
- `config.error.<reason>` — flow errors
- `config.abort.<reason>` — flow aborts
- `options.step.init` — options flow
- `entity.<platform>.<key>.name` — entity names
- `entity.<platform>.<key>.state` — enum state labels
- `issues.<issue_id>` — repair flow strings

## Diagnostics

`async_get_config_entry_diagnostics` returns a typed payload.
Sensitive keys go into `TO_REDACT: frozenset[str]`.

- Redact `entry.data`, `entry.options` **and** the coordinator data, nested
  keys included. Sensitive means credentials and also whatever identifies the
  user or the device: e-mail, MAC, serial, device id, IP, coordinates, names of
  rooms and people.
- `entry.title` is often the account e-mail: leave it out.
- What `TO_REDACT` hides does not appear in log lines either. Users attach both
  to public issues.

## HACS requirements

- One integration per repository at `custom_components/<domain>/`.
- `manifest.json` with `domain`, `name`, `version`, `documentation`,
  `issue_tracker`, `codeowners`. `version` is mandatory (SemVer).
  - `integration_type` is explicit: `device` when an entry is one device, `hub`
    when it is a gateway to several, `service` for an account or a service.
    Left out, it means `hub`.
  - `loggers` lists the root logger of the SDK. Without it, "Enable debug
    logging" in the UI leaves the SDK out of the log the user sends.
  - `single_config_entry: true` instead of a fixed `unique_id`, when only one
    entry makes sense.
- `hacs.json` at repo root pins minimum HA version, and carries `country`
  (ISO 3166-1 alpha-2, string or list) **only** when the device or service is
  country-specific — see `new-integration.md` Step 5 for the decision rule.
- **Brand assets live in `custom_components/<domain>/brand/` inside the
  repo, and that directory is what Home Assistant serves.** Since **HA
  2026.3** the core `brands` integration proxies brand images through
  `/api/brands/integration/<domain>/<image>` and reads this directory first,
  falling back to the `brands.home-assistant.io` CDN only when the file is
  absent. The directory existing is the entire opt-in —
  `Integration.has_branding` is `"brand" in self._top_level_files`, and no
  `manifest.json` key is involved.
  - **There is nothing to submit anywhere.** `home-assistant/brands` keeps a
    legacy `custom_integrations/` folder but **no longer accepts pull
    requests for custom integrations**. Never add a tracked TODO or a
    roadmap item for submitting artwork upstream; shipping `brand/` is the
    whole job. (See the
    [announcement](https://developers.home-assistant.io/blog/2026/02/24/brands-proxy-api/).)
  - Only these filenames are served (`ALLOWED_IMAGES` in
    `homeassistant/components/brands/const.py`), and a missing one falls back
    down a chain ending at `icon.png`: `icon.png`, `logo.png`, `icon@2x.png`,
    `logo@2x.png`, `dark_icon.png`, `dark_logo.png`, `dark_icon@2x.png`,
    `dark_logo@2x.png`. An `icon.svg` may be kept as the render source; HA
    ignores it.
  - HACS's own downloads panel may still show "icon not available" for
    integrations shipping local brand images — that is a HACS gap, not a
    packaging mistake.
  - **icon** — always **square** (256×256 / 512×512). Symbol only.
  - **logo** — always **rectangular / landscape** (e.g. 256×128 / 512×256).
    Wordmark or full brand mark.
  - Always ask the user for the source artwork; never generate placeholders.
    If asking is impossible, follow the autonomous fallback in
    [new-integration.md](./new-integration.md) — tracked TODO, prominent flag,
    release blocker.
- Release Autopilot keeps a release PR open on `main`; merging it tags the
  version and publishes the GitHub release.
