# 0092: The floating "+" stays visible while scrolling

- **Status:** accepted
- **Date:** 2026-12-28
- **Supersedes:** the hiding of `fab(...)` in [0083](0083-ui-unification.md) ("it leaves while the page scrolls down and comes back on the way up"; `.fab.away` in `base.css`)

## Context

Since 0083 the floating "+" of both apps (Sammlungen and a collection: „Rezept hinzufügen“; Tagebuch: „Mahlzeit eintragen“) moved out of the way while the page scrolled down, so it covered no row's values (review UX-7), and came back on the way up. In use on a phone this read as the button disappearing: further down the diary there was no way to add an entry without scrolling back up first.

## Decision

- **The "+" always stays in place**, in both apps and in both scroll directions. `ui.js`'s `fab()` no longer tracks the scroll; `.fab.away` and the transition are gone from `base.css`.
- The page keeps its room below the last row (`#app:has(.fab) { padding-bottom: 72px; }`), so at the end of the page the button covers nothing. While scrolling it may cover the end of a row for a moment; that is accepted.

## Consequences

- Both add-ons get a patch release (a shipped shared file changed).
- `test_the_add_button_stays_while_scrolling` in the tracker's `tests/test_ui.py` replaces the test of the hiding.
