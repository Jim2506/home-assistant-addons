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
- **A product id counts only in the add-on it came from.** Own products and the Ernährungstagebuch's have the same small ids (there the general foods), so a page opened while it was stopped would change another product once it runs. Every product has a `store` (`own`, or `tracker` with the number of moves, so a newly installed Ernährungstagebuch is another one). The app sends it with the id when it opens, changes, deletes or links a product; if the products come from elsewhere by then, the server answers 409 and changes nothing. The form stays open with what was typed, and the list behind it is loaded again. Without `store` (an older app still kept on a phone) nothing is checked, as before.
- **Uninstalled, then installed again: the own products move once more.** When the Supervisor clearly says "not installed" (at the start of the Essensplaner, on the products page, or on a change), `products_moved` is replaced by `tracker_gone`: the day, and the own products, links and „Kein Produkt nötig“ marks as they are then. Stopped, or no clear answer, never does that. Nothing else changes until the next move.
- **What moves then depends on whether the Ernährungstagebuch has its old data**, i.e. any product `created` before that day:
  - A new, empty one gets all own products and links, as the first time. The links to the old one's ids go.
  - One restored from a backup of Home Assistant gets only what differs from `tracker_gone`: added products, links chosen or removed (also by „Kein Produkt nötig“), and of a changed product the changed values (its other values there stay). With nothing changed, nothing moves: what was deleted, renamed or unlinked there stays so. A changed product that was deleted there is added again.

## Consequences

- No product change is lost silently. Changing products needs the Ernährungstagebuch running, as saving and restoring a backup do.
- Reading paths and the products page ask the Supervisor no more often than before; they use the kept answer. Only a refused or own-table change asks it again.
- Products added while the Ernährungstagebuch was stopped before this change stay in the own tables; they are in use again only once it is uninstalled.
- If the Ernährungstagebuch is uninstalled and installed again without the Essensplaner noticing in between (no restart, no look at the products), the products don't move again.
- After a move into a new, empty Ernährungstagebuch, own products deleted in the old one are there again: they were in use again meanwhile.
- With its old data back, a changed product is found there by its EAN, or by name and brand as they were before the change. One without EAN that was also renamed there is added beside it. An added product with an EAN known there uses the one there, as in the first move.
- An own product deleted while the Ernährungstagebuch wasn't installed stays in its old data (it belongs to everyone there); its ingredients are unlinked.
- If all products of the old data were created on the day it was found uninstalled, it counts as new and empty.
- Accepted by the user as rare cases (2026-12-31), both only when the Ernährungstagebuch was uninstalled and comes back with old data from a backup:
  - An ingredient linked to a product that is newer than that backup keeps its link. The next new product there can get the same id, and the ingredient then counts with that one until it is linked again. If the backup is from before the first move, the own products don't move again either.
  - If it refuses a changed product (e.g. one without kcal any more that a recipe there uses), the move fails and is tried again every 10 minutes; until then the Essensplaner uses its own products. The log says why.
