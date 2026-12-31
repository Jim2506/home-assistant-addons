# 0106: An Open Food Facts pick uses the search's answer and doesn't wait for a slow picture

- **Status:** accepted
- **Date:** 2026-12-31
- **Feature folder:** [.features/0007-faster-off-pick](../../.features/0007-faster-off-pick/)
- **Context of:** [0079](0079-general-foods-merged-search-and-unlinked-ingredients.md) (Open Food Facts search), [0085](0085-review-backend-hardening.md) (pictures written whole or not at all), [0098](0098-busy-state-on-slow-actions.md) (the busy state, which named this as its own feature); BUG-078

## Context

Tapping an Open Food Facts result in „Eintragen“ waited for two outside requests, one after the other: the product was read again, although the search had just listed it, and its picture was downloaded before anything was saved. „Speichern“ of a scanned product waited for the picture too. When Open Food Facts was slow, that took many seconds.

## Decision

- **A search's drafts are kept as the answers to looking their products up** (`off.keep_found`), in the cache there is already: 15 minutes, on the server. A pick then asks Open Food Facts nothing and uses none of the 15 product reads a minute. Both requests ask for the same fields and go through `off_draft`, so the draft is the same. A product read lately isn't replaced, only one that was unknown. Without a kept draft (too old, add-on restarted) the product is read as before. The app still sends only the EAN, so data labelled Open Food Facts always comes from there.
- **A new product is saved first, then its picture is loaded in the background** (`product_data.save_new_product`, `load_picture`, in both add-ons). The answer waits for it at most 1.5 s (`PICTURE_WAIT`, the user's decision), so a quick picture is there at once as before. A later one is added when it arrives, within the 25 s Open Food Facts work may take in all. Until then the product shows the first letter of its name, like one without picture.
- **A late picture changes nothing else.** It is stored in one transaction, only if the product is still there without a picture and this is the download it waits for. An own photo saved meanwhile stays. The Essensplaner gives the id of a deleted product to the next one (BUG-221), so a new row ends the wait for an older download of its id.
- **In the Ernährungstagebuch, entries and recipe items saved meanwhile get the picture too** (`catalog.copies_get_picture`), because they copy it from the product. `entries.updated` stays as it is: a change waiting on a phone would be refused otherwise (0045).
- Only the request that saves the product downloads its picture. Changing a saved product (`PUT`) works as before.

## Considered and dropped

- The app sends the search's draft back: a second way in, for data that is no longer known to come from Open Food Facts.
- Not waiting for the picture at all: the first letter would show nearly every time, also when Open Food Facts is quick.
- Remembering pictures still to load across a restart: a schema change in both add-ons for a rare loss.

## Consequences

- An open page doesn't get a late picture by itself; it is there the next time the page or day is loaded.
- A picture still loading when the add-on restarts is lost (accepted by the user), as after a failed download; „Foto“ in the product form adds one.
- A picked product has the values of the search, up to 15 minutes old: those the user saw in the list.
- Tests wait for downloads under way with `product_data.wait_for_pictures()` before their database goes away (`no_picture_left` in both `conftest.py`).
- Whether 1.5 s is enough for most pictures, and whether the real search answers all fields, is checked by hand: NT-ADD-033 in `.tests/`.
