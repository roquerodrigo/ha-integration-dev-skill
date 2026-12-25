# Lovelace custom cards (frontend plugins)

A Lovelace **custom card** is a pure frontend web component — **not** a Python
integration. No `custom_components/`, no coordinator, no config flow, no
`manifest.json`. It ships as a single `.js` file registered as a Lovelace
**resource** and renders existing Home Assistant entities on a dashboard.

This reference covers the whole flow: deciding card vs. integration, repo
layout, the web-component contract, the visual editor, internationalization,
install/deploy (manual **and** HACS), CI/release, and verification.

Throughout, `<card-name>` is the kebab-case repo/element name (`my-card`),
`MyCard` is the PascalCase class, and `<Card Name>` is the human label.

## A card, not an integration

Ship a card — not Python — when the deliverable is **purely a dashboard
visual** over entities that already exist. If you are adding no new entities,
services, or device state, it is a card.

- **Rejected anti-pattern:** a `custom_components/<domain>` integration that
  **only** exists to serve a JS file via `add_extra_js_url`. That drags in a
  config entry, setup/unload, and HACS integration validation for what is
  really a frontend asset. If it renders, it's a card; if it fetches/owns
  state, it's an integration.
- The Python-only gates in this skill (`ruff`/`mypy`/`pytest`, "tests ship with
  code") **do not apply** to cards. Cards have their own
  verification (below).

## Embedded companion card (inside an integration)

A real integration (one that owns entities/state) may legitimately **ship a
companion card** for its own entities instead of maintaining a second repo.
The anti-pattern above is an integration that serves *only* JS — not an
integration that also serves its card.

Layout and registration:

- The card lives at `custom_components/<domain>/www/<card-name>.js` and is
  served through HA's static path for the integration.
- Register it as a **Lovelace dashboard resource** (created/updated by the
  integration at setup, with `?v=<integration version>-<card fingerprint>` as
  the cache-buster) — **not** via `frontend.add_extra_js_url`. The
  `add_extra_js_url` route races the frontend at startup: a dashboard page
  loaded at boot can render before the extra module is injected, and the card
  never defines. The dashboard-resource route survives that race.
- **Put a content fingerprint in the cache-buster, not just the version.** The
  static path is served with cache headers, so a browser keeps the module it
  fetched for a URL. With `?v=<version>` alone, a card edited without a version
  bump (every test on a live instance) keeps its old URL, and browsers run the
  old card. Hash the card file at setup (a short SHA-256 prefix, read in the
  executor) and append it: any edit then changes the URL on the next setup.
- Register the static path and the resource before the first refresh, so an
  upstream that is offline at startup does not leave the dashboard without its
  card.
- Resources managed in YAML cannot be edited by code: fall back to
  `add_extra_js_url` there. In tests, that mode is `lovelace: {resource_mode:
  yaml}`.
- Guard the definition for re-imports and double-registration:
  ```js
  if (!customElements.get("my-card")) {
    customElements.define("my-card", MyCard);
  }
  ```
  A second `customElements.define` for the same tag throws and kills the
  card, and an embedded card can be loaded twice during resource migrations.
- The card file itself follows every rule in this reference (contract,
  editor, i18n, escaping); the Python side follows the integration
  references, and `node --check` on the card joins the repo's verification.

## Repo layout (zero-build, `content_in_root`)

Default to a **single-file, zero-build** vanilla `HTMLElement` (no Lit, no
bundler). A build step is a deliberate later choice, not the starting point.

```
<card-name>.js                # the card, at repo root
hacs.json                     # HACS manifest (see below)
package.json                  # name, main: <card-name>.js, repo url
README.md                     # badges + screenshot + usage (see below)
LICENSE
.github/workflows/ci.yml      # syntax check + HACS validation
.github/workflows/release.yml # Release Autopilot + Home Assistant Autopilot
.github/{dependabot.yml,ISSUE_TEMPLATE/}
```

## hacs.json

Only these keys are valid: `name` (**required**), `content_in_root`,
`filename`, `country`, `homeassistant`, `persistent_directory`,
`zip_release`, `hide_default_branch`. The Marketplace always shows the README
and no longer reads `render_readme`, so leave it out.

```json
{
  "name": "<Card Name>",
  "filename": "<card-name>.js",
  "content_in_root": true,
  "homeassistant": "2026.5.0"
}
```

`country` follows the same rule as for integrations (`new-integration.md`
Step 5): cards are almost always country-agnostic, so omit it unless the card
only makes sense for a country-specific integration.

> There is **no `hacs` key**. Adding `"hacs": "<version>"` fails the HACS
> `hacsjson` validation check ("invalid hacs.json"). `homeassistant` is the
> minimum HA version, not a HACS version.

## The card contract (web component)

A custom card is a web component implementing this contract:

```js
class MyCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._signature = null; // render-skip guard
  }

  // Return the editor element (see "Visual editor").
  static getConfigElement() { return document.createElement("my-card-editor"); }

  // Starting config when the user adds the card from the picker — no `type`.
  static getStubConfig() { return { threshold: 20 }; }

  // Validate + store. Throw on bad input. Must be cheap and idempotent.
  setConfig(config) {
    if (config.threshold != null && typeof config.threshold !== "number") {
      throw new Error('my-card: "threshold" must be a number');
    }
    this._config = { threshold: config.threshold ?? 20, ...config };
    this._signature = null;              // force a re-render
    if (this._hass) this._render();
  }

  // Called on every state update. Store + render.
  set hass(hass) { this._hass = hass; this._render(); }

  getCardSize() { return 3; }
  getGridOptions() { return { min_columns: 6, min_rows: 3 }; }

  _render() {
    if (!this._hass) return;
    // Skip the rebuild when nothing visible changed — avoids flicker.
    const signature = JSON.stringify([/* visible state incl. language */]);
    if (signature === this._signature) return;
    this._signature = signature;

    this.shadowRoot.innerHTML = `
      <style>${MyCard.styles}</style>
      <ha-card>...</ha-card>`;

    // Tap → open the standard more-info dialog.
    this.shadowRoot.querySelectorAll(".row").forEach((el) =>
      el.addEventListener("click", () =>
        this.dispatchEvent(new CustomEvent("hass-more-info", {
          detail: { entityId: el.dataset.id }, bubbles: true, composed: true,
        }))));
  }

  static get styles() { return `/* use HA design tokens, see below */`; }
}

customElements.define("my-card", MyCard);

// Register in the card picker.
window.customCards = window.customCards || [];
window.customCards.push({
  type: "my-card",
  name: "<Card Name>",
  description: "What it shows.",
  preview: true,
  documentationURL: "https://github.com/<owner>/ha-<card-name>",
  getEntitySuggestion: (hass, entityId) =>
    entityId.startsWith("sensor.") &&
    hass.states[entityId]?.attributes.device_class === "battery"
      ? { config: { type: "custom:my-card", entity: entityId } }
      : null,
});
```

Rules:

- **Suggest the card only where it fits.** `getEntitySuggestion` on the
  `window.customCards` entry puts the card among the suggestions when the user
  picks an entity in the card picker. Check the domain, device class or
  supported features and return `null` otherwise — a card suggested for every
  entity clutters the picker for everyone. Return a list with a `label` per
  item for several variants. Drop the key for a card that doesn't revolve
  around one entity.
- **`getStubConfig()` returns the config without `type`** — Home Assistant
  adds it. It receives `(hass, entities, entitiesFallback)`: the entities not
  yet on the dashboard and the ones that are, both without unavailable or
  unknown entities, so either list can be empty. A card that needs an entity
  picks one from them and keeps a fallback (`sun.sun`). Without the method the
  card starts with only its type.
- **A missing or unavailable entity never breaks the card.** `hass.states[id]`
  is `undefined` for a deleted or renamed entity, and its `state` can be
  `unavailable` or `unknown`. Guard every lookup and render a clear "not
  found" / unavailable row instead of throwing during render — a thrown error
  replaces the whole card with an error card. Throw only from `setConfig`, for
  config that is invalid in itself.
- **No module-level mutable state.** A dashboard can hold several instances of
  the same card; config, entity state, caches and timers live on the instance
  (`this._...`), never in a variable shared by the module.
- **Format through `hass`, not by hand.** `hass.formatEntityState(stateObj)`
  gives the translated state with its unit, `hass.formatEntityAttributeValue`
  and `hass.formatEntityAttributeName` do the same for attributes, and
  `hass.formatEntityName(stateObj, config.name)` resolves the name the user
  picked with the `entity_name` selector. They follow the user's language,
  number format and units.
- **Style with HA design tokens, never hardcoded colors.** Render inside
  `<ha-card>` and use CSS custom properties — `var(--primary-text-color)`,
  `var(--divider-color)`, `var(--error-color)`, `var(--warning-color)`,
  `var(--success-color)`, `var(--primary-color)`. The theme and light/dark mode
  then follow automatically.
- **`<ha-icon>` sizes itself** from `var(--mdc-icon-size, 24px)`. Don't override
  it unless you deliberately want a non-standard size.
- **Build from the frontend's own components** when one fits, so the card
  looks and behaves like the built-in cards around it. See "Native frontend
  components" below.
- **Read `hass.states` / `hass.entities` / `hass.devices`** for auto-discovery;
  prefer the device name (`devices[id].name_by_user || .name`) over a raw
  entity's `friendly_name`.
- **Escape every dynamic string interpolated into `innerHTML`.** Entity
  names, friendly names, and config values (`title`, labels) are
  user-controlled: interpolating them raw breaks the markup and is an XSS
  vector (`<img onerror=…>` in a renamed entity executes). Route text through
  an escape helper — attribute values included:
  ```js
  const escapeHtml = (value) =>
    String(value).replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[ch]));
  ```
  Only trusted, card-owned fragments (your own `<style>` block, icon names
  you validated) may skip it.

## Native frontend components

Home Assistant's frontend defines its components globally, so a card can use
them by tag name, even from `innerHTML`. They are internal, not a public API:
check each one against the source of the frontend version your `hacs.json`
minimum ships (`home-assistant/frontend`, tag `YYYYMMDD.N`, under
`src/components/`) before relying on its properties or slots.

**Use only elements that are loaded wherever the card runs.** The frontend
splits its code, so many components are defined only after the page that
needs them loads. An element that is not defined yet renders as an empty tag
and upgrades if it is defined later. Safe on every dashboard:

| Element | What it gives |
|---|---|
| `ha-card` | The card frame, plus the `.card-header` and `.card-content` styles for children slotted into it |
| `ha-tile-container`, `ha-tile-icon`, `ha-tile-info` | The tile card's layout, ripple, focus ring and keyboard activation (the tile card is always loaded by Lovelace) |
| `ha-state-icon` | The icon Home Assistant shows for an entity, including a custom icon and state-based icons such as battery levels |
| `ha-icon`, `ha-button` | Icons and buttons (`appearance`: `accent`, `filled`, `outlined`, `plain`; `variant`: `brand`, `neutral`, ...; `size`: `xs`, `s`, `m`, `l`) |

Not safe from a card, because they load with specific pages or card features
only: `ha-control-select`, `ha-button-toggle-group`, `ha-filter-chip`,
`ha-chip-set`, `ha-bar`. Copy their look with design tokens instead (a bar:
`--ha-bar-background-color`, `--ha-bar-border-radius`).

A tile per entity, the same markup as the tile card:

```html
<ha-card class="tile" style="--tile-color: var(--state-sensor-battery-low-color)">
  <ha-tile-container data-id="sensor.front_door_battery">
    <ha-tile-icon slot="icon">
      <ha-state-icon slot="icon"></ha-state-icon>
    </ha-tile-icon>
    <ha-tile-info slot="info">
      <span slot="primary">Front Door</span>
      <span slot="secondary">15%</span>
    </ha-tile-info>
    <div slot="features"><!-- a bar or other extra row --></div>
  </ha-tile-container>
</ha-card>
```

```css
ha-tile-icon { --tile-icon-color: var(--tile-color); }
```

- **Properties without an attribute are set in JavaScript** after every
  `innerHTML` rebuild: `container.interactive = true`, `icon.hass = hass`,
  `icon.stateObj = stateObj`.
- **An interactive `ha-tile-container` fires `action`**, not a plain click
  you should rely on: listen for `action` and open more-info from it. It also
  covers Enter on the focused tile.
- **Slots add their own padding.** `slot="features"` gets
  `padding: 0 12px 12px` from the container, so a background set on the
  slotted element paints that padding too. Slot a plain wrapper and style a
  child.
- **The card header**: a child of `ha-card` with `class="card-header"` gets the
  native title style, and a following `.card-content` gets the native spacing.
  Your own rules for those elements still win, so the header can be a flex row
  that also holds the card's buttons.
- **State colors**: use the theme's state tokens rather than generic ones when
  they exist, such as `--state-sensor-battery-low-color`, `-medium-color`,
  `-high-color` and `--state-unavailable-color`, each with a generic fallback
  (`var(--state-sensor-battery-low-color, var(--error-color))`).
- **Verify in a browser** after a frontend update: the elements are internal
  and their properties and slots can change between versions.

## Visual editor

### Form editor (`getConfigForm`)

When every option maps to a selector, return a schema from the static
`getConfigForm()` and Home Assistant renders the form with the same controls
as the built-in cards — no editor element and no `config-changed` plumbing:

```js
static getConfigForm() {
  return {
    schema: [
      { name: "entity", required: true, selector: { entity: { domain: "sensor" } } },
      { name: "name", selector: { entity_name: {} }, context: { entity: "entity" } },
      {
        type: "grid",
        name: "",
        schema: [
          { name: "icon", selector: { icon: {} }, context: { icon_entity: "entity" } },
          { name: "threshold", selector: { number: { min: 0, max: 100, mode: "box" } } },
        ],
      },
    ],
    computeLabel: (schema) => (schema.name === "threshold" ? "Low battery threshold" : undefined),
    assertConfig: (config) => {
      if (config.entities) throw new Error("entities is YAML-only");
    },
  };
}
```

- `computeLabel` returning `undefined` keeps Home Assistant's own label for
  common names like `entity` and `icon`.
- `context` links a field to another one (the icon or name preview of the
  picked entity); `visible: { field, value }` shows a field conditionally.
- `type: "grid"` and `type: "expandable"` group fields. With an empty `name`
  (or `flatten: true`) their values stay at the top level of the config;
  otherwise they nest under that name.
- `assertConfig` runs on every change; throwing switches the dashboard to the
  YAML editor until the config is representable again. Use it for shapes the
  form can't show, not for ordinary validation.
- `computeLabel` and `computeHelper` receive the frontend's `localize`, which
  knows Home Assistant's strings but not the card's own dictionaries, and the
  form gets no `hass` to resolve the language. Labels for common names
  (`entity`, `name`, `icon`, `theme`) already follow the user's language; when
  the card's own labels must too (see "Internationalization"), write a custom
  editor element.

When a card defines both methods, `getConfigElement()` wins. Prefer the form
for a card whose options are all selectors; write a custom editor element for
localized labels, dynamic lists, previews or custom controls.

### Custom editor element (`getConfigElement`)

The editor is its own custom element. Build an `ha-form` schema, set
`computeLabel`, and dispatch `config-changed`:

```js
class MyCardEditor extends HTMLElement {
  setConfig(config) { this._config = config; this._render(); }
  set hass(hass) { this._hass = hass; this._render(); }

  _schema() {
    return [
      { name: "title", selector: { text: {} } },
      { name: "mode", selector: { select: { mode: "dropdown", options: [
        { value: "all", label: "All" }, { value: "low", label: "Low" },
      ] } } },
      { name: "threshold", selector: { number: { min: 0, max: 100, mode: "box" } } },
    ];
  }

  _render() {
    if (!this._hass) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => this._labels[s.name] ?? s.name;
      this._form.addEventListener("value-changed", (ev) => {
        // Round-trip the whole config: spread the existing config first so
        // keys the schema doesn't cover (hand-written YAML) survive edits.
        const config = { ...this._config, ...ev.detail.value };
        for (const [key, value] of Object.entries(config)) {
          if (value === "" || value == null) delete config[key];
        }
        config.type = this._config.type ?? "custom:my-card";
        this.dispatchEvent(new CustomEvent("config-changed", {
          detail: { config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.schema = this._schema();
    this._form.data = { title: this._config.title ?? "", /* ... */ };
  }
}
customElements.define("my-card-editor", MyCardEditor);
```

Keep option **values** stable (they're persisted config); only the **labels**
are display text and get localized.

Two editor rules that come straight from field bugs:

- **The editor must round-trip the full config.** Emitting only
  `ev.detail.value` silently **deletes** every key the `ha-form` schema
  doesn't model — a hand-written `entities:` list in YAML disappears the
  moment the user opens the visual editor. Always spread `this._config`
  first, then the form values (as in the example above).
- **Prune empty values instead of persisting them.** A cleared text field
  emits `""`; stored as `title: ""` it freezes the header blank and defeats
  any localized runtime default (which only applies when the key is absent).
  Delete empty-string/nullish keys before dispatching `config-changed`.

## Internationalization

A pure frontend card **cannot** use `hass.loadBackendTranslation` — that loads a
custom *integration*'s `translations/*.json`, and a card has no backend
component. Embed the dictionaries and localize yourself. This is the standard
community-card pattern (e.g. mushroom, device-card).

```js
const TRANSLATIONS = {
  en: { "card.all": "All", "editor.threshold": "Low battery threshold" },
  "pt-BR": { "card.all": "Todas", "editor.threshold": "Limite de bateria fraca" },
};

// Active HA UI language, with a supported fallback then English.
function resolveLang(hass) {
  const lang = (hass && (hass.locale?.language || hass.language || hass.selectedLanguage)) || "en";
  if (TRANSLATIONS[lang]) return lang;
  if (lang.split("-")[0] === "pt") return "pt-BR";
  return "en";
}

// Translate a key; English is the fallback, then the key itself.
function localize(hass, key) {
  const t = TRANSLATIONS[resolveLang(hass)];
  return t?.[key] ?? TRANSLATIONS.en[key] ?? key;
}
```

- Read the language from `hass.locale?.language` (fall back to `hass.language`);
  match exact code, then base language (`pt` → `pt-BR`), then `en`.
- Localize **both** the card UI **and** the editor — `computeLabel` and every
  select-option `label` go through `localize(this._hass, …)`.
- Default any user-facing default string (e.g. the card title) to `null` in
  `setConfig` and resolve it at render time via `localize`, so it follows the
  language instead of freezing one locale into the stored config.
- Include the resolved language in the render-skip **signature** so switching
  the HA language re-renders.

## Install & deploy

Two paths. They are **mutually exclusive** — never register the card from both
at once, or the second `customElements.define("my-card", …)` throws
`"my-card" has already been used` and the card fails to load.

### Manual (`www/` + resource)

1. Copy `<card-name>.js` to `config/www/`.
2. Register a Lovelace resource: URL `/local/<card-name>.js?v=N`, type
   **module**. Bump `?v=N` whenever you change the file to bust the browser
   cache.
3. Restart HA (needed the first time you add a `www/` file or change a
   resource).

### HACS (custom repository) — preferred for a public card

- Category **Dashboard** / `plugin`. Served from
  `/hacsfiles/<repo>/<card-name>.js`. Users add it via the **My Home Assistant**
  button (below); HACS then delivers updates on each release — no manual `cp` or
  `?v` bump.
- **Migrating manual → HACS:** remove the `/local/<card-name>.js` resource
  **and** the `config/www/<card-name>.js` copy, then restart HA, so only the
  `/hacsfiles/…` resource remains (otherwise the duplicate-registration
  conflict above).

## CI / release

CI reuses the shared workflows in `roquerodrigo/workflows` (same as the
integration repos), plus a syntax check on the card itself:

```yaml
# .github/workflows/ci.yml
jobs:
  syntax:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: node --check <card-name>.js

  validate:
    name: Home Assistant Marketplace
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: roquerodrigo/home-assistant-autopilot@latest
```

Home Assistant Autopilot recognises a dashboard card from `hacs.json` and the
module it names, so the same action, with no inputs, validates a card and an
integration.

The release lives in its own `release.yml`, gated on a successful CI run
(`workflow_run` on CI completion, `push` event only) — the same shape the
integration repos use (see `testing.md`, "CI/CD pipeline"), where the publish
step attaches the module instead of a zip:

```yaml
# .github/workflows/release.yml (jobs)
  release:
    # if / runs-on / permissions as in the integration repos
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

`package.json` `version` is bumped by the release PR on its own — no config
file is needed.

The catalog checks of a card run these: `license`, `information`, `topics`,
`archived`, `description`, `issues`, `hacsjson`, `images`. To go green:

- **`hacsjson`** — valid keys only (no `hacs` key).
- **`topics`** — the repo must have GitHub topics:
  `gh repo edit <owner>/ha-<card-name> --add-topic home-assistant,lovelace,lovelace-card,custom-card,hacs,dashboard`
- **`images`** — the README must contain at least one image. Add a **real
  screenshot** of the card to `assets/` and reference it, with made-up names
  and values as described under "Screenshots" in
  [documentation.md](./documentation.md). Prefer a genuine screenshot over
  the `ignore: images` action input; `ignore` is a last resort for a card that
  is manual-install only and will never be in the HACS store.
- **Release Autopilot** needs the `RELEASE_TOKEN` (a PAT with contents and
  pull-requests write) and `ANTHROPIC_API_KEY` secrets. The default
  `GITHUB_TOKEN` only works once GitHub Actions may open PRs —
  `gh api --method PUT repos/<owner>/ha-<card-name>/actions/permissions/workflow -F default_workflow_permissions=write -F can_approve_pull_request_reviews=true`
  — and even then its release PRs trigger no workflows and sit without
  checks, so prefer the PAT.

Repo setup: **public**, topics added, description set, issues enabled.

## README essentials

Follow [documentation.md](./documentation.md), card variant: `category=plugin`
in the open in Home Assistant button (`category=integration` sends it looking
for a `custom_components/` payload this repository does not have), **Usage**
and **Options** instead of Configuration and Entities, and a real
**screenshot** near the top, which also satisfies the catalog `images` check.
A card with a visual editor still documents its YAML options: the editor is a
convenience, not the spec. A private card gets no button until it is public.

## Verification (no pytest here)

Cards have no Python gate. Instead:

- `node --check <card-name>.js` — syntax.
- Deploy, then confirm the resource serves: `curl -s -o /dev/null -w '%{http_code}'
  http://<ha-host>:8123/hacsfiles/ha-<card-name>/<card-name>.js` → `200` (and the
  old URL → `404` after a rename/migration).
- In the browser: hard-refresh (or bump `?v`, below), confirm there is **no**
  "Custom element doesn't exist" error, the console shows the card's `loaded`
  line, and the **visual editor opens** (exercises the editor element).

### Busting the browser cache to test a card

A card copied onto a live instance keeps its resource URL until something
changes the `?v=`, and every browser that already loaded it keeps running the
old module. To force a fresh load without waiting for a release:

1. List the resources, then update **every** resource's URL through the
   Lovelace resources API — WebSocket `lovelace/resources/list` and
   `lovelace/resources/update` (`resource_id`, `url`, `res_type`), the
   Settings → Dashboards → Resources page, or a Home Assistant MCP tool that
   wraps them. Append one shared suffix, such as the current Unix timestamp, to
   the existing query (`/docker_monitor/card.js?v=1.4.1` →
   `?v=1.4.1-1795614862`; add `?v=<suffix>` where there is no query). Bumping
   all of them costs nothing and leaves no stale module behind, including
   cards that other cards depend on.
2. Confirm it took: `lovelace/resources/list` returns the new URLs at once;
   the `.storage/lovelace_resources` file follows a few seconds later, because
   the collection saves with a delay.
3. Load the dashboard and check that the card request carries the new query
   and answers `200`, with no console errors.

- **Never edit `.storage/lovelace_resources` by hand while Home Assistant
  runs.** The collection lives in memory and the next save overwrites the
  file, so the edit is lost or, worse, half-applied after a restart. The API
  writes the same file safely.
- **The bump lasts until the integration sets up again.** A registration
  that rewrites its resource to `?v=<version>` on every setup undoes it on the
  next restart or reload of the entry, back to the URL browsers cached with
  the old content. A content fingerprint in the cache-buster (see "Embedded
  companion card") makes that setup produce a new URL on its own; until a card
  has one, bump again after each restart.
- HACS sets its own `?v=`/`?hacstag=` on download, so a bumped HACS resource
  simply changes again on its next update.

## Gotchas

- **Text truncation needs `nowrap` + a `title`.** `text-overflow: ellipsis`
  only applies with `white-space: nowrap` (+ `overflow: hidden` and a
  `min-width: 0` flex child). Add a `title="<full text>"` attribute for
  accessibility — `alt` is only valid on `<img>`, not on a `<span>`.
- **Responsive column cap in one line.** To cap at N columns on wide screens and
  degrade responsively, drive the grid from a CSS variable:
  `grid-template-columns: repeat(auto-fill, minmax(max(<min>px, calc((100% - (var(--cols) - 1) * <gap>px) / var(--cols))), 1fr));`
  and inject `style="--cols:${config.columns}"` on the grid.
- **Render-skip signature.** Serialize the *visible* state (mode, sort, title,
  language, the shown items + values) and bail when unchanged; otherwise every
  `hass` tick rebuilds the DOM and flickers.
- **`.storage/` is Home Assistant's, not yours.** Change dashboard resources
  through the resources API (see "Busting the browser cache to test a card"),
  never by editing `.storage/lovelace_resources`; files under `www/` and
  `custom_components/` can be root-owned on the host, so copy cards in with
  `docker cp` when a plain copy is refused.
