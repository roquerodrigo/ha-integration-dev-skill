# Changelog

## [1.14.0](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.13.0...v1.14.0) (2026-12-27)

### New features

- The SDK reference now explains how an integration can support two major versions of a library while Home Assistant moves to the newer one. ([#59](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/59))

## [1.13.0](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.12.0...v1.13.0) (2026-12-26)

This release expands the integration guidance, notably for Bluetooth devices, streaming, authentication and data handling, and improves the accuracy of the audit.

### New features

- The audit now reports manifests missing `categories` or `connectivity`, which help users find an integration, and the skill explains how to choose them. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- New guidance covers battery devices read over Bluetooth, including retry intervals, unloading and when to ask for reauthentication. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- New guidance covers local streaming servers, child processes and video sources that stop, so that unloading and reconnection behave correctly. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))

### Improvements

- Items missing from upstream responses are now removed only after a full grace period, preserving users' names, areas and history during temporary omissions. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- Error handling guidance now distinguishes unreachable devices, other failures and rejected credentials, avoiding unwarranted reauthentication and account lockouts. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- Session guidance now protects token renewal from cancellation and reloads, and prevents configuration flows with a progress step from looping. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- Command guidance now covers failed commands, delayed cloud updates, cancelled queued commands and assumed state shared by several entities. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- Guidance on push updates, shutdown and event entities now helps avoid postponed polling, lost events and repeated automation triggers. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- Entity guidance now covers devices deleted by users, inactive items that return and state values that stay identical across languages. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- Long-term statistics guidance now handles revised and older periods without undoing sums that users adjusted by hand. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- Migration guidance now also preserves displayed names, the `attribution` attribute and the sequence of state changes that automations depend on. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- Testing guidance now favors fakes at the library boundary and warns about situations where tests hang or pass incorrectly. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- The skill now places entity icons in the entity class, reserving `icons.json` for actions, triggers and conditions. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- A manifest may omit `loggers` without an audit finding when `CODE_STYLE.md` explains it, for libraries that log secrets. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))

### Bug fixes

- Libraries also used by Home Assistant core can now declare a tested `>=` minimum version without the audit requiring an exact pin. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- The audit no longer reports Bluetooth coordinators as missing `config_entry`. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))
- The skill no longer asks for unnecessary missing-data checks in entities created after a successful first refresh. ([#57](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/57))

## [1.12.0](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.11.1...v1.12.0) (2026-12-25)

The skill gains an integration audit script, lifecycle and migration guidance, and revised conventions for code structure and Home Assistant versions.

### New features

- The skill includes an audit script that reports mechanical deviations from its conventions in a Home Assistant integration repository. ([#52](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/52), [#54](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/54), [#55](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/55), [#56](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/56))
- New lifecycle guidance covers background tasks, connections, subprocesses, reconnection and unload, where many integration defects occur. ([#52](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/52))
- New rules cover entity commands, child devices, external statistics, dynamic entities, error classification, redaction and companion SDK boundaries. ([#52](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/52), [#55](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/55))
- Testing guidance now lists failure paths every integration should test and explains how to confirm that a test can fail. ([#52](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/52), [#55](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/55))
- A migration guide explains how to restructure an existing integration without breaking what its users already rely on. ([#55](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/55))

### Improvements

- Integrations are now organised into packages by concept, with one class per file, immutable models and separate parsers. ([#54](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/54))
- Fixed entity values, including icons, are now declared as class constants, while values that can change are properties. ([#54](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/54), [#56](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/56))
- Integrations must now target the latest stable Home Assistant, with matching versions in the development dependency, test harness and HACS minimum. ([#54](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/54))
- Code conventions now use probatio for schemas on recent Home Assistant releases and drop the postponed annotations import. ([#52](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/52), [#54](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/54))
- Serving the last known data during a short outage is now the default coordinator behaviour. ([#52](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/52))

### Bug fixes

- Testing guidance no longer relies on the discontinued test harness for newer Home Assistant releases and explains how to migrate. ([#52](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/52))
- The skill no longer states that short-lived config entry tasks are cancelled on unload, since Home Assistant waits for them instead. ([#52](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/52))
- Options flow guidance now uses OptionsFlowWithReload, avoiding an update listener that could reload the config entry twice. ([#52](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/52))

## [1.11.1](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.11.0...v1.11.1) (2026-12-22)

### Improvements

- The maintenance guidance in the skill now accepts squash or rebase merges, rules out merge commits, and asks for pull request titles in Conventional Commits format. ([#50](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/50))

## [1.11.0](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.10.0...v1.11.0) (2026-12-19)

The skill now covers authentication with persisted session tokens and a checklist for removing unused blueprint leftovers.

### New features

- The skill now guides authentication in Home Assistant integrations, preferring OAuth2, API keys or persisted refresh tokens over the user's password, with guidance on token persistence, renewal and reauth. ([#47](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/47))
- The code review checklist now includes authentication and session checks, such as persisted rotating tokens, expiry-driven renewal and reauth reachable only from real credential rejections. ([#47](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/47))
- The code review reference gains a dead code and template leftovers checklist covering unused blueprint samples, strings, tests, dependencies and doc examples, and new integration guidance now points to it. ([#49](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/49))

## [1.10.0](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.9.0...v1.10.0) (2026-11-25)

### New features

- The Lovelace cards reference now explains how to bust the browser cache when testing a card on a live Home Assistant instance, using the Lovelace resources API instead of editing storage files. ([#41](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/41))

### Improvements

- The cards guidance now recommends adding a content fingerprint to the card resource's cache-buster, so an edited card gets a new URL without a version bump. ([#41](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/41))

## [1.9.0](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.8.0...v1.9.0) (2026-11-25)

The skill now guides building cards on native Home Assistant frontend components and taking screenshots that use made-up data.

### New features

- Guidance for Lovelace custom cards now covers the native frontend components that load on every dashboard (ha-card, the tile elements, ha-state-icon, ha-button), the tile markup, and the theme's state color tokens. ([#39](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/39))
- Documentation guidance now covers README screenshots: show the real UI with made-up generic names, in the repository's language, rendered from a fabricated hass so no data from a real home appears. ([#39](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/39))

## [1.8.0](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.7.1...v1.8.0) (2026-11-24)

### New features

- The skill now includes a documentation guide for READMEs that work on both GitHub and the Home Assistant Marketplace, covering exclusion markers, section order, header, writing rules, and repository description and topics. ([#37](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/37))

### Improvements

- The new integration and Lovelace card guides now follow the shared documentation guide for the README header, replacing the old HACS badge and separator layout. ([#37](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/37))
- The card guide no longer lists render_readme as a valid hacs.json key, since the Marketplace always shows the README and no longer reads it. ([#37](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/37))

## [1.7.1](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.7.0...v1.7.1) (2026-11-15)

### Improvements

- The Lovelace card project layout in the integration development skill no longer includes a CODEOWNERS file, so it no longer requests the maintainer's review on every pull request. ([#33](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/33))

## [1.7.0](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.6.0...v1.7.0) (2026-11-03)

This release extends the developer guidance for Home Assistant integrations and Lovelace cards with form editors, automation triggers, setup error handling, a quality scale review and an index of official documentation.

### New features

- Developer guidance for Lovelace cards now covers a form editor generated from a schema, picker suggestions, and safer rendering of missing or unavailable entities. ([#31](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/31))
- Developer guidance now covers integration-provided automation triggers and conditions built on the trigger and condition platforms, and flags legacy device automation files. ([#31](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/31))
- Developer guidance now explains which setup exception to raise, separating retryable problems from credential and permanent errors, with retry delays and translated messages. ([#31](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/31))
- Adds an index of official Home Assistant contributor documentation with instructions for fetching current pages instead of relying on memory. ([#31](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/31))
- Adds a quality scale reference with the Bronze-to-Platinum rules as a review lens for integrations. ([#31](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/31))

### Bug fixes

- Card examples no longer include the card type in the starting configuration, which Home Assistant adds automatically. ([#31](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/31))

## [1.6.0](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.5.1...v1.6.0) (2026-11-03)

### Bug fixes

- Projects set up with the skill now validate and publish with Home Assistant Autopilot, so their CI and releases no longer fail on retired workflows. ([#29](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/29))

## [1.5.1](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.5.0...v1.5.1) (2026-11-03)

### Improvements

- Release guidance now describes Release Autopilot, including the release pull request, the required secrets and how the first version is chosen. ([#26](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/26))

### Bug fixes

- Projects no longer pin pytest and its plugins directly, since the Home Assistant test harness pins them, and Dependabot no longer proposes bumps that cannot resolve. ([#28](https://github.com/roquerodrigo/ha-integration-dev-skill/pull/28))

## [1.5.0](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.4.1...v1.5.0) (2026-09-25)


### Features

* keep debug logging on for every integration installed on a live instance ([900fe04](https://github.com/roquerodrigo/ha-integration-dev-skill/commit/900fe0460fb7399de53e6dbc8115d71ab2890c6e))

## [1.4.1](https://github.com/roquerodrigo/ha-integration-dev-skill/compare/v1.4.0...v1.4.1) (2026-09-18)


### Continuous Integration

* release with release-please ([9718a21](https://github.com/roquerodrigo/ha-integration-dev-skill/commit/9718a21ac96281ffee763d16cc6e5b392980456d))
