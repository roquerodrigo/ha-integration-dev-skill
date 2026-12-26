# Maintenance and closing flow

What "done" means after lint and tests pass: dependency upkeep and how a
change actually lands.

## Closing flow (public repos)

These repos protect `main` with required CI checks and accept changes only
through pull requests:

- **Start from fresh `main`**: update the local `main` from the remote before
  branching for any new work.
- **Every change goes through a PR** — never push to `main` directly, and
  never loosen branch protection to rush a fix through.
- **Merge by squash or rebase, never with a merge commit**: its message gets
  in the way of the changelog Release Autopilot generates from the commits.
  Keep each commit a valid Conventional Commit, since a rebase-merge lands
  them on `main` as they are. The pull request title follows the same format,
  since a squash turns it into the commit subject.
- **Opening the PR is where autonomous work stops.** Merging and releasing
  are the maintainer's call — leave the PR open for review instead of
  self-merging, unless explicitly told otherwise.
- **Releasing is merging the release PR.** After each green CI run on
  `main`, Release Autopilot refreshes the release PR (branch `release/main`)
  with the next version, the version files, `CHANGELOG.md` and the notes;
  merging it tags `vX.Y.Z`, publishes the GitHub release with the reviewed
  text, and the `publish` job ships the tag. No release PR after a merge
  means nothing user-facing landed yet, or the release run failed — check the
  run before assuming the former. Before merging, check that the notes list
  every user-facing change; edits to the PR body carry into the release.
- PR titles and descriptions are formal and describe the change and its
  motivation — not the process that produced it.

## Validating on a live Home Assistant

Lint and tests are necessary, not sufficient — before a release, prove the
behaviour on a running Home Assistant instance:

1. Copy the changed integration into the instance's
   `config/custom_components/<domain>/`.
2. Make sure the integration logs at `debug` on that instance (see below).
3. **Restart Home Assistant.** Reloading the config entry does **not**
   re-import Python modules — only a restart loads new code.
4. Confirm the change with evidence (logs, entity states, the UI), not
   assumption.

### Debug logging is always on for a custom integration

The first time an integration is installed on a live instance, enable debug
logging for it in `configuration.yaml`, and leave it on:

```yaml
logger:
  logs:
    custom_components.<domain>: debug
```

Failures against a real device or cloud API are often intermittent — a
response that is empty for one poll, a session that silently expires. By the
time a symptom is noticed in the entity history, the poll that caused it is
gone; only a log that was already at `debug` holds the evidence. Use the
`logger:` block rather than the `logger.set_level` action: the action does not
survive a restart, and every validation of new code restarts Home Assistant.
Add the companion SDK's logger too (`<sdk_package>: debug`) when there is one.

This only pays off if the integration logs its decisions at `debug`: the poll
summary from the coordinator, and every branch that accepts an ambiguous
response instead of raising (an empty payload treated as "no data", a stale
value served during an outage).

For an SDK change, build and install the wheel into the instance's
environment first — see [sdk.md](./sdk.md).

## After an SDK bump

Read the SDK's changelog and remove what the new version makes obsolete:
workarounds, broad `except` clauses for errors it now wraps, and the comments
that justify them.

## Home Assistant version

**Every integration runs on the latest stable Home Assistant**, in three places
that always hold the same version:

- `homeassistant==` in the `dev` group of `pyproject.toml`;
- `pytest-homeassistant[bluetooth]==`, the harness;
- `homeassistant` in `hacs.json`, the minimum the user needs.

A test keeps the three equal. **Before any other change, check PyPI for the
latest version and bump first**, in a commit of its own. Never add code that
supports an older release.

`homeassistant` and its test harness move **together** — each release of the
harness targets one specific HA version. Bumping one without the other
produces confusing resolution failures or a harness that tests against a
different HA than the one pinned.

| Home Assistant | Harness |
| --- | --- |
| 2026.11 and later | `pytest-homeassistant`, published by core with the same version number |
| up to 2026.10.4 | `pytest-homeassistant-custom-component`, which stopped there |

Moving from the old harness to the new one, in the same PR as the bump:

- swap the dependency, **with its `bluetooth` extra**, and pin `pytest-cov`, which the new one doesn't bring;
- change the imports `pytest_homeassistant_custom_component.*` →
  `pytest_homeassistant.*`;
- drop `pytest_plugins` (it loads through an entry point) and the
  `enable_custom_integrations` fixture (custom integrations are on by default);
- add `asyncio_default_fixture_loop_scope = "function"` and `-p no:respx` to
  the pytest options;
- change the name in `.github/dependabot.yml`, `CLAUDE.md` and
  `CONTRIBUTING.md`.

Bumping past 2026.10 also needs the changes in "Schemas"
([coding-conventions.md](./coding-conventions.md)) and "Devices with parts"
([architecture.md](./architecture.md)).

The harness patches `habluetooth` for every test, but only the extra pins the
version it was built for. Without it, a new lock resolves the latest release and
every test fails with `does not have the attribute 'recover_adapter'`.

Procedure:

1. Take the latest stable `homeassistant` from PyPI, and confirm that
   `pytest-homeassistant` has the same version. It may come out hours later.
2. Set the three values, run `uv sync`, and run the full gate.
3. Fix every deprecation the suite reports in the same PR. Some are logged when
   the class is created, under the logger of the integration, where
   `fail_on_deprecated_usage` does not look: read the log of a setup too.
   Example: 2026.12 renames the climate members to `native_*`.
4. A library that a core component pins (`infrared-protocols`, `bleak`) has in
   the `dev` group the version Home Assistant pins, checked by a test and left
   out of Dependabot, and in the manifest a `>=` floor (see
   [sdk.md](./sdk.md)).

Dependabot proposes the pair in a group of its own, so both move in one PR,
and the catch-all group leaves them out:

```yaml
    groups:
      home-assistant:
        patterns:
          - "homeassistant"
          - "pytest-homeassistant"
      python-deps:
        patterns:
          - "*"
        exclude-patterns:
          - "homeassistant"
          - "pytest-homeassistant"
```

That PR fails on the test until `hacs.json` follows; push the new minimum to its
branch. An old pin is not neutral: it fixes a large set of transitive
dependencies (aiohttp, cryptography, ...), so it blocks the security updates of
the whole lock.
