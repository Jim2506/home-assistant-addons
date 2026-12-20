# 0040: Tracker phase 3: body measurements and Bericht

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0039](0039-tracker-overview-and-own-recipes.md), phase 3 of [nutrition-tracking.md](../nutrition-tracking.md)

## Context

- Phase 3 adds Gewicht, Hüfte and Taille with the Bericht: charts over a period, BMI, progress from start to target weight, and a quick way to enter today's weight.
- Height, start and target weight are already in the profile (0038). The bottom bar has five places; Bericht needs one.

## Decision

- **Measurements** (`measurements`): one value per person, kind (`weight`, `hip`, `waist`) and day, keyed by these three. `PUT api/measurements/{kind}/{day}` sets the value and is idempotent, so phase 4 can queue it as it is; `DELETE` removes it. Future days and implausible values (weight 20–400 kg, hip and waist 30–300 cm) are refused. Private like the diary.
- **Report** (`GET api/report?kind=&days=`): the values of the last `days` days, oldest first, each with the change to the value before (also when that one is older than the period) and, for the weight, the BMI. Also the latest and the first value overall. For the weight: start (the profile's start weight, else the first weight entered), target, change since the start, what is left to the target, progress in % (clamped to 0–100, works for losing and gaining), and the BMI of the latest weight. Computed on the server, so it is tested once.
- **Bericht** (tab, `report.js`): kind tabs, a card with the latest value (weight: since start, progress bar with start and target, "noch … kg bis zum Ziel" or "Ziel erreicht", BMI with the WHO class), "Heute" with −/+ (0,1 kg, 0,5 cm) starting from today's or the latest value, period chips (1 Monat, 3 Monate, 6 Monate, 1 Jahr), an SVG line chart with the target as a dashed line, and the list (newest first) with date, BMI and change. Tapping a value edits its day or value or deletes it; "+" enters a value for another day. Undo restores what was there before, including the old day of a moved value.
- **Navigation:** Übersicht, Tagebuch, Rezepte, Bericht, Profil. **Produkte** moves into Profil (a row at the top; the products page has a back button and keeps Profil marked in the bar). Products are mostly created while entering food, so the page itself is rarely needed.

## Consequences

- No chart of the kcal history yet (only the week in Übersicht); a longer period there can come later.
- Phase 6 can expose the latest weight as an HA sensor from `measurements`.
- A smart scale (later candidate) would write through the same `PUT`.
