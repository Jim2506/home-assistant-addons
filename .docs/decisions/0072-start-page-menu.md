# 0072: A quieter start page: ⋮ menu and a floating add button

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0020](0020-screen-redesign.md) (screen layout), [0033](0033-times-nutrition-cooking-fixes.md) and [0068](0068-tidy-older-recipes-and-duplicates.md) (the hints on the start page)

## Context

The Sammlungen page had grown: under the grid were a full-width "Rezept hinzufügen" button and four more buttons (Zutaten und Vorrat, Produkte und Nährwerte, Sichern und wiederherstellen, KI-Nutzung und Kosten), and above it up to three notices (imports running, recipes without times and nutrition, possible duplicates). On a phone the collections, which are what the page is for, started low and the buttons below needed scrolling.

## Decision

- **Adding a recipe** is a round "+" button (`.fab`) at the bottom right, above the navigation, on the start page and in a collection's view. `#app` gets room below while it is there, so it never covers the last card.
- **The four pages used now and then** move into a "Mehr" sheet behind a ⋮ button in the header.
- **Hints that wait for a decision** move into the same sheet, under "Hinweise": recipes without times and nutrition ("Ermitteln") and possible duplicates ("Ansehen"). The "Hinweis ausblenden" cross went; opening the sheet counts as seen.
- **A dot on ⋮** shows a hint not seen yet. `localStorage` keeps the number seen per hint (`factsBannerHidden`, `duplicatesSeen`); the dot shows when there are more than that. When there are fewer (filled in, kept, deleted), the number drops with them, so the next new one shows the dot again. Each count changes only after its own answer has come, not from the empty start value.
- **Work that runs** stays on the page as a one-line notice: imports, filling in times and nutrition (now or in a batch).

## Consequences

- The start page shows the header, the search and the grid; the extra pages are one tap further away.
- The browser tests open these pages through the menu (`more(page, label)` in `tests/test_ui.py`).
