# Analysis: Year in review

## Need

A look back at the year, for fun and for a bit of orientation: what the household cooked most, what was new, how much meat and fish, how much time went into cooking; and for each person, how their year in the diary went against their goals. It is seen **once a year**, for a few weeks around the turn of the year. Two audiences:

- **Essensplaner:** the household. Its data has no person in it at all: `plan` (`meal_planner/app/schema.py:11`, columns added by migrations at `:100`, `:106`, `:116`, `:118`) and `recipes` are shared by everyone; the only per-person rows are `claude_usage` (Claude actions) and the timer events, neither of which belongs in a review. So "private per person" holds trivially: every HA user sees the same household review, as decided.
- **Ernährungstagebuch:** one person. `entries`, `profiles` and `measurements` carry `person_id` (`nutrition_tracker/app/schema.py:13`, `:24`, `:47`); every query goes through the `Person` dependency (`nutrition_tracker/app/persons.py:43`).

What exists already covers it only in pieces: "Zuletzt gekocht" (`last_cooked`, `meal_planner/app/routes/recipes.py:27`) and the suggestion ranking (`meal_planner/app/ideas.py:71`) read past plan days as cooked; the tracker's Übersicht shows a day and a week (`nutrition_tracker/app/static/js/views/overview.js:10`), the Bericht the weight over up to 3660 days (`nutrition_tracker/app/routes/body.py:44`). No view sums up a year. The backlog lists the idea under "Ideas" with the user's decisions of 2026-12-22 (private, a window at the end of the year, one review per add-on, nothing over the link); nothing in "Considered and dropped" or the decisions rules it out.

## Where it fits

> **Changed at Gate A (2026-12-23):** the entry point is a closable card at the top of the first view in both apps (Sammlungen, Übersicht), with the ⋮ "Mehr" row and the Profil row as the quiet way back after closing; no ⋮ dot. The card is a shared part in `review.js` (`reviewCard(year)`), its "closed" state a `localStorage` key with the year. See request.md; the text below is the original proposal.

**Same in both apps.** A subpage **"Jahresrückblick 2026"**, opened from a menu row that is there only during the window. The entry sits where each app keeps its "now and then" pages: the ⋮ "Mehr" sheet of Sammlungen in the Essensplaner (`meal_planner/app/static/js/views/collections.js:61`, rows `:71`–`:74`, sheet `:90`–`:105`; 0072) and the menu list of Profil in the tracker (`nutrition_tracker/app/static/js/views/profile.js:20`–`:22`). 0083 already treats these two lists as the same place (`menuRow`, `shared/app/static/js/ui.js:339`). No new tab, button or setting.

- The row is the shared `menuRow` with icon, label "Jahresrückblick 2026" and a line under it, first in the list. Essensplaner: "Meistgekocht, neue Rezepte, Kochzeit"; tracker: "Deine kcal, Lieblingsessen, Gewicht".
- Essensplaner: the ⋮ dot (0072, `collections.js:75`–`:88`) shows until the review of that year has been opened once (`localStorage` key with the year, like `duplicatesSeen`).
- The page is a subpage like KI-Nutzung (`shared/app/static/js/views/usage.js`, registered at `meal_planner/app/static/js/app.js:20` and `nutrition_tracker/app/static/js/app.js:18`): header with "Zurück", one history entry, the back gesture returns to Sammlungen or Profil (0058, `ui.js:244`).
- Built from shared parts: `.hd`, `h4` section headers, `.panel`, `.list`/`.row` with `thumb()` (`shared/app/static/js/format.js:75`), plus two new shared parts: a grid of number tiles and a ranked row ("12×"). Same order of blocks in both: number tiles, a ranked list, then the app's own blocks, then a small-print line on what counts.
- Offline (the tracker's pages otherwise work from the phone's copy): the page needs the server, so it shows the shared `offlineNotice` through the renderer, like KI-Nutzung.

Sketch (Essensplaner; tracker the same shape):

```
‹  Jahresrückblick 2026
   Stand: 23. Dezember · für den ganzen Haushalt
┌────────────┬────────────┬────────────┐
│ 412        │ 198        │ 87 Std.    │
│ Mahlzeiten │ gekocht    │ Kochzeit   │
├────────────┼────────────┼────────────┤
│ 301 / 357  │ 64         │ 23         │
│ Tage mit   │ verschied. │ davon neu  │
│ Plan       │ Rezepte    │            │
└────────────┴────────────┴────────────┘
Am häufigsten gekocht
 [img] Linsen-Dal                    9×
 [img] Ofengemüse mit Feta           7×  …(5)
Neu ausprobiert
 [img] Shakshuka                     3×  …(5)
Lieblingssammlungen     Hauptgerichte 120 · Suppen 31 · Asiatisch 22
Lieblings-Tags          vegetarisch 88 · schnell 61 · Meal Prep 12
Fleisch & Fisch
 21,4 kg in 74 Gerichten · 124 Gerichte ohne
Vergangene Tage im Plan zählen als gekocht. 9 Gerichte ohne Zeitangabe, 6 Zutaten ohne bekanntes Gewicht.
```

Tracker: tiles "Tage eingetragen", "Ø kcal pro Tag" (with "Ziel 2.000"), "Ø Eiweiß / Kohlenhydrate / Fett" (with "von … g"), "Gewicht −3,2 kg"; "Am häufigsten gegessen" (products, own recipes, Essensplaner recipes); "Aus dem Essensplaner: 143 Mahlzeiten, davon 120 mit „Gegessen?“" (only when > 0); small print "Nur du siehst diesen Rückblick. Ø über die Tage mit Einträgen, verglichen mit deinen Zielen von heute."

## Architecture

**The window** is a UI rule only. One shared function `reviewYear(now)` in a new shared file `shared/app/static/js/review.js`: 15 December to 31 December of year Y → Y (the year so far), 1 to 10 January of Y+1 → Y (the whole year), otherwise `null` (no row, no dot). The API takes the year explicitly and serves any year from 2000 to the current one, so the server needs no window and the tests need no clock; nothing secret is exposed by asking for another year (it is the same data the app shows anyway).

**"The year"** is 1 January to `min(31 December, today)` of the server (the container's `TZ`, 0058). Past days and today count as cooked, as `last_cooked` does (`routes/recipes.py:27`: `p.day<=today`); planned days after today don't count. In December the page says "Stand: <today>".

**Essensplaner** (new `meal_planner/app/review.py` service, `routes/review.py` router added to the list at `meal_planner/app/main.py:139`; 0049, 0084): `GET api/review?year=Y`, computed on request from `plan` joined with `recipes` (indexes `plan_day`, `plan_recipe_day`, `plan_leftover_of` exist, `schema.py:123`, `:145`):

| Figure | From | Notes |
|---|---|---|
| `meals` | plan entries in range | all: with recipe, without recipe (`title`, 0035), leftover days |
| `cooked` | entries with `recipe_id` and `leftover_of IS NULL` | a meal-prep cook day counts once; its leftover days (`leftover_of`, `schema.py:100`) don't count as cooked |
| `planned_days` / `days` | distinct days with an entry / days from the first planned day of the year to the end of the range | counting from the first planned day keeps a household that started in June from 150 "days without a plan" |
| `top` | cook entries grouped by recipe, max 5, by count then latest day | entries without recipe aren't in it |
| `distinct`, `new` | recipes cooked in the year; of them, those whose first cook day ever (all plan rows) lies in the year | `new` is `null` when the plan has no entry before the year (first year of use: all would be "new"); `new_top` max 5 |
| `collections`, `tags` | per cook entry, the recipe's collection plus `also_in` (0071) and its `tags` (`recipes.py:17`, `:19`), max 3 each | the recipe's current collections and tags |
| `meat_fish` | per cook entry, ingredients with `category == "Fleisch & Fisch"` (`importer.py:47`; the same category the thaw reminder uses, `plan.py:22`), grams via `products.ingredient_grams` (`meal_planner/app/products.py:29`) with the linked product and the estimate (`nutrition.known_values`, `nutrition.py:23`), × entry servings / recipe servings | `{grams, meals, without, unknown}`: `unknown` = such ingredients without amount or weight for their unit (e.g. "1 Stk." without a piece weight); `without` = cook entries with no such ingredient |
| `cooking` | per cook entry, `facts.prep_minutes + cook_minutes` (as `totalMinutes`, `format.js:65`) | not scaled by servings; `{minutes, meals, unknown}`, `unknown` = recipes without times |

`known_values()` may read the tracker's products through the existing cached product path (0042, `tracker_bridge.TrackerProducts`, `state.py:20`). That is product data, as on the recipe sheet and the week's kcal (`plan.with_kcal`), not review data; without the tracker it uses the own products. No Claude call, no cost.

**Ernährungstagebuch** (new `nutrition_tracker/app/review.py`, `routes/review.py` added to the list at `nutrition_tracker/app/main.py:83`): `GET api/review?year=Y` with `me: Person`, every query `WHERE person_id=? AND deleted=0`:

| Figure | From | Notes |
|---|---|---|
| `days_logged` | distinct `day` of the person's entries in range | |
| `average` | sums of `kcal, protein, carbs, fat` / `days_logged` | days without entries are left out, else a forgotten week drags the average down |
| `goals` | `profiles` of today (`schema.py:13`) | goals have no history; the page says "Ziele von heute" |
| `top` | entries grouped by `product_id`, `recipe_id` (migration 1, `schema.py:68`) or `planner_recipe_id` (migration 2, `:71`), max 5, with the latest copied `name` and `image` | quick entries (no product, no recipe) are left out |
| `weight` | first and last `measurements` of kind `weight` in range (`schema.py:47`) | `change` = last − first; null with fewer than two values |
| `planner` | entries with `planner_recipe_id` (from the Essensplaner: "Gegessen?", the cooking mode, its recipes in the add sheet) and of them those with `plan_id` ("Gegessen?" for a plan entry) | read from the tracker's own rows: no call to the Essensplaner, so it works without it and nothing crosses the link (0042) |

Pictures in the top list are the entries' copied `image` paths, which the diary shows already (`thumbs/p…`, `thumbs/r…` checked per person by 0082, `planner/thumbs/…` through the existing proxy; a missing one shows the placeholder).

**Frontend.** New per-app view `js/views/review.js` in each add-on (the figures differ), registered as subpage `review` with navTab `rec` / `profile`; the shared `js/review.js` exports `reviewYear()`, `reviewRow(year, note)` (the `menuRow` for the lists), `statTiles(items)` and `rankRow({thumb, title, count})`; new rules `.stat-tiles` and `.rank` in `shared/app/static/css/base.css` (theme variables only, 0019); a new icon (MDI `calendar-star`) in `shared/app/static/js/icons.js`. Then `python tools/sync_shared.py`.

**Not touched:** the link (`app/link.py`, `api/link/*`), HA sensors, Claude, offline queues (`store.js`, `shopping-store.js`).

### Data and upgrade

No new table, column or migration in either add-on; `PRAGMA user_version` stays. Nothing is stored, so nothing is added to `backup.py` of either add-on, and a restore brings the review back with the plan and diary it is computed from. The only new state is the `localStorage` "seen" key on the phone. Existing installs see the row after the update, during the window. Consequence of computing on request: a deleted recipe takes its plan entries with it (`meal_planner/app/routes/recipes.py:141`), so it drops out of the review; a recipe moved to another collection counts there.

## Options considered

1. **Computed on request, one endpoint per add-on, shared page parts, a menu row during the window** (chosen): no schema change, no background job, nothing for backups; a year of plan (a few hundred rows) or diary (a few thousand) sums in milliseconds; each add-on alone; the same look from shared parts.
2. **A snapshot stored at the turn of the year** (a `reviews` table filled on 1 January): would keep deleted recipes in the review, but needs a migration, a job that may miss the date when the add-on is stopped, backup and restore handling, and is wrong for the December preview. Not worth it.
3. **One shared review page driven by the server** (`{sections: [...]}` with German labels from the API, rendered by one shared view like `usage.js`): one file less, but moves wording and layout into two APIs and makes the figures untestable as numbers. Shared parts plus a small view per app keep the API data-only.
4. **A card on the start pages** (Sammlungen, Übersicht) instead of the menu row: more visible, but 0072 moved such hints off the Essensplaner's start page on purpose. Kept as an open question for the tracker.
5. **One combined review over the link**: ruled out by the user (0042).

Left out on purpose: comparison with the year before; sharing or exporting the review as a picture; per-person figures in the Essensplaner (there is no per-person data); "Rezepte hinzugefügt" (recipes have no creation date; ids give order, not dates); shopping statistics (the list keeps no history); a goal history (only today's goals exist); Claude cost (already on KI-Nutzung); a notification or HA sensor at the turn of the year.

## Acceptance criteria

- **AC-1** Essensplaner: `GET api/review?year=2026` (with "today" 2026-12-23) counts plan entries from 2026-01-01 to 2026-12-23 only: an entry on 2026-12-24 and one on 2025-12-31 are not counted. `meals` counts every entry (with recipe, without recipe, leftover days); `cooked` counts only entries with a recipe that are not leftover days; `planned_days` is the number of distinct days with an entry and `days` the days from the year's first planned day to 2026-12-23.
- **AC-2** Essensplaner: `top` lists at most 5 recipes by cook count (`{id, title, thumbnail, count}`), highest first, without entries without recipe. `distinct` is the number of different recipes cooked; `new` is the number of them first cooked ever in 2026, and `null` when the plan has no entry before 2026-01-01.
- **AC-3** Essensplaner: `collections` and `tags` list at most 3 names each with the number of cook entries; a recipe that is also in a second collection (`also_in`) counts in both.
- **AC-4** Essensplaner: a recipe for 4 servings with "500 g Hähnchenbrust" (category "Fleisch & Fisch") and "1 Stk. Lachs" without a known weight, planned once with 2 servings, gives `meat_fish = {grams: 250, meals: 1, without: 0, unknown: 1}`; a cooked recipe without such an ingredient adds 1 to `without`. Leftover days add nothing.
- **AC-5** Essensplaner: `cooking.minutes` is the sum of `prep_minutes + cook_minutes` over cook entries (a recipe cooked twice counts twice, leftover days not at all); cook entries of recipes without times count in `cooking.unknown`.
- **AC-6** Essensplaner: two requests with different `X-Remote-User-Id` headers get the same body. `year` after the current year answers 400 with a German detail; `year` below 2000 or not a number answers 422 with the German validation message naming "Jahr". No Claude call and no call to the tracker's `api/link/` beyond the existing product cache is made.
- **AC-7** Ernährungstagebuch: `GET api/review?year=2026` for Anna returns only Anna's live entries of 2026 up to today: `days_logged`, `average` (sums divided by the days with entries), today's `goals`, and `top` (max 5, products, own recipes and Essensplaner recipes grouped by their id, quick entries left out, deleted entries left out). The same request as `ben` contains none of Anna's entries, measurements or goals.
- **AC-8** Ernährungstagebuch: `weight` gives the first and last weight of the year and `change` (last − first, e.g. 82.0 → 78.8 gives −3.2); one or no weight gives `change: null`. `planner.entries` counts entries with `planner_recipe_id`, `planner.eaten` those of them with `plan_id`. The answer is the same with the Essensplaner absent (no link call is made).
- **AC-9** The shared `reviewYear(date)` returns 2026 for 2026-12-15 and 2026-12-31, 2026 for 2027-01-01 and 2027-01-10, and `null` for 2026-12-14 and 2027-01-11 (table-driven test). `shared/app/static/js/review.js` exists and both copies match (`tests/test_shared.py`, `tools/sync_shared.py --check`).
- **AC-10** Essensplaner UI, with the browser clock in the window: Sammlungen shows the card "Jahresrückblick 2026" at the top; tapping it opens the subpage "Jahresrückblick 2026" with the tiles and "Am häufigsten gekocht"; "Zurück" and the back gesture return to Sammlungen. The card has a close button; once closed it stays away for that year (also after a reload), and the review is still reachable as the first row of the ⋮ "Mehr" sheet. With the clock on 2026-11-30 there is neither card nor row.
- **AC-11** Ernährungstagebuch UI, with the clock in the window: the Übersicht shows the same card (the same shared part as AC-10) at the top; it opens the subpage with the same parts (`.stat-tiles`, `.rank`) as the Essensplaner, "Am häufigsten gegessen", and "Aus dem Essensplaner" only when `planner.entries > 0`; a person without entries in 2026 sees "Für 2026 ist noch nichts eingetragen."; back returns to the Übersicht. Closed, it stays away for that year and the review is reachable as the first row of Profil. Outside the window there is neither card nor row.

## Release

- One release of both, together (the shared files change, which bumps both anyway, and both reviews must look the same from the first day):
  - Essensplaner: 0.42.3 → **0.43.0** (minor); shared files changed: yes.
  - Ernährungstagebuch: 0.15.3 → **0.16.0** (minor); shared files changed: yes (`js/review.js` new, `css/base.css`, `js/icons.js`).
- Docs: decision record (next free number, 0089) linking this folder; `architecture.md` yes (both API tables, the frontend lists, the shared file list); `CLAUDE.md` shared file list (adds `js/review.js`); `DOCS.md` of both yes (a short "Jahresrückblick" section: when it shows, what counts, household vs. only you); translations no (no option); `CHANGELOG.md` of both; backlog item "Year in review" moved out of "Ideas"; `.tests/` gets manual cases for the window and privacy.
- Timing: today is 2026-12-23 and the proposed window ends 2027-01-10. Shipped later, it is harmless and first shows in December 2027.

## Risks

- **Privacy (tracker):** the one real risk is a query without `person_id`. Mitigated by the `Person` dependency, every query in the service taking `me["id"]`, and AC-7's two-person test. Nothing goes over the link (AC-8).
- **Wrong or odd numbers:** "past days count as cooked" overstates when plans weren't followed; deleted recipes drop out; goals are today's; grams leave out ingredients without weight. Mitigated by saying so in a small-print line and by `unknown` counts instead of guesses.
- **Performance on a phone:** one request, a few kB of JSON, at most 5 pictures per list, `loading="lazy"`. Server: one year of plan or diary, indexed by day; `ingredient_grams` over at most a few hundred cook entries.
- **Cost:** none (no Claude call).
- **Security:** one new integer query parameter, validated (2000 ≤ year ≤ current year); ingress-only rule unchanged (0044); output built with the escaping `html` tag (0012).
- **Data loss:** none, nothing is written.

## Open questions

1. **The window.** Proposed default: 15 December to 10 January; in December the year so far ("Stand: …"), in January the year before, whole.
2. **Tracker announcement.** The Essensplaner gets the ⋮ dot; the tracker's Profil has no dot. Proposed default: no extra announcement in the tracker (the row in Profil only, the changelog announces it). Alternative: a one-row card "Dein Jahr 2026" at the end of the Übersicht during the window.
3. **What counts as "new".** Proposed default: a recipe first cooked ever in that year (by the plan), hidden in the first year of use; not "added in that year" (no creation date exists).
4. **Meat and fish wording.** Proposed default: total in kg plus the number of meals with and without ("124 Gerichte ohne Fleisch & Fisch"), no judgement and no per-person split.
5. **Days without a plan.** Proposed default: counted from the year's first planned day, not from 1 January.

## Recommendation

**go**: the figures the backlog lists are computable from today's data without a migration, each add-on computes its own on request from its own tables, the tracker's numbers stay behind the existing `Person` boundary, and nothing crosses the link. The UI reuses the existing menu places (⋮ "Mehr", Profil), the subpage pattern of KI-Nutzung and adds two small shared parts so both reviews look the same. It costs one minor release of each add-on and no Claude calls. The only things not buildable as written in the backlog are a goal history (today's goals are used) and "new recipes added" (replaced by "first cooked this year").
