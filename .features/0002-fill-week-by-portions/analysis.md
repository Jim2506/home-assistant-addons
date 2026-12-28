# Analysis: „Woche füllen“ plans by portions, not one recipe per day

## Need

**Problem.** „Woche füllen“ puts one recipe on every free day and cooks each at the recipe's own servings. Since 0078 the sheet's „Portionen“ field starts empty („wie im Rezept“), so a household of 3 with recipes of 4 gets 7 × 4 = 28 portions for 21 meals. With the user's mix (5 × 4 + 2 × 3) it is 26 for 21. The surplus is bought, cooked and then either thrown away or eaten on top of a day that the plan has already filled.

**Who, how often.** The household: the fill is the weekly „plan the week in one tap“ flow (0064). Every household whose recipes yield more than one meal for them is affected, every week.

**Why „immer noch“.** 0073/0074 had the fill cook for the household (servings = household size, scaled shopping). 0078 reversed that everywhere, because „the household cooks a recipe as written“. For hand planning that is right, since the planner's „N Portionen fehlen“ chip and meal prep handle the cases. But the fill now plans a whole recipe per day and does nothing with what is left over. The surplus only shows as no warning, because there are *more* portions than needed.

**What already covers it, partly.**
- The fill sheet's „Portionen“ field (`meal_planner/app/static/js/views/planner.js:274`, `ideas.py:228`): typing 3 plans every recipe for 3, and the shopping list scales to it. That gives exactly 21, but against 0078 (the recipe is cooked scaled, not as written). The user evidently doesn't use it that way.
- Meal prep (`plan.plan_recipe`, `meal_planner/app/plan.py:94`; `household.shares`, `meal_planner/app/household.py:26`) already models „cook once, the next days eat what is left“ with `plan.leftover_of`. The fill never uses it (`ideas.fill_week`, `meal_planner/app/ideas.py:191`, only calls `insert_plan` without `leftover_of`, `ideas.py:228`).
- The household size is stored (`household.household`, `household.py:9`), but the fill doesn't read it.

**Ruled out before?** No. „Considered and dropped“ in `.docs/backlog.md:29` has nothing on it. 0078 dropped *scaling to the household* as the default, which weighs against option 2 below.

Note: the user calls it „KI Modus“. The fill uses no Claude call (`ideas.py:5`), so this costs nothing and stays offline-capable on the server.

## Where it fits

Essensplaner only, Planer tab. Nothing new on screen except text. It is the same „Woche füllen“ chip (`planner.js:132`), the same sheet (`planner.js:263`), the same undo toast (`planner.js:290`). Leftover days use what the planner already shows for meal prep: the card with the chip „Reste vom Mo.“ (`planner.js:87`), no cart chip, „· Meal Prep“ on the cook day (`planner.js:86`). „N Portionen fehlen“ (`planner.js:60`) and „Gegessen?“ work on leftover entries already. The tracker has no week filler, so there is nothing to keep in step.

Sheet, with a household of 3:

```
Woche füllen
Plant die freien Tage ab heute, jeden Tag mit einer anderen Hauptzutat.
Was ein Rezept mehr ergibt, als 3 Personen essen, kommt als Reste-Tag
in den nächsten Tagen dran.
[Aus den Sammlungen …]  [Mahlzeit]  [Portionen: wie im Rezept]
                                   [Abbrechen] [Füllen]
```

Without a household size the second sentence reads: „Ohne Haushaltsgröße (Sammlungen → ⋮ → Haushalt) plant jeder Tag ein ganzes Rezept.“

Toast: „6 Gerichte eingeplant · 1 Reste-Tag“ (with „Rückgängig“). If some days stayed empty, „· für 1 Tag passte nichts“ follows, as today.

The week from the user's case (household 3, recipes of 4, Mon–Sun free):

| Mo | Di | Mi | Do | Fr | Sa | So |
|----|----|----|----|----|----|----|
| A (4) | B (4) | C (4) | Reste: A 1 · B 1 · C 1 | D (4) | E (4) | F (4) |

That is 24 portions cooked instead of 28, and 6 cooking days instead of 7. A recipe of 6 for 3 gives a direct leftover day the next free day (A 6 → next day „Reste vom Mo.“ 3 portions), which is plain meal prep.

## Architecture

All changes are in the Essensplaner and none in shared files. There is no Claude call, no change to the link (0042) and no change to the HA sensors (`plan.plan_of_day`, `plan.py:204`, already handles leftover entries).

- **`meal_planner/app/ideas.py:191` `fill_week`.** It reads `household(c)` and keeps a **pool of leftover portions**: a list of `(cook entry id, cook day, portions)`, oldest first. It walks the free days as today (`ideas.py:213-229`):
  1. Drop pool portions whose cook day is more than `LEFTOVER_DAYS = 3` days before this day.
  2. If the pool holds at least the household size, the day becomes a **Reste-Tag**. It takes that many portions, oldest first, and makes one `insert_plan(c, day, recipe_id, n, leftover_of=cook_id, meal=meal)` per cook entry used (`plan.insert_plan`, `plan.py:65`). No recipe is picked.
  3. Otherwise it picks a recipe as today and inserts it with `servings or default_servings(...)`. `max(0, servings - persons)` goes into the pool.
  4. Without a household size (None), steps 1–2 never apply and the pool stays empty, so the behaviour is exactly today's.

  It returns the new ids (cook entries and leftover entries, cook entries first so undo works in either order), `empty`, and the number of Reste-Tage.

  Leftover entries come from the fill's own cook days only. Days already planned are skipped as today (`taken`, `ideas.py:203`), so a leftover can jump over a taken day, within the 3-day limit. The variety keys (`keys`, `ideas.py:205`) don't change for leftover days. Seasons don't apply to them.
- **`meal_planner/app/routes/plan.py:97` `fill_plan`.** The response gets `leftover_days`: `{added, ids, empty, leftover_days}`. `added` stays the number of recipes cooked. The docstring is updated.
- **`meal_planner/app/static/js/views/planner.js:263-298`.** The sheet text depends on `householdNow()`, which is already imported (`planner.js:6`). The toast names the Reste-Tage. Undo stays „delete every id“ (`planner.js:293`). Deleting a cook day first turns its leftovers into ordinary meals (`plan.delete_entry`, `plan.py:161`), and those are deleted next, since they are in `ids` too.
- Nothing else is needed:
  - **Shopping:** the fill doesn't put anything on the list. A cook day put on it buys its full servings, and leftover entries have no cart chip and aren't shopped for (`shopping.list_plan_entry`, `shopping.py:193`).
  - **Swap:** „Anderes Rezept“ on a filled cook day changes its leftover entries too (`ideas.swap`, `ideas.py:247`). A leftover entry can't be swapped (`routes/plan.py:108`).
  - **Moving:** moving a cook day after its leftovers is refused as today (`plan.py:118-121`).

### Data and upgrade

There is no new table or column and no migration. `plan.leftover_of` already exists and is in the backup. Existing plans are untouched: only new fills behave differently.

## Options considered

1. **Leftover days from the surplus (chosen).** It keeps 0078's rule that recipes are cooked as written and reuses meal prep's data model, the „Reste vom …“ chip, „Gegessen?“, the shopping list and the warnings unchanged. It also cuts cooking days, which the request names as a gain. It is the only option that actually reduces what is bought *and* cooked without changing recipes. Its limit: with recipes of 4 for 3 it reaches 24, not 21, because the last 1–3 portions of the week find no day.
2. **Scale to the household** (servings = household size for every filled entry, i.e. the sheet's „Portionen“ field prefilled with it, as in 0074). This gives exactly 21, is simple, and already works by typing 3. But it contradicts 0078 (cooking ¾ of a recipe, 0078 reversed this on the user's own feedback). It also gives no fewer cooking days. It stays available through the field, and DOCS.md says so.
3. **Prefer recipes whose servings fit the household** (a ranking penalty for surplus). With most recipes at 4 servings this changes little, and it overrides rating and variety, which the fill exists for. Dropped.
4. **Top up short days from the pool** (a recipe of 2 for 3, plus 1 leftover portion on the same day). This is more exact, but every day mixes dishes in one slot. The „fehlen“ chip already handles short recipes. Left out.

Also left out on purpose:
- Surplus from entries planned by hand before the fill: only the fill's own cook days feed the pool, so nothing the user planned changes meaning.
- Carrying the surplus into next week.
- A setting for the 3-day limit.
- A change to hand planning or to „Was kochen wir?“.

## Acceptance criteria

Setup for 1–6, unless stated otherwise: household 3 (`PUT api/household {"persons":3}`), a week starting today or later with no entries, at least 7 candidate recipes of 4 servings with different main ingredients, and `POST api/plan/fill {"start": <that Monday>}` with no servings.

- **AC-1** With recipes of 4 servings, the fill plans 6 cook entries with `servings` 4 and no `leftover_of`. The 4th free day (Thursday) holds 3 leftover entries with `servings` 1 each, whose `leftover_of` are the cook entries of Monday, Tuesday and Wednesday. The response is `{"added": 6, "leftover_days": 1, "empty": 0}` with all 9 new ids in `ids`.
- **AC-2** A recipe of 6 servings ranked first: the day after its cook day holds one leftover entry of that recipe with `servings` 3 and `leftover_of` = the cook entry. In `GET api/plan`, the cook entry's `eats` is 3.
- **AC-3** No leftover entry lies more than 3 days after its cook day. Surplus not used by then is not planned. For example, with Tuesday and Wednesday already planned (taken), the 1-portion surplus of a 4-serving Monday recipe is not planned on Friday.
- **AC-4** After a fill as in AC-1, the planner shows no „Portion fehlt“ / „Portionen fehlen“ chip on any filled day. In `GET api/plan`, the `eats` of each filled day's entries add up to at least 3, and to exactly 3 on Monday to Thursday (the cook days whose surplus has a Reste-Tag; Friday to Sunday eat a whole recipe, as the example's 24 portions show). *(Wording corrected at QA, 2026-12-28: "exactly 3 on each day" contradicted the approved example.)*
- **AC-5** Without a household size (`PUT api/household {"persons":null}`), the fill plans one recipe on every free day at the recipe's servings and creates no entry with `leftover_of`, as before; `leftover_days` is 0. With household 3 and `servings: 3` in the request, there is no leftover entry either.
- **AC-6** With `meal: "Mittag"`, leftover entries have `meal` „Mittag“. A day with an existing Mittag entry gets no leftover entry and keeps its entry unchanged.
- **AC-7** „Rückgängig“ in the toast removes every entry the fill made, cook and leftover entries alike. Afterwards `GET api/plan` for the week equals what it was before the fill.
- **AC-8** The sheet reads „Was ein Rezept mehr ergibt, als 3 Personen essen, kommt als Reste-Tag in den nächsten Tagen dran.“ with a household of 3, and „Ohne Haushaltsgröße (Sammlungen → ⋮ → Haushalt) plant jeder Tag ein ganzes Rezept.“ without one. After the fill in AC-1 the toast reads „6 Gerichte eingeplant · 1 Reste-Tag“, and Thursday's cards show the chips „Reste vom Mo.“, „Reste vom Di.“ and „Reste vom Mi.“.

## Release

- **Essensplaner:** 0.42.7 → 0.43.0 (minor: a change of behaviour). Shared files changed: no.
- **Ernährungstagebuch:** unchanged at 0.15.8.
- **Docs:**
  - A new decision record, which supersedes the fill part of 0064/0073 and is context of 0078.
  - `architecture.md`: yes (the `POST api/plan/fill` row, `.docs/architecture.md:137`, plus the planner summary).
  - `DOCS.md`: yes (Woche füllen, `meal_planner/DOCS.md:140-146`: Reste-Tage, the 3 days, and that „Portionen“ = household size cooks exactly for the household).
  - `CHANGELOG.md` entry.
  - `.tests/essensplaner/06-planner.md` scenario for the fill.
  - The `fill-week` screenshot (`meal_planner/tests/test_screenshots.py:298`) is rewritten because of the sheet text.
  - Backlog: none.
- Existing tests that keep passing:
  - `tests/test_household.py:39`: a single recipe, so nothing is left for a Reste-Tag.
  - `tests/test_ideas.py:69`: no household.
  - `tests/test_ideas.py:98`: servings 3 for household 3, assuming the household is set there.

## Risks

- **Food safety:** leftovers are at most 3 days old (AC-3). That is common fridge guidance, and an open question below.
- **Mixed Reste-Tag:** one portion each of three dishes in one slot may not suit every household. It is a question to the user, with an easy fallback (only single-dish leftover days).
- **Data loss:** none. The change only inserts entries, undo removes them, and there is no migration.
- **Performance:** the walk is O(days × pool) with at most 14 days, which is negligible. It runs in the same `tx(immediate=True)` as today.
- **Security / cost:** no new input beyond what `PlanFillIn` already validates (`models.py:166`), no Claude call, no link traffic.
- **Expectation gap:** the week reaches 24 portions, not 21, for recipes of 4. The toast and DOCS say what happens, and the „Portionen“ field remains for exact 21 (option 2).

## Open questions

1. **Cook as written with Reste-Tage (option 1), or scale every filled recipe to the household (option 2, as before 0078)?** Proposed default: option 1, because 0078 decided recipes are cooked as written. Option 2 stays available by typing the household size into „Portionen“.
2. **May a Reste-Tag mix leftovers of different dishes** (1 portion each of A, B, C for 3 people)? Proposed default: yes. Otherwise, with recipes of 4 for 3, no Reste-Tag ever comes up and nothing changes for this household.
3. **How old may leftovers be when eaten?** Proposed default: up to 3 days after the cook day.
4. **Should the fill also use surplus from meals planned by hand earlier in the week?** Proposed default: no, only the fill's own cook days.

## Recommendation

**go.** The change is small and confined to `ideas.fill_week`, the route's answer and the sheet and toast text. It needs no schema change and reuses the meal-prep model (`leftover_of`), which the planner, shopping list, swap, sensors and „Gegessen?“ already handle. It addresses the user's point (fewer portions bought and cooked, fewer cooking days) without undoing 0078. Open question 1 decides the direction. If the user prefers exact 21 over „cook as written“, the feature shrinks to prefilling the „Portionen“ field with the household size, and 0078 would have to be superseded for the fill.
