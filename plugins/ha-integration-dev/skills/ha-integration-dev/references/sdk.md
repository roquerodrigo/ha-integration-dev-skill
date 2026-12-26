# Companion SDK development

A companion SDK is a standalone Python package that wraps a device or cloud
API and is consumed by a Home Assistant integration through
`manifest.json` `requirements`. It lives in its own repository, releases to
PyPI, and knows nothing about Home Assistant — all HA-specific mapping
(entities, coordinators, `ConfigEntry` plumbing) stays in the integration.

## Repo layout

```
src/<package_name>/          # src layout — the package is importable only
│                            #   after an (editable) install, which keeps
│                            #   tests honest about packaging
├── __init__.py              # public surface re-exports
├── py.typed                 # PEP 561 marker — ships the type information
├── client.py                # the public client
├── exceptions/              # one exception per file
├── models/                  # clean frozen dataclasses, grouped by concept
├── parsers/                 # payload → model
└── <concept>/               # auth/, transport/, protocol/, crypto/
tests/                       # network-free by default; hardware/network
                             #   suites are opt-in (marker or env var)
pyproject.toml               # hatchling build backend
LICENSE                      # must exist — publishing "MIT" metadata without
                             #   the license text is a distribution bug
.github/workflows/           # same shared reusables as the integrations
```

- Build backend: **hatchling**. Include `py.typed` so consumers get types.
- One class per file, packages by concept and clean models, as in "One class
  per file" and "Models" of [architecture.md](./architecture.md).
- `requires-python = ">=3.14"`, the Python of the latest Home Assistant, with no
  `from __future__ import annotations`.
- mypy runs with **`strict = true`** — an SDK owns its whole type surface,
  so there is no framework boundary to relax for.
- Set `readme` in `[project]` — without it the PyPI page renders empty.
- **The sdist leaves the tests out** (`[tool.hatch.build.targets.sdist]` with
  `exclude = ["tests"]`). A version on PyPI cannot be edited, so a real value
  left in a fixture would stay there for good.
- Imports are absolute, from the package name, with `ban-relative-imports =
  "all"`. Relative imports are only for the code of the integration.
- The ruff `ignore` list is the one of the integration without `TID252`. A
  rule that one file breaks goes in `per-file-ignores`. `BLE001` is never
  ignored for the whole SDK.

## What belongs in the SDK

Everything that talks to the vendor: local protocol, cloud login, request
signing, encryption, decoding. The integration keeps what depends on Home
Assistant: persisting the session, reauth, entities. A `cloud/` subpackage in
the integration is only for when there is no companion SDK.

## Errors, connections and logs

- **Three separate error classes at least**: connection (retryable),
  credentials, and "the device answered with an error". The consumer decides
  by class, so never make it look at `__cause__` or at the message.
- Nothing raw escapes: wrap `OSError`, DNS failures, timeouts, the errors of
  the transport library **and** parse errors, such as an HTML page with
  status 200.
- Every network call has a timeout. Check that a third-party library applies the
  client's timeout to every request, streams included; wrap the ones it skips.
- `connect()` closes what it opened when a later step fails or is cancelled.
  After it raises, a new `connect()` starts from scratch.
- Accept an `aiohttp.ClientSession` in the public client, and close only the
  session the SDK itself created.
- Keep a reference to every task, cancel and await it in `async_close()`, and
  consume its exception.
- A decoder returns `None` for a field the reply does not carry.
- Never log tokens, keys, whole responses or decrypted payloads, at any level.
  Secret dataclass fields use `field(repr=False)`, with a test that checks it.

## Dependency policy — never pin runtime dependencies

**Runtime dependencies (`[project] dependencies`) are never pinned with `==`
and never carry an upper bound. Use a `>=` floor only.**

```toml
[project]
dependencies = [
    "aiohttp>=3.11",       # correct — floor only
    # "aiohttp==3.11.13",  # wrong — conflicts inside Home Assistant
    # "aiohttp>=3.11,<4",  # wrong — the cap bites the moment HA moves first
]
```

The reason is the consumer: Home Assistant pins its own transitive
dependencies exactly (its `package_constraints.txt`). An SDK that pins — or
caps — a library HA also ships will sooner or later contradict HA's pin, and
the integration fails to install. Exact pins belong in dev/lint dependency
groups and lock files, which never reach the consumer.

Note the asymmetry with the **integration side**: the integration's
`manifest.json` pins the SDK **exactly** (`"<sdk-package>==<version>"`), so
what runs inside HA only ever changes through an explicit bump PR.

The exception is a third-party library that a core integration also uses:
hassfest refuses an exact pin of it, because Home Assistant could then move to a
version the integration forbids. The manifest has a floor
(`samsungtvws>=3.0.7`), the `dev` group has that same version with `==`, and
Dependabot leaves the library out, since it moves with Home Assistant.

Read that version from the manifests of the installed `homeassistant` package,
since a checkout of core may already be on the next release. When core's `dev`
branch has a new **major** version of a library the integration subclasses, run
the suite against it at once: the floor lets it in the day that release ships,
and the installations update by themselves.

**Support both major versions until the minimum Home Assistant has the new one.**
Nobody updates Home Assistant and the integration in a fixed order. Write the code
for the new version and keep what the old one lacks in one package that is deleted
later (`<concept>_compatibility/`), chosen by what the library has, never by
comparing version numbers. A library that has the new module but lacks an expected
name raises, instead of falling back to the old side. A CI job runs the suite with
the new version (`uv run --with '<library>==<version>' pytest`) and first asserts
that it is the one installed.

## Manifest × dev-pin parity

The integration tests run against the SDK version in its `pyproject.toml`
dev group, while HA installs the version pinned in `manifest.json`. When the
two drift, CI is green against a version users never run. Every integration
consuming an SDK should carry this test:

```python
def test_manifest_sdk_pin_matches_dev_group() -> None:
    """The SDK version HA installs is the one the test suite runs against."""
    manifest = json.loads(Path("custom_components/<domain>/manifest.json").read_text())
    requirement = next(item for item in manifest["requirements"] if item.startswith("<sdk-package>"))
    pyproject = tomllib.loads(Path("pyproject.toml").read_text())
    assert requirement in pyproject["dependency-groups"]["dev"]
```

## Release and publish flow

The `release.yml` has two jobs, gated on a successful CI run
(`workflow_run`, `push` event only):

1. **`release`** runs `roquerodrigo/release-autopilot@latest` with the
   `RELEASE_TOKEN` and `ANTHROPIC_API_KEY` secrets. It keeps the release PR
   up to date — `pyproject.toml` `project.version` and the project's
   `uv.lock` entry are bumped on their own, no config file needed — and on
   merge tags the version, exposing the `released` and `tag` outputs.
2. **`publish`** (`if: needs.release.outputs.released == 'true'`) calls
   `roquerodrigo/workflows/.github/workflows/publish-pypi.yml@main` to build
   and publish `needs.release.outputs.tag` to PyPI (`package:` name,
   `pypi-token: ${{ secrets.PYPI_API_TOKEN }}`); a `workflow_dispatch` input
   allows republishing an existing tag.

## SDK fix → integration bump

A fix that must reach Home Assistant travels in three steps, in order:

1. **PR on the SDK** (fix + tests), merge, then merge the SDK's release PR
   so the tag is cut and published to PyPI.
2. **Bump PR on the integration**: update the `==` pin in `manifest.json`
   `requirements` *and* the dev-group pin in `pyproject.toml` (the parity test
   above keeps them honest), plus any code change the new SDK version needs.
   Commit it as `fix(deps): bump <sdk> to X.Y.Z` with a body naming the
   user-visible fix, so the type and the notes say what users get.
3. Merge the bump PR. A change to `manifest.json` `requirements` reaches
   users, so it opens the integration's release PR on its own; merge that to
   ship the fix.

## Validate with a local wheel before releasing

Never let the first real-world execution of an SDK change be the released
version. Before merging the SDK's release PR:

```bash
uv build                                   # produces dist/<pkg>-<ver>-py3-none-any.whl
pip install --force-reinstall dist/<pkg>-*.whl   # into the consuming environment
```

Install the wheel into the environment where the integration actually runs
(a live HA instance's Python environment, or the integration's dev venv) and
exercise the changed behaviour A/B before and after. Remember that reloading
a config entry does **not** re-import Python modules — restart HA to load the
new wheel.
