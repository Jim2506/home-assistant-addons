# BUG-057 — After a reload without connection, waiting changes go out up to 15 s late

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.16.1 (/bugfix, 2026-12-28)
- **Found:** 2026-12-23, during `/bugfix` (the fixer of BUG-045)
- **Test cases:** none yet (closest: NT-OFF in .tests/ernaehrungstagebuch/09-offline.md)

## What happens
After the page was reloaded without a connection, the person is not confirmed yet and `online` is false. When Home Assistant is reachable again, the first `sync()` (from the `online` event or the 15 s tick) calls `flush()`, whose `personKnown()` only starts `checkPerson()` in the background and returns false, so nothing is sent. Because the queue is not empty, `sync()` doesn't try the profile itself either. The waiting changes go out only at the next trigger (the next 15 s tick or a visibility change) and stay marked „Noch nicht übertragen“ until then.

## Steps to reproduce
1. Open the Ernährungstagebuch with Home Assistant reachable, then cut the connection.
2. Make a change (an entry or a body value) and reload the page.
3. Restore the connection: the change stays „Noch nicht übertragen“ for up to 15 s.

## Expected
The queue is sent as soon as Home Assistant has confirmed the person.

## Cause
`nutrition_tracker/app/static/js/store.js`:
```js
async function personKnown() {          // :84
  if (confirmed) return true;
  if (online) return checkPerson();
  checkPerson();                         // background only, nobody flushes when it resolves
  return false;
}
...
export function flush() {               // :324
  flushing ||= exclusive(async () => {
    if (!(await personKnown())) return;  // returns at once after an offline reload
...
export async function sync() {          // :477
  await flush();
  if (!online && !queue().length) {      // a non-empty queue skips the profile probe
```
`fromServer()` (:92) confirms the person but doesn't start a flush.

## Fix idea
When the background `checkPerson()` of `personKnown()` succeeds, start `flush()` (or have `fromServer()` start it when the queue holds this person's changes). The UI test `test_undo_of_a_move_offline_is_queued_at_once_and_kept_over_a_reload` (BUG-045) works around it by sending the `online` event twice; drop that workaround with the fix.
