# 0067: Cooking timers on every device, undo after a tick

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0032](0032-timers-to-taste-blueprints.md) (timers survive a reload), [0048](0048-ux-quick-wins.md) (undo instead of asking), [0062](0062-timers-and-polish.md) (timers on the server, tick delay); backlog ideas "Timers on every device" and "Rückgängig after checking off"

## Context

- **Timers:** since 0062 the add-on knows every running timer, but only to fire the HA event when one ends. A timer started on the phone was not on the kitchen tablet, and stopping it there wasn't possible.
- **Ticks:** a checked item stays in place for 600 ms, and a second tap in that time takes it back (0062). A mistap noticed later meant finding the item under "Erledigt" and unticking it there.

## Decision

- **The server keeps the timers always**, also outside HA (`state.cook_timers` is made at startup, `CookTimers(fire=None)` without the Supervisor token). The HA event still only fires inside HA, and `{notify}` says so.
- **`GET api/timers`** answers `{instance, timers}`: the running timers `{key, label, recipe, seconds}`, ending first first.
  - It gives the seconds left instead of the end time, since the devices' clocks differ.
  - A timer that ended, or was stopped, leaves the list.
  - `instance` is new with every start of the add-on (also in the answer of `PUT`). A page notes it on each timer the server has (`shared`).
- **Every page takes them** (`syncTimers` in `cook.js`):
  - when it opens, when it comes back to the front, and every 15 seconds while it is shown;
  - `mergeTimers` (a pure function, tested table-driven) adds a timer started elsewhere and takes a new end time when it differs by more than 2 s (less is the request's delay);
  - it drops a timer the server no longer has, if the same instance had it (`shared`) and it still had time left: it was stopped on another device;
  - **After a restart** (another instance) the server's list is empty. A page then doesn't drop its timers; it sends them again;
  - one that is about to end stays, so it rings on every device that shows it.
  - **Timers started offline:** they are not `shared` and stay. They are sent at the next sync, so the other devices learn of them once the connection is back.
  - **No overwriting:** while a page's own change is on its way (`sending`), it doesn't merge. An answer from before the change would undo it.
  - The ring, the toast and the strip at the top are as before, on every device.
- **Undo after a tick:** when a tick is sent (after the 600 ms), a toast says "„Brot“ abgehakt" with **Rückgängig**.
  - It unticks through the same offline queue, so it also works without a connection.
  - With fast check-offs each toast replaces the last, so only the last tick can be undone this way. The rest are under "Erledigt".
  - Unticking shows no toast.
- The tests start every test with an empty timer list (`conftest`), since the UI tests' server lives across tests.

## Consequences

- A timer started on any device runs on all open ones, can be changed or stopped there, and rings on each. A device that was closed shows it when it opens again.
- Every open page asks the add-on once every 15 seconds; the answer is a short list. It also brings the "Das Add-on wurde aktualisiert" notice sooner.
- An add-on restart (an update) loses no timer that is open on a page: the next sync of that page sends it again. Only a timer whose pages are all closed is gone; the HA event for it doesn't come.
- Checking off while shopping shows a toast each time. It goes away by itself and doesn't cover the list's rows.
