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

## Paired Home Assistant dependency bump

`homeassistant` and its test harness move **together** — each release of the
harness targets one specific HA version. Bumping one without the other
produces confusing resolution failures or a harness that tests against a
different HA than the one pinned.

| Home Assistant | Harness |
| --- | --- |
| 2026.11 and later | `pytest-homeassistant`, published by core with the same version number |
| up to 2026.10.4 | `pytest-homeassistant-custom-component`, which stopped there |

Moving from the old harness to the new one, in the same PR as the bump:

- swap the dependency, and pin `pytest-cov`, which the new one doesn't bring;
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

Procedure:

1. Pick the target `homeassistant` version.
2. Pin the harness release built for it. For the old harness, check its
   `requires_dist` metadata (PyPI JSON) for the matching `homeassistant==`.
3. Bump both in the `dev` dependency group, run `uv sync`, and run the full
   gate (new HA versions regularly add deprecation warnings and behaviour
   changes the suite will surface).
4. Raise the `homeassistant` floor in `hacs.json` **only** when the
   integration now relies on an API the older HA lacks — the floor is a
   user-facing compatibility promise, not a mirror of the dev pin. A repo that
   ties the two together stops bumping the pin, or drops users for nothing.

Because the pair moves by hand, `.github/dependabot.yml` ignores **both** in
the `uv` ecosystem (and keeps both out of any catch-all group's
`exclude-patterns`). Ignoring only `homeassistant` leaves Dependabot bumping
the harness to a release built for a newer HA, which fails every run with
`dependency_file_not_resolvable`:

```yaml
    ignore:
      - dependency-name: "homeassistant"
      - dependency-name: "pytest-homeassistant"
```

**Bump the pin at least at every second monthly release.** When you work on a
repo whose pin is older than that, tell the user and offer the bump as a
separate PR. The `homeassistant==` pin fixes a large set
of transitive dependencies exactly (aiohttp, cryptography, ...), so a stale
pin blocks Dependabot security updates across the whole lock — the
characteristic symptom is Dependabot security jobs failing with
`dependency_file_not_resolvable`.
