# Lifecycle: tasks, processes and connections

Read this before writing or reviewing anything that outlives a single call: a
background task, a push listener, a BLE or socket connection, a subprocess, a
timer, a local server. Most real defects in integrations live here, and none
of them shows up in a happy-path test.

## Setup and unload

- **Register the release before acquiring.** `async_unload_entry` never runs
  for an entry that failed to load; `entry.async_on_unload` callbacks run in
  both cases. Build the client, register its close on the next line, then
  await:

  ```python
  client = <Domain>ApiClient(...)
  entry.async_on_unload(client.async_close)
  await coordinator.async_config_entry_first_refresh()
  ```

- A client the config flow builds only to probe the connection is closed in a
  `finally`.
- **What Home Assistant does with entry tasks on unload:**

  | Created with | On unload |
  | --- | --- |
  | `entry.async_create_task` | **Not cancelled.** Awaited for up to 10 s, then left running with a warning |
  | `entry.async_create_background_task` | Cancelled, then awaited |

  Anything that sleeps, loops or waits for a device is a background task.
- **Never arm a timer after shutdown.** A `finally` that reschedules runs
  during unload too: check the coordinator's or the owner's stopped flag first.
- **Entries are not unloaded when Home Assistant stops.** Whoever owns a child
  process, a network service, an mDNS record or a session the device never expires
  also listens to
  `EVENT_HOMEASSISTANT_STOP`, through `entry.async_on_unload(hass.bus.async_listen_once(...))`.
  That handler only releases. It writes no states and deletes no issues: the last
  state is restored on the next start, and deleting an issue loses the user's
  "ignore". What it closes often reports its own end, so silence those callbacks
  first.
- `entry.runtime_data` is deleted on unload. A hook that can run on an unloaded
  entry (`async_remove_config_entry_device`, `async_remove_entry`, diagnostics)
  checks `entry.state is ConfigEntryState.LOADED` before reading it.
- `async_remove_entry` deletes every `Store` the entry created, not only the
  token store. A `Store` written on every poll uses `async_delay_save`, and
  removal goes through the same `Store` object, or a pending write recreates the
  file.

## Start, stop and concurrency

- **One lock covers start, stop and reset** of the same resource. A button
  pressed twice, or a reload during a slow start, otherwise builds two of it.
- **Re-check the state inside the lock.** Without it the lock only queues
  duplicates: ten callers that find the session expired log in ten times.
- **Re-check after every `await` that precedes an acquisition**: is the owner
  still running, does the caller still want this? A viewer may have left while
  the stream URL was being resolved.
- **A device that accepts one connection at a time** needs one `asyncio.Lock`
  in the API client. `PARALLEL_UPDATES` does not replace it: it is per
  platform, and does not cover the coordinator or actions. It also hides a double
  press in tests that go through the entity: call the manager twice directly.
- Cancelling a call that runs in the executor does not stop its thread. The lock
  is released by the job when it ends, not by the caller, and closing the client
  is what makes the job end.
- A job still queued when its caller is cancelled must never run: a command would
  reach the device after the user gave up. The job checks a flag right before it
  connects. Test it with every executor thread busy.
- An outer timeout is longer than the sum of the inner ones, or it interrupts
  the cleanup.

## Cancellation

- Cleanup of a half-open connection or process must also run on
  `CancelledError`, which `except Exception` does not catch. Use `finally`, or
  `except BaseException` followed by `raise`.
- To stop a task you own, do not write
  `with suppress(asyncio.CancelledError): await task`: it also swallows the
  cancellation of the caller. Use:

  ```python
  task.cancel()
  await asyncio.gather(task, return_exceptions=True)
  ```

## Supervisors and reconnection

- **One owner reconnects**, the SDK or the integration, never both. If the
  integration supervises, disable the SDK's own reconnection.
- Everything the loop does is inside its `try`, building the stream included.
  An exception raised outside it kills the supervisor silently.
- Every early return and every failure path reschedules the next attempt.
- What comes from another integration is a boundary. `stream_source()` of a
  camera can raise anything its library raises, not only `HomeAssistantError`:
  catch `Exception` there and treat it as "not available now".
- Releasing an idle connection and opening it again restarts the supervisor and
  skips its pause. While it is backing off, keep it: there is nothing to release.
- Credential errors stop the loop and start reauth. Retrying them forever ends
  in an account lockout.
- A reconnection triggers a refresh, since events were lost meanwhile. When the
  requests are limited or cost a sign-in, only after an outage that lasted
  (30 s or more): a link that flaps would otherwise poll without a pause.

## Push together with polling

- `coordinator.async_set_updated_data` cancels the scheduled poll and the
  pending debounced refresh, and restarts the interval. When some data only
  comes from polling, frequent pushes postpone it indefinitely. Replace `data`
  and call `async_update_listeners()` instead, which leaves the interval alone,
  or give that data its own coordinator. Do not set `last_update_success`: while
  the polls fail and the pushes arrive, every entity would flap, and an
  automation that watches a state would fire on each recovery.
- A poll that started before a push must not overwrite the pushed fields with
  older ones. Stamp readings with the time they were observed and keep the
  newest.
- `last_update_success` is `True` before the first poll. When the entry loads
  without waiting for it, `available` also checks that there is data.
- One-shot data on the coordinator ("changes since the last refresh") is
  cleared at the start of `_async_update_data`, so a failed refresh does not
  announce the same change twice.
- An event entity that comes back from `unavailable` writes the recovered state
  before it triggers, or automations with `not_from: unavailable` miss the event.
- The first read of a history or an event log only records where it stands; it
  never fires events. Finish reading every page before calling it seeded.

## Subprocesses

- Enter `try/finally` on the line after `create_subprocess_exec`. On **every**
  exit: `terminate()`, bounded wait, `kill()`, bounded wait. Keep that sequence
  in one helper and use it for short probes too. Wait with `communicate()`: a
  child that flushes into a full pipe never reaches `wait()`.
- Never print the command line of a process, in code or while debugging. It
  carries stream URLs with their passwords.
- Drain every pipe. Keep the last lines of stderr and log them, redacted, with
  the exit code: `ffmpeg` quotes its input URL, password included.
- A running process or an open socket does not prove that it works. Put a
  watchdog on the output.
- The last frame of a source that stopped covers an ordinary reconnection and no
  more: end the video at a limit slightly above the time a reconnection takes.
  Ending it at once is as wrong as freezing it, because HomeKit opens the URL
  once and does not come back.
- `stream` waits 10 s more after each failed attempt. When the source is back,
  call `stream.update_source()` on that transition, only while
  `stream.available` is false: it restarts a healthy stream too.

## Local servers

- An aiohttp server that streams needs `handler_cancellation=True`, so a viewer
  that leaves cancels its handler, and a `shutdown_timeout` of a second or two.
  The default is 60 s and is waited twice. `async_unload_entry` has no time limit
  of its own (the 10 s one covers only the tasks of `async_on_unload`), so
  everything it awaits needs one.
- Start what the handler needs **after** the response is prepared, inside its
  `try/finally`.
- The session counts its viewers itself. A source without viewers may close; a
  source with one never closes by an idle timer.

## Physical commands

- When the connection fails **after** a command was sent, the outcome is
  unknown. Schedule a re-read of the state instead of keeping the old one.
- A failure of a secondary step (clock sync, a log read) never fails a command
  that was already confirmed.
- With several devices in one entry, refresh the one that changed, not all.

## What to test

- Setup that fails after the resource was acquired: it is released.
- Unload while an operation is in flight: nothing is re-armed.
- Cancellation in the middle of a connection or of a subprocess.
- Two concurrent starts, and a stop during a start.
- **The poll after the failed one**, not only the failure.
