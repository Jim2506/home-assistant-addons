# 0091: After the move, a restore with products needs the Ernährungstagebuch

- **Status:** accepted; without the Ernährungstagebuch installed superseded by [0105](0105-products-need-the-tracker-after-the-move.md) (the products are restored here)
- **Date:** 2026-12-23
- **Context of:** [0042](0042-tracker-essensplaner-link.md) (products move to the Ernährungstagebuch), [0057](0057-data-at-the-boundaries.md) (backups follow the products, MP-3); BUG-030

## Context

Decision 0057 sends a backup's products to the Ernährungstagebuch when they live there, and restores nothing when it refuses. While the Ernährungstagebuch was stopped, `in_tracker()` was false, so the Essensplaner restored the products into its own `products` table and the links into `ingredient_products`, together with recipes, plan and list.

On an installation whose products had already moved (`settings.products_moved`), the move never runs again. Once the Ernährungstagebuch was back, the app read only `tracker_products`: the restored products and links sat unused in the old table, lost to the user without a message. `DOCS.md` already said that nothing is restored unless the Ernährungstagebuch runs.

## Decision

- **After the move, a backup file with products is refused while the Ernährungstagebuch is stopped**: `POST api/backup` answers 424 with „Das Ernährungstagebuch läuft nicht. Die Produkte des Backups gehören dorthin: starte es und spiele das Backup dann noch einmal ein.“ It checks this before anything is written, so nothing is restored. The restore dialog shows the message.
- A file without products is restored as before; it doesn't need the Ernährungstagebuch.
- **Before the move** (never moved, e.g. the Ernährungstagebuch not started yet) the products still go into the Essensplaner's own table. They move with the others on the Ernährungstagebuch's next start.

## Consequences

- No restore puts products where no one reads them.
- Restoring a full backup while the Ernährungstagebuch is stopped needs a second try after starting it.
