# 0105: After the move, products are changed only with the Ernährungstagebuch, unless it isn't installed

- **Status:** accepted
- **Date:** 2026-12-31
- **Context of:** [0042](0042-tracker-essensplaner-link.md) (products move to the Ernährungstagebuch once), [0104](0104-backup-needs-the-tracker-after-the-move.md) ("stopped" and "not installed" told apart); BUG-219, BUG-220
- **Supersedes:** in [0091](0091-restore-needs-the-tracker-after-the-move.md) the refusal of a restore also without the Ernährungstagebuch installed; in 0042 that the products never move a second time

## Context

After the move the Essensplaner's own product tables keep the state of that day. While the Ernährungstagebuch was stopped, the app fell back to them for everything: a product added, changed, deleted or linked then went into tables no one reads once the Ernährungstagebuch runs again. The change was gone without a message.

Restoring was stricter (0091), but didn't ask whether the Ernährungstagebuch was still installed. After uninstalling it for good, a file with products could never be restored.

The move was remembered for good. Someone who used the own products after uninstalling the Ernährungstagebuch lost sight of them on installing it again. The kept links pointed to ids of the old database; the new one gives the same ids to other products.

## Decision

- **While the Ernährungstagebuch is installed but stopped (or can't be reached), adding, changing, deleting and linking a product is refused** with 424 and a message to start it, chosen by the user over moving the changes later. So are what only leads there: reading photos (before the paid call) and the Open Food Facts search for a scanned code. Looking at products still works, from the own tables; the products page says on top that they are as of the move.
- **Without it installed the own products are the ones in use**: changing them and restoring a file with products work as before the move.
- One function answers where products are changed, backed up and restored: `tracker_bridge.products_in_tracker()` (Ernährungstagebuch, own, or 424).
- **What only carries links along is never refused**: renaming, merging and tidying ingredients take the links along in both tables. „Kein Produkt nötig“ is kept in the Essensplaner and works as well.
- **Uninstalled, then installed again: the own products move once more.** When the Supervisor clearly says "not installed" (at the start of the Essensplaner, on the products page, or on a change), `products_moved` is replaced by `tracker_gone`, the day it was noticed. Stopped, or no clear answer, never does that. Nothing else changes until the next move.
- **That move tells valid links from stale ones by the products' `created` day**: a link in `tracker_products` stays only if its product there is older than `tracker_gone`, i.e. the Ernährungstagebuch came back with its old data (a backup of Home Assistant). In an empty new one every product is newer. A valid link wins over the own one of the same ingredient; linking an ingredient while it wasn't installed removes the old one, so the newer choice counts.

## Consequences

- No product change is lost silently. Changing products needs the Ernährungstagebuch running, as saving and restoring a backup do.
- Reading paths and the products page ask the Supervisor no more often than before; they use the kept answer. Only a refused or own-table change asks it again.
- Products added while the Ernährungstagebuch was stopped before this change stay in the own tables; they come back only if it is uninstalled.
- If the Ernährungstagebuch is uninstalled and installed again without the Essensplaner noticing in between (no restart, no look at the products), the products don't move again.
- After a second move, own products deleted in the Ernährungstagebuch after the first one are there again: they were in use again meanwhile.
- A product of the old data created on the very day it was uninstalled counts as new: its link goes.
