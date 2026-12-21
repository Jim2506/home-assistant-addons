# 0062: Timers with the app closed, theme colors, safe areas and touch polish

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0019](0019-visual-system.md) (visual system), [0032](0032-timers-to-taste-blueprints.md) (timers and blueprints), [0048](0048-ux-quick-wins.md), [0058](0058-back-gesture-and-accessibility.md); review findings UX-5, UX-7, UX-11 to UX-13, FE-9, FE-11

## Context

The review's remaining polish:

- **Cooking timers only ring while the page is open** (UX-5). On a phone the screen locks or the app goes to the background while something simmers, and the timer stays silent.
- **The tracker's add button covers the last diary entries** (UX-7).
- **Offline dead ends** (UX-11): the planner's offline notice only offered to reload, although the shopping list works offline; the tracker's profile failed to save without saying why.
- **Products live on different pages** in the two add-ons (UX-12).
- **Touch details** (UX-13): a checked shopping item jumped away at once, so a wrong tap was hard to see; the cooking mode had only buttons to change steps; a recipe without steps opened an empty cooking mode; the phone keyboard's enter key said nothing about what it does.
- **Hard-coded colors** (FE-9) against 0019: the toast, placeholder letters, delete buttons and the buttons over photos.
- **Safe areas** (FE-11): `env(safe-area-inset-*)` is 0 inside an iframe, so in the iOS Companion app the bottom bar could sit under the home indicator.

## Decision

- **Timers on the server too.** The cooking mode keeps its timers in `localStorage` as before, and reports each start, change and stop to `PUT`/`DELETE api/timers/{key}` (a random key per timer). Inside HA the add-on keeps a thread timer per key (at most 20) and fires the HA event `essensplaner_timer_finished` with label, recipe and the HA user from the ingress headers. A new blueprint `timer.yaml` sends that as a phone notification. An event, not a notification sent by the add-on: whom to notify and how (phone, speaker, several devices) is the user's choice in an automation, as with the other blueprints. Reporting is best effort: a failed request is ignored, and timers are lost when the add-on restarts (the page still rings by itself).
- **The add button leaves while scrolling down** (tracker diary) and comes back on scrolling up or on keyboard focus.
- **Offline:** the planner's notice offers "Zur Einkaufsliste" next to "Neu laden"; the tracker's profile says that saving needs a connection and keeps the entries.
- **Products stay where they are** (UX-12, no change). Each app keeps products with its other secondary pages; the tracker's products are its own tab because scanning and searching products is daily work there, while in the planner they are an occasional detail of nutrition values.
- **Touch:** a checked item stays in place, crossed out, for 600 ms before the list moves it; a second tap in that time cancels it, and leaving the page applies pending checks. Swiping left or right in the cooking mode changes the step (60 px, not on buttons, timers or the ingredients). A recipe without steps shows a message instead of the cooking mode. Inputs that act on enter carry `enterkeyhint` (`search` or `done`).
- **Colors only from the theme block.** Rules use variables; the variable blocks at the top of `app.css` hold HA's defaults and three app colors without an HA equivalent: the scrim behind sheets and under buttons on photos (`--scrim-color`, `--scrim-strong-color`) and `--shadow-color`. Text on colored surfaces uses `--text-primary-color`. The toast takes `--primary-text-color` as background and `--primary-background-color` as text, so it inverts with the theme like HA's snackbar. `tests/test_frontend.py` fails on a color value or `env()` below the variable blocks.
- **Safe areas from HA's page.** `app.css` uses `--safe-top`/`--safe-bottom` (default: `env()`). Behind ingress, `theme.js` measures HA's insets in the parent page (HA's `--safe-area-inset-*` variables, else `env()`) and sets the part the frame overlaps, again on resize. Where HA's own layout already keeps the frame clear, that part is 0.

## Consequences

- A timer notification needs the blueprint (or an own automation) and the Companion app; without them nothing changes.
- The blueprint notifies one phone about every timer; an own automation that filters on `user_id` sends each person only their own timers.
- The safe-area handling could not be checked on an iOS device; the browser test covers the arithmetic with insets set on the parent page.
