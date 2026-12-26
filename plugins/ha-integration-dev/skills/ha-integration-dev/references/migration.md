# Bringing an existing integration to this structure

For an integration that predates the current layout. The result behaves the
same for whoever already uses it, apart from the defects that get fixed.

## What must not change

- Entity `unique_id`s, suggested entity ids and device identifiers.
- Keys and meaning of `entry.data` and `entry.options`, the entry version and
  its `unique_id`.
- The `attribution` attribute, even in a local integration that would not add it
  today.
- State values (an empty text that becomes `None` turns the state into
  `unknown`), attribute names, translation keys of entities, and the names
  and fields of actions.
- Names shown to the user. Some also name external statistics.
- The type name of an embedded card, and the URLs of the card and its images.

When one of them has to change, it gets a tested migration
(`async_migrate_entry`, `er.async_migrate_entries`) and a mention in the pull
request.

## Order of work

1. **Pin the contract first.** On the current code, write a test that asserts
   the list above, with the values an installation already has stored, such as an
   entry with its old `unique_id` or a dashboard resource with the old URL. Keep
   it green from the first commit to the last. It never asserts the version of
   the integration, or the release pull request breaks it, and tolerates attributes
   that core adds on the next bump. It covers the sequence of states too, not only
   the last one: a value that used to change once and now changes twice fires the
   automations twice.
2. Bump Home Assistant and the harness, and fix what the suite reports.
3. Move the modules into packages, one class per file.
4. Turn payloads into models, with the parsers inside the client's error
   boundary.
5. Bring into each entity class what describes it: icons from `icons.json`, whose
   `icon` state attribute then appears, and fixed values from an
   `entity_description`.
6. Fix each defect with a test that fails without the fix.
7. Rewrite `CODE_STYLE.md`, `CLAUDE.md` and the README to describe the result,
   never the migration.
8. Run the audit script until it reports nothing, then compare a live instance
   before and after: the same entities, ids, states and attributes.

## Migrating stored ids

A migration of the entity registry never makes the setup fail. Skip an entity
whose new `unique_id` is already taken: `er.async_migrate_entries` raises
`ValueError` on it, which is what happens when an installation holds two old ids
of the same item.

An entry whose `unique_id` went stale is corrected in `async_migrate_entry`
with a higher `MINOR_VERSION`, which the previous release still loads.

## Fixed `unique_id` of a single entry

A flow that calls `async_set_unique_id(DOMAIN)` only to allow one entry uses
`"single_config_entry": true` in the manifest instead. The existing entry keeps
its stored `unique_id` and loads as before.
