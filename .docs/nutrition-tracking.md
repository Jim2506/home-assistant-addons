# Nutrition tracking: target picture

What the Essensplaner should do for calories and macronutrients when everything is built. It replaces FDDB for the household and connects products, recipes, the planner and a food diary. It is built in phases (below); each phase gets its own decision record. Open points are listed at the end; settle them before the phase that needs them.

Decided with the household (2026-12-19):

- One add-on: products, recipes, planner and diary share one database and UI.
- Two people with their own HA user accounts, both on Android, with remote access via Nabu Casa (HTTPS).
- No import of the FDDB history (its own recipes can't be exported); a fresh start.
- Products first (phase 1), the diary after this picture is agreed.

## Concepts

| Concept | What it is |
|---|---|
| **Product** (Produkt) | Something bought: EAN (optional), name, brand, picture, package size, nutrition per 100 g, optional portion sizes ("1 Scheibe = 25 g") and weight per piece. Shared by the household. |
| **Ingredient** (Zutat) | A name in recipes ("Frischkäse"). Linked to at most one product as the household default ("we use Philadelphia Light"). Unlinked ingredients use generic estimated values. |
| **Recipe** (Rezept) | As today. Nutrition per serving is calculated from its ingredients (amount → grams × values per 100 g of the linked product or the estimate), never guessed as a whole dish once ingredient data exists. Also replaces FDDB's custom recipes. |
| **Person** (Person) | An HA user who opened the app. Identified by the headers HA's ingress sets (`X-Remote-User-Id`, `X-Remote-User-Display-Name`). Has goals and a diary. |
| **Diary entry** (Tagebucheintrag) | Per person and day, in a meal slot (Frühstück, Mittag, Abend, Snacks): a recipe portion, a product amount (grams or a portion size), or a quick entry (name + kcal, optional macros). |
| **Goals** (Ziele) | Per person: kcal, Eiweiß, Kohlenhydrate, Fett per day. |

Nutrients: kcal, Fett, davon gesättigte Fettsäuren, Kohlenhydrate, davon Zucker, Ballaststoffe, Eiweiß, Salz (the EU nutrition table). Products store all of them per 100 g. Estimates and goals use kcal and the three macros.

## Products (phase 1)

- **Scan** in the app ("Produkt scannen"):
  - live with the camera where the browser allows it (BarcodeDetector API, Android);
  - otherwise from a photo of the barcode (read in the browser, or by Claude if the browser can't);
  - or by typing the number.
  - EAN check digits are verified.
- **Lookup**: own products first, then Open Food Facts (free, open database, good coverage of German supermarket products): name, brand, package size, picture, nutrition per 100 g. Stored locally; no repeated lookups.
- **Not found**: photograph the nutrition table and the front. Claude reads name, brand, package size and the values per 100 g; the front photo becomes the picture. Everything editable before saving.
- **Product page** (from Sammlungen, next to "Zutaten und Vorrat"): own products with picture and kcal, search, edit, delete, and the ingredients each one is linked to.
- **Link to ingredients**:
  - From a recipe: tap an ingredient → scan, pick one of the own products, or remove the link.
  - After scanning: "Für welche Zutat?" with suggestions that match the product name.
  - The link applies to every recipe with that ingredient.
- **Recipe nutrition** from ingredients:
  - grams from g/kg/ml/l (ml ≈ g), EL/TL (weights per spoon), Stk./Dose/Packung (product's piece or package weight, else an estimate), Prise ≈ 0.5 g; ingredients without an amount count as nothing.
  - The recipe shows how it was calculated: "4 von 6 Zutaten mit eigenen Produkten, 2 geschätzt".
- **Generic estimates** per ingredient name (values per 100 g, grams per piece/bunch/can), asked from Claude once per name and reused by every recipe. Fetched on import for new names and by "Zeiten und Nährwerte ermitteln".

## Diary (phase 2)

- **Tagebuch** tab, per person (the HA user), a day at a time, with meal slots Frühstück, Mittag, Abend, Snacks.
- **Adding**:
  - **From the plan:** today's planned meals offered as "Gegessen?" with one tap (1 portion, adjustable), for one person or both ("Für beide eintragen").
  - **Products:** scan or search own products, then amount in grams or a portion size; recently and frequently used products first.
  - **Recipes:** search, then portions (or grams of the cooked dish, if the recipe's total weight is known).
  - **Quick entry:** name and kcal, optional macros.
  - Copy a meal or a whole day from yesterday; favourites (e.g. the usual breakfast).
- **Day overview**: kcal and the three macros against the goals (eaten / remaining), per meal slot; week view with daily totals and averages.
- **Goals** per person in a settings page.
- Edit and delete entries; entries keep their values even if a product or recipe changes later (values are copied into the entry when it is created).

## Home Assistant (phase 3)

- Sensors per person: kcal today, remaining, Eiweiß/Kohlenhydrate/Fett today (`sensor.essensplaner_<person>_kcal` …), for dashboards and automations.
- Optional: weight entries per person (or reading an existing HA weight sensor) for a trend in the week view.
- Blueprint: evening reminder when little was entered today.

## Also connected

- Shopping list: a linked product appears under the ingredient ("Philadelphia Light"), so the right one is bought.
- Planner: day total of the planned meals per serving ("ca. 1.850 kcal geplant").
- Backup file: products (with pictures), links, estimates; diary entries and goals once they exist.

## Phases

1. **Products and calculated recipe nutrition** (0.24.0): products table, scanning, Open Food Facts, photo reading, product page, ingredient links, per-ingredient estimates, recipe nutrition from ingredients.
2. **Diary**: persons from HA users, goals, diary entries, day and week overview, entries from the plan.
3. **Home Assistant and extras**: per-person sensors, weight, blueprints, shopping list and planner tie-ins.

## Open points

- **Camera in the Companion app.** Live scanning needs camera access inside HA's ingress frame. The photo fallback always works; check live scanning on the phones in phase 1.
- **Can each of you see the other's diary?** Household app, so probably yes, with a switch between persons; decide before phase 2.
- **Product search online.** Search Open Food Facts by name for products without a barcode at hand (useful in the diary)? Phase 2.
- **Contributing missing products back to Open Food Facts.** Needs an account; not planned.
- **Per-recipe product override.** E.g. one recipe uses normal Frischkäse while the household default is light. Phase 2 if needed.
- **Offline diary entries.** The shopping list works offline; does the diary need to (entering lunch without signal)?
