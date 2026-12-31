# 0103: A queued shopping list change is applied once, however often it is sent

- **Status:** accepted
- **Date:** 2026-12-31
- **Amends:** [0010](0010-offline-shopping-list.md) ("the op is replayed: harmless for check-offs, but an added item can appear twice")

## Context

The app keeps a change in its queue until it has seen the answer. A page that is closed, replaced by another Home Assistant page or cut off never sees it, so the change goes out again at the next opening; over plain HTTP two open tabs send the queue at the same time. An added item was then saved twice (BUG-135). A repeated tick isn't harmless either: another phone may have unticked the item, or cleared it and added it again, and the old tick came back days later (BUG-138).

## Decision

- **The app sends the id of each queued change** (`change_id`, the id it has in the queue) with ticks, added items, „Erledigte entfernen“ and its undo.
- **The server remembers the ids it has applied**, with their answer, in the table `applied_changes`. One that comes again isn't applied and gets the first answer (`shopping.once`). Checking the id, the change and remembering it are one transaction that takes the write lock first, so the same change twice at once is applied once, and one that failed is applied when it is sent again.
- **The latest 1000 ids are kept.** That is weeks of shopping for a phone that opens the app again late. A table and not a JSON value in `settings`: every tick would rewrite the whole list there.
- **Without an id a change always counts**: an app from before that is still open, and the online-only actions, which aren't queued.

## Consequences

- A tick may go out right when the page is left, without coming back later.
- `DELETE api/shopping/checked`, a clearing queued by the version before, has no id and works as before.
- The Ernährungstagebuch's queue is unchanged: its entries have their own ids already, and older values that come back there are a separate matter (BUG-133).
