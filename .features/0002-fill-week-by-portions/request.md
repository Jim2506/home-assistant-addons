# 0002: „Woche füllen“ plans by portions, not one recipe per day

- **Status:** done
- **Kind:** improvement
- **Requested:** 2026-12-28
- **Branch:** feature/0002-fill-week-by-portions
- **Base commit:** 99ff296
- **QA commit:** f6209da
- **Decision record:** [0093](../../.docs/decisions/0093-fill-week-leftover-days.md)

## Request

From user feedback on 2026-12-28 at commit `5d430ac` (Essensplaner 0.42.6, Ernährungstagebuch 0.15.7).

> The AI mode still isn't good: the week gets filled completely with meals, but that's no use when 5 dishes with 4 portions + 2 with 3 portions are planned: that's 26 portions in total, while 3 people can eat at most 21.

German original: „ki Modus immer noch nicht gut: Woche wird voll mit essen geplant, das bringt aber nichts, wenn 5x Gerichte mit 4 Portionen + 2x 3 Portionen geplant werden, sind insgesamt 26 Portionen, wobei 3 Personen maximal 21 Portionen essen können“

("immer noch": the servings of the fill were already changed once, in 0078.)

**What the app does today.** `ideas.fill_week` (`meal_planner/app/ideas.py:191`) puts one recipe on every free day from today on, at the servings given in the sheet or else the recipe's own (`household.default_servings`, `household.py:21`; decision 0078). It never looks at the household size (`household.household`, the „Haushalt“ row in the ⋮ menu of Sammlungen, 0074), and it never counts the portions left over from a day. Those leftovers exist only for meal prep (`plan.leftover_of`, `household.shares`, 0078), which the fill doesn't use. So with 3 people and recipes of 4 portions every day leaves one portion, and a week has 26 portions for 21 meals. The sheet is in `meal_planner/app/static/js/views/planner.js:260` (`fillWeek`), the route in `routes/plan.py:97`.

**Who gains:** households whose recipes yield more than they eat at one meal: less food bought and cooked that nobody eats, and fewer cooking days.

**Related:** decisions 0064 (planning and cooking, suggestions), 0073 (fill choices: collections, slot), 0074 (household size), 0078 (recipe servings, meal prep and its shares, seasons). Directions the analysis could weigh, not decided: plan leftover days from the surplus (meal prep links, so the shopping list and „Gegessen?“ stay right), scale the servings down to the household, or prefer recipes whose servings fit the household; what to do without a household size.

## Decisions by the user

2026-12-28, all as the analysis proposed, criteria AC-1 to AC-8 unchanged:

1. Recipes are cooked as written; the fill turns their surplus into Reste-Tage (no scaling to the household, 0078 stays).
2. One Reste-Tag may combine leftovers of different dishes.
3. Leftovers are planned at most 3 days after their cook day.
4. Only the fill's own cook days count; surplus of entries planned by hand does not.

## Log

- 2026-12-28: proposed from user feedback.
- 2026-12-28: branch created from main at 99ff296, analysis started.
- 2026-12-28: analysed (feature-analyst); recommendation: go, Reste-Tage from the fill's surplus.
- 2026-12-28: approved by the user with the proposed defaults.
- 2026-12-28: tests written (feature-qa); AC-4 wording corrected to match the approved example (Friday to Sunday eat a whole recipe).
- 2026-12-28: tests approved by the user; implementing.
- 2026-12-28: implemented (Essensplaner 0.43.0, decision 0093); verifying.
- 2026-12-28: verified (feature-verifier): all criteria met. Bugs filed along the way: BUG-068, BUG-069 (flaky UI tests).
