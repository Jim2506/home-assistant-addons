# Nutrition tracking: target picture

What the household wants for calories, macronutrients and body measurements once everything is built. It replaces FDDB for the household and is meant to be installed by other households from this public repository as well. It is built in phases (below); each phase gets its own decision record. Open points are listed at the end.

## Agreed with the household

First round 2026-12-19, revised 2026-12-20 after looking at the FDDB app the household uses:

- **A separate add-on**, "Ernährungstagebuch", in this repository ([0037](decisions/0037-nutrition-tracker-add-on.md)). It has its own sidebar entry, version and database. It must work **without the Essensplaner**; with it, the two are connected.
- **The tracker owns the products** (option A): scanning, Open Food Facts, photo reading. When both add-ons are installed, the Essensplaner uses the tracker's products for ingredient links and recipe nutrition. Its own products (0.24.0) move over once. Without the tracker, the Essensplaner keeps its product page as it is; while it is only stopped, products can be looked at but not changed ([0105](decisions/0105-products-need-the-tracker-after-the-move.md)).
- **Per HA user, private:** everyone sees only their own diary, goals and measurements. Products are shared within the installation.
- **Own recipes are private by default** and can be shared with other persons of the same installation (never beyond this Home Assistant).
- **Offline:** entering food works without connection, with the data already on the phone; it syncs when the connection is back.
- **Fully German** UI.
- **Not now:** activities and burned kcal, water tracking, AI meal entry ("✨"), smart scale. They can come later, so they shouldn't be designed out.
- **Generic foods** without a barcode ("Kartoffeln, gegart") may use values estimated by Claude, marked as such.
- No import of the FDDB history; a fresh start.
- FDDB serves as a reference for features and workflow; the look stays our own (Home Assistant theme, [0019](decisions/0019-visual-system.md)).

## Concepts

| Concept | What it is |
|---|---|
| **Person** | An HA user who opened the tracker, identified by the user headers of HA's ingress (verified in HA, also through Nabu Casa). Has a profile, goals, a diary, favourites and measurements. Private. |
| **Profile** | Per person: height (for BMI), start weight and target weight, the times of the meal slots. |
| **Goals** | Per person: kcal, Fett, Kohlenhydrate, Eiweiß per day. The week goal is 7 × the day goal. Entered by hand; an optional suggestion can come from height, weight, age and activity. |
| **Product** | Something bought or eaten: EAN (optional), name, brand, picture, package size, values per 100 g (EU nutrition table: kcal, Fett, gesättigte Fettsäuren, Kohlenhydrate, Zucker, Ballaststoffe, Eiweiß, Salz), portion sizes ("1 Scheibe = 25 g", "Stück = 34 g"). Shared within the installation. Source: Open Food Facts, photos, typed, or a generic food estimated by Claude (marked). |
| **Own recipe** ("Meine Rezepte") | Products with amounts, number of portions or total weight. E.g. "Milch mit Proteinpulver" (one portion) or a casserole (5 portions). Belongs to the person who created it and is private by default; see "Sharing own recipes". |
| **Diary entry** | Per person: day, time, slot, and what was eaten: a product amount (grams, ml or a portion size), portions of an own recipe or an Essensplaner recipe, or a quick entry (name + kcal, optional macros). The values are copied into the entry when it is created, so later changes to a product don't rewrite history. |
| **Meal slot** | Frühstück, Mittag, Abend, the words of the Essensplaner's meals since decision 0083 (FDDB's default boundaries 00–11, 11–15, 15–24), configurable per person. An entry falls into a slot by its time; the time defaults to now. |
| **Measurement** | Per person and day: Gewicht, Hüfte, Taille. |

## Screens

Bottom navigation of the tracker: **Übersicht**, **Tagebuch**, **Rezepte**, **Bericht**, **Profil**. **Produkte** is reached from Profil (0040).

- **Week strip** (top of Übersicht and Tagebuch): Monday to Sunday with a ring per day showing how much of the kcal goal is reached, marked when over. Tap: that day. Calendar button for other weeks.
- **Übersicht** ("Dein Tag", "Deine Woche"):
  - day: eaten, remaining and goal with a gauge; bars for Fett, KH and Eiweiß against their goals; split of the macros in kcal and in grams, with sugar;
  - week: bars per day against the goal, table per day (eaten / goal, difference, %), remaining kcal, average per day, % reached.
- **Tagebuch** (a day):
  - delta card: what is left or over per nutrient (kcal, Fett, KH, Eiweiß);
  - slots with their sum (kcal and macros) and entries (picture, name, amount, macros, kcal, time);
  - "Mahlzeit eintragen" per slot and a floating "+";
  - tap an entry: change amount, time or slot, or delete;
  - edit mode: select several entries, then move them to another day or slot, copy them, or delete them (with undo);
  - copy a slot or a whole day from another day.
- **Eintragen** (add dialog), tabs:
  - **Suche**: one search over own products, generic foods and Open Food Facts (by name); barcode button; below the field "Kürzlich eingetragen" (recent first, per slot: at breakfast the usual breakfast items), then "Kürzlich eingetragen · andere Mahlzeiten" (what was entered at the other meals; 0095) and "Zuletzt gesucht".
  - **Favoriten**: own favourites, searchable.
  - **Meine Rezepte**: own recipes with kcal per portion, and, if installed, the Essensplaner's recipes ("aus dem Essensplaner").
  - After choosing: amount with unit or portion size, live kcal/macros, slot and time, "Eintragen". "+" on a recent item adds it again with the same amount.
- **Bericht** ("Diätbericht"):
  - tabs Gewicht, Hüfte, Taille, each with a chart over a chosen period (1 month … 1 year);
  - weight card: current weight, change since start, progress bar from start to target, quick +/− 0,1 kg entry;
  - list of entries with date, BMI, value and change.
- **Profil**: goals, height, start and target weight, slot times, and the link to the Essensplaner (status).
- **Produkte** (from Profil): own products with search, edit and delete, and "Produkt scannen" (as in the Essensplaner since 0.24.0: live camera, photo of the barcode, typed number; Open Food Facts; photos of front and nutrition table read by Claude).

## Sharing own recipes

- A new recipe is visible only to its creator.
- "Teilen" in the recipe: with chosen persons of this installation, or with everyone ("Alle in diesem Home Assistant"). Persons are the HA users who have opened the tracker at least once. Sharing is undone the same way.
- Shared recipes appear in the others' "Meine Rezepte" with "von <Name>". They can enter them in their diary and add them to their favourites; only the creator can change or delete them. "Als eigenes Rezept kopieren" makes a private copy to change.
- Diary entries copy the values, so a later change, unsharing or deleting doesn't change anyone's history.
- Nothing leaves the installation: no links, no export to other Home Assistants. The backup contains all recipes with owner and sharing. (Later each person got a backup file of their own data, [0065](decisions/0065-complete-backups.md).)

## Offline

Like the Essensplaner's shopping list ([0010](decisions/0010-offline-shopping-list.md)):

- The phone keeps a copy of the person's recent days, goals, favourites, recent items, own and shared recipes and the products used so far.
- Entries created, changed or deleted offline are queued with IDs made on the phone, and sent when the connection is back. Sending them twice changes nothing.
- Offline, search covers the products and recipes on the phone. A barcode of a product not on the phone is kept as "Unbekanntes Produkt (EAN …)" with its amount, and completed online later.

## With the Essensplaner

When both add-ons are installed, they find each other through the Supervisor and talk over the internal network ([0042](decisions/0042-tracker-essensplaner-link.md)):

- **Gegessen?** in the Essensplaner's planner (and the cooking mode) records a portion of the planned recipe in the tracker, for the person tapping it. Entries without recipe ([0035](decisions/0035-plan-entries-without-recipe.md)) can be recorded as a quick entry.
- **Meine Rezepte** in the tracker lists the Essensplaner's recipes with their calculated nutrition per portion.
- **Products:** the Essensplaner's ingredient links and recipe nutrition use the tracker's products. The products from Essensplaner 0.24.0 move to the tracker once, with their links.
- The planner's day total ("ca. 1.850 kcal") and the linked product under an item on the shopping list ([0066](decisions/0066-day-kcal-and-list-products.md)).

## Home Assistant

- Per person, opt-in in Profil: kcal today, remaining, Eiweiß/KH/Fett today, last weight as sensors, for dashboards and automations ([0043](decisions/0043-tracker-ha-sensors.md)).
- Blueprint: evening reminder when little was entered today.

## Phases

1. **Foundation and diary** (done in 0.1.0, [0038](decisions/0038-tracker-foundation-and-diary.md)): add-on skeleton, persons from HA users, profile and goals, products (scanning, Open Food Facts incl. name search, photos, generic foods), Tagebuch with slots and times, add dialog (Suche, Kürzlich, Favoriten), edit, move, copy, delete. IDs made on the phone from the start, so phase 4 needs no data changes.
2. **Overview and week** (done in 0.2.0, [0039](decisions/0039-tracker-overview-and-own-recipes.md)): week strip with rings, Übersicht (day and week), delta card, own recipes ("Meine Rezepte") with sharing.
3. **Body** (done in 0.3.0, [0040](decisions/0040-tracker-body-and-report.md)): Gewicht, Hüfte, Taille, Bericht with charts, BMI, target progress.
4. **Offline** (done in 0.4.0, [0041](decisions/0041-tracker-offline.md)): copy on the phone, queue and sync.
5. **Essensplaner link** (done in 0.5.0 / Essensplaner 0.26.0, [0042](decisions/0042-tracker-essensplaner-link.md)): discovery, "Gegessen?", recipes in the tracker, products moved and used by the Essensplaner.
6. **Home Assistant** (done in 0.6.0, [0043](decisions/0043-tracker-ha-sensors.md)): sensors per person (opt-in), reminder blueprint.

The Essensplaner's products phase (0.24.0, [0034](decisions/0034-products-and-ingredient-nutrition.md)) is done; its code is the starting point for the tracker's products.

## Open points

- **Who can see whom:** the app shows each person only their own data. An HA administrator can still read the database or a backup; mention this in the documentation.
- **Person identification:** built on the ingress user headers ([0038](decisions/0038-tracker-foundation-and-diary.md)); verified in HA, also through Nabu Casa. Both add-ons set `panel_admin: false` (since 0.1.1 / 0.25.1), so non-admin users see the panels too.
- **Add-on discovery and calls between add-ons** through the Supervisor: `hassio_api` with the default role is enough (0042); to be confirmed in a real installation.
- **Generic foods:** estimated on request and saved as products marked "geschätzt" (0038). Open: whether to offer common foods (Kartoffeln, Reis, Ei …) up front.
- **Per-recipe product override** in the Essensplaner (one recipe uses normal Frischkäse, the household default is light): not built in phase 5; later if needed.
- **Later candidates:** activities and burned kcal (Garmin or Health Connect via the Companion app), water, AI meal entry, smart scale.
- **Contributing products back to Open Food Facts:** needs an account; not planned.
