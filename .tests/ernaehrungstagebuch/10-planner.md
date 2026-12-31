# Essensplaner recipes in the tracker (Ernährungstagebuch)

**Scope:** The tracker side of the link with the Essensplaner (`app/planner.py`, `app/routes/planner.py`, decision 0042): the Essensplaner's recipes under **Rezepte** and in the add dialog ("Aus dem Essensplaner"), entering them by portions, their pictures through the tracker, error handling when the Essensplaner is down or answers oddly, and how entries recorded with „Gegessen?“ show in the tracker (diary, Übersicht, per person). The Essensplaner's own UI ("Gegessen?" button, Kochmodus) and the product move are covered by the Essensplaner/link test files; here only what the tracker shows and does.

**Preconditions / test data:**
- Real HA install with both add-ons from this repository installed and started (they find each other through the Supervisor; `hassio_api`).
- In the Essensplaner: recipe "Linsencurry" (4 servings, nutrition known from ingredients, with picture), recipe "Pizza" whose nutrition is an estimate (basis `estimate`), and one recipe without kcal (must not appear).
- Tracker persons "Anna" and "Ben" (HA users).
- 390 px viewport.

---

### NT-PLAN-001 — Connection shown in Profil
**Priority:** P2   **Type:** Integration
**Preconditions:** Both add-ons running.
**Steps:**
1. Open **Profil** in the tracker.
2. Stop the Essensplaner add-on, reload the tracker, open **Profil**.
**Expected:**
- Step 1: "Verbunden mit dem Essensplaner: seine Rezepte stehen unter Rezepte, „Gegessen?“ im Planer trägt hier ein, und er nutzt diese Produkte."
- Step 2: the line is gone; no error toast.
**Automated:** none (manual only)

### NT-PLAN-002 — Essensplaner recipes under Rezepte
**Priority:** P1   **Type:** Functional
**Preconditions:** Both running.
**Steps:**
1. Open **Rezepte**.
**Expected:**
- Section "Aus dem Essensplaner" with the hint "Nährwerte pro Portion, wie der Essensplaner sie aus den Zutaten berechnet. Ändern lassen sie sich nur dort."
- "Linsencurry" and "Pizza" listed with kcal per portion and picture; the recipe without kcal is not listed.
- No edit or share actions for them.
**Automated:** partial: `nutrition_tracker/tests/test_planner.py::test_planner_recipes_with_values_per_portion`

### NT-PLAN-003 — Search finds Essensplaner recipes
**Priority:** P2   **Type:** Functional
**Preconditions:** Both running.
**Steps:**
1. **Rezepte** → "Rezepte durchsuchen …" → "linsen".
2. Add dialog (Tagebuch → **+**) → search "curry".
3. `GET api/planner/recipes?q=linsen curry`.
**Expected:**
- 1 and 2 show "Linsencurry" under "Aus dem Essensplaner" (note "… kcal / Portion · aus dem Essensplaner" in the add dialog).
- 3 returns only recipes containing every word (case-insensitive).
- A search matching nothing shows "Kein Rezept gefunden." in Rezepte.
**Automated:** none (manual only)

### NT-PLAN-004 — Enter an Essensplaner recipe by portions
**Priority:** P1   **Type:** Functional
**Preconditions:** Both running; goals set.
**Steps:**
1. Tagebuch → **Mittag eintragen** → **Linsencurry**.
2. Check the units offered; enter 1,5 portions → **Eintragen**.
3. Open **Übersicht**.
**Expected:**
- Amount form says "<kcal> kcal pro Portion · aus dem Essensplaner"; only the portion unit is offered (no g/ml).
- The entry shows 1,5 portions with kcal = 1,5 × per-portion kcal; it counts in the diary sums and in Übersicht.
- For "Pizza" the note ends with "(geschätzt)".
**Automated:** `nutrition_tracker/tests/test_planner.py::test_an_essensplaner_recipe_is_entered_by_portions`, `nutrition_tracker/tests/test_ui.py::test_essensplaner_recipes_are_entered_by_portions`

### NT-PLAN-005 — Grams are refused for an Essensplaner recipe
**Priority:** P3   **Type:** Negative
**Preconditions:** Anna's session.
**Steps:**
1. `PUT api/entries/<new id>` with `planner_recipe_id` of Linsencurry, `unit` "g", amount 300.
**Expected:**
- 400 "Für „Linsencurry“ ist kein Gewicht bekannt. Bitte in Portionen eintragen."
**Automated:** `nutrition_tracker/tests/test_planner.py::test_an_essensplaner_recipe_only_by_portions`

### NT-PLAN-006 — Existing entries keep their values
**Priority:** P2   **Type:** Regression
**Preconditions:** Linsencurry entered yesterday (1 portion, e.g. 520 kcal).
**Steps:**
1. In the Essensplaner change an ingredient so the portion has 600 kcal.
2. Look at yesterday in the tracker; change that entry's amount to 2 portions.
3. Stop the Essensplaner and change the amount again.
**Expected:**
- Yesterday still shows 520 kcal; after step 2: 1.040 kcal (the copied basis is scaled, not refreshed).
- Step 3 works without the Essensplaner (an unchanged source doesn't ask it).
**Automated:** none (manual only)

### NT-PLAN-007 — Recipe pictures come through the tracker
**Priority:** P3   **Type:** Functional
**Preconditions:** Linsencurry has a picture.
**Steps:**
1. Open Rezepte and the network tab.
2. `GET planner/thumbs/does-not-exist.jpg` (relative to the tracker's ingress URL).
**Expected:**
- Images load from the tracker's relative path `planner/thumbs/<name>` (the browser never calls the Essensplaner directly), as JPEG with `Cache-Control: no-cache`.
- Step 2: 404 "Bild nicht gefunden".
**Automated:** `nutrition_tracker/tests/test_planner.py::test_the_planners_pictures_come_through_the_tracker`

### NT-PLAN-008 — Essensplaner not installed or stopped
**Priority:** P2   **Type:** Negative
**Preconditions:** Only the tracker running (or the Essensplaner stopped).
**Steps:**
1. Open **Rezepte** and the add dialog's Rezepte tab.
2. `GET api/planner/recipes/1`.
**Expected:**
- No "Aus dem Essensplaner" section, no error; own recipes work as usual.
- Step 2: 502 "Der Essensplaner ist gerade nicht erreichbar."
- If it was cached before, the list falls back to the phone's copy.
**Automated:** `nutrition_tracker/tests/test_planner.py::test_without_the_essensplaner_there_are_no_planner_recipes`, `nutrition_tracker/tests/test_planner.py::test_an_essensplaner_recipe_without_the_essensplaner`

### NT-PLAN-009 — Odd answers from the Essensplaner
**Priority:** P3   **Type:** Negative
**Preconditions:** Test setup able to fake the Essensplaner's answers (pytest `planner` fixture or a proxy).
**Steps:**
1. Make `api/link/recipes` answer a non-list, entries without id/title, an HTML error page; make a single recipe answer without title.
**Expected:**
- Broken items are skipped; a non-list gives an empty list.
- A non-JSON answer: 502 "Der Essensplaner hat unerwartet geantwortet."; an unusable recipe: 502 "Der Essensplaner hat ein unbrauchbares Rezept geschickt."; an error without detail: "Der Essensplaner hat die Anfrage abgelehnt."
**Automated:** `nutrition_tracker/tests/test_planner.py::test_odd_answers_of_the_essensplaner_are_german_errors`, `nutrition_tracker/tests/test_planner.py::test_broken_essensplaner_recipes`, `nutrition_tracker/tests/test_planner.py::test_a_recipe_list_that_is_no_list`

### NT-PLAN-010 — „Gegessen?“ lands in the tapping person's diary
**Priority:** P1   **Type:** Integration
**Preconditions:** A plan entry "Linsencurry" today, Mittag, in the Essensplaner. Anna and Ben both use the tracker.
**Steps:**
1. Logged in as Anna, tap „Gegessen?“ in the Essensplaner's planner.
2. Open the tracker as Anna, then as Ben.
**Expected:**
- Anna: one entry "Linsencurry", 1 Portion, in **Mittag** (from the plan's meal), at the current time; counted in Übersicht and the week strip.
- Ben: no entry.
- For a plan entry on another day: time 12:30 for Mittag (08:00 Frühstück, 19:00 Abend; evening when the meal is unknown); if that time isn't in the meal by the person's slot times, half an hour after the meal's start (the start itself if the meal is shorter), e.g. Mittag 13:30 with „Mittag ab“ 13:00.
**Automated:** `nutrition_tracker/tests/test_planner.py::test_gegessen_records_a_portion_for_the_person`, `nutrition_tracker/tests/test_planner.py::test_gegessen_on_another_day_uses_the_meal_or_the_evening`, `nutrition_tracker/tests/test_planner.py::test_gegessen_on_another_day_gets_a_time_inside_the_meal`

### NT-PLAN-011 — „Gegessen?“ twice, and copying the recorded meal
**Priority:** P2   **Type:** Edge case
**Preconditions:** Plan entry recorded as eaten by Anna.
**Steps:**
1. Double-tap „Gegessen?“ quickly (or retry).
2. In the tracker, copy that day's Mittag to tomorrow.
**Expected:**
- One entry only (the second call returns the first).
- The copy is an ordinary entry that is not linked to the plan entry, so the plan doesn't count it as recorded twice.
**Automated:** `nutrition_tracker/tests/test_planner.py::test_a_recorded_meal_copied_in_the_diary_is_not_recorded_twice`

### NT-PLAN-012 — Essensplaner recipe in „Kürzlich eingetragen“
**Priority:** P3   **Type:** Functional
**Preconditions:** Anna entered Linsencurry at Mittag before.
**Steps:**
1. Tagebuch → **Mittag eintragen** with empty search.
2. Tap **+** next to Linsencurry.
**Expected:**
- Linsencurry is listed under "Kürzlich eingetragen" with its last amount; **+** enters it again at once with the same portions.
**Automated:** `nutrition_tracker/tests/test_planner.py::test_an_essensplaner_recipe_is_in_kuerzlich_eingetragen`

### NT-PLAN-013 — Link endpoints refuse the browser
**Priority:** P1   **Type:** Security
**Preconditions:** Inside HA.
**Steps:**
1. From the browser (ingress session) call `POST api/link/eaten` and `GET api/link/eaten?plans=1`.
**Expected:**
- 403 "Nur der Essensplaner darf das." (only the Essensplaner's internal address is admitted).
**Automated:** `nutrition_tracker/tests/test_planner.py::test_link_calls_are_refused_from_anyone_but_the_essensplaner`
