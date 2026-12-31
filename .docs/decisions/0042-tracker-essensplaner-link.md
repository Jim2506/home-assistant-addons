# 0042: Tracker phase 5: link with the Essensplaner

- **Status:** accepted; that the products are moved only once, also after a reinstallation, superseded by [0105](0105-products-need-the-tracker-after-the-move.md)
- **Date:** 2026-12-20
- **Context of:** [0034](0034-products-and-ingredient-nutrition.md) (the Essensplaner's products), [0037](0037-nutrition-tracker-add-on.md) (option A: the tracker owns the products), phase 5 of [nutrition-tracking.md](../nutrition-tracking.md)

## Context

- When both add-ons are installed, they should work together: "Gegessen?" in the planner records a portion in the diary, the tracker lists the Essensplaner's recipes, and the Essensplaner uses the tracker's products. Each add-on must keep working alone.
- They run in separate containers. The browser reaches each one only through HA's ingress, under its own path, so a page of one add-on can't call the other. The calls have to go from add-on to add-on.
- The diary is private per HA user (0038). The Essensplaner knows the user from the same ingress headers, so it can say for whom it records a meal.

## Decision

**Finding each other (`app/link.py`, the same file in both add-ons):**

- Both set `hassio_api: true`. With the default role, the Supervisor lets an add-on read `/addons/self/info` and `/addons/<slug>/info` of any add-on (checked in the Supervisor source: the default role allows `/.+/info`; `/addons/self/...` is always allowed). The list `/addons` is not allowed.
- Add-ons of one repository share the slug prefix (the repository's hash, or `local_`). Each reads its own slug, swaps the suffix (`meal_planner` ↔ `nutrition_tracker`) and asks for the other's info. If it is installed and `started`, calls go to `http://<ip_address>:<ingress_port>` on HA's internal network. The answer is kept for 60 s (30 s if not found). A failed call asks again next time.
- Outside HA, `NUTRITION_TRACKER_URL` / `MEAL_PLANNER_URL` give the other's URL (local development).

**Calls only from the other add-on:**

- Each add-on serves the other under `api/link/...`. A middleware answers 403 unless the caller's IP is the other add-on's `ip_address`. If the IP doesn't match, the Supervisor is asked again once, since the IP changes when the other restarts. Ingress requests come from the Supervisor's IP, so the browser can't use `api/link/...`.
- The Essensplaner forwards the HA user headers (`X-Remote-User-Id`, `-Name`, `-Display-Name`) of the request it is serving. The tracker resolves the person from them as usual.

**"Gegessen?" (Essensplaner → tracker):**

- With the tracker running, each planned meal up to today shows the chip **Gegessen?** in the planner. Tapping it records **one portion** for the tapping person (`POST api/tracker/eaten {plan_id}` → tracker `POST api/link/eaten`). The chip then shows **Gegessen**, and tapping again takes the entry out (both with undo). The cooking mode has **Gegessen** at its last step, for today without a plan entry.
- The Essensplaner sends the recipe's nutrition per serving as it shows it (0034). For an entry without recipe (0035) or a recipe without kcal, the app asks for the kcal of a portion first.
- In the diary it is an entry with `planner_recipe_id` and `plan_id` (tracker migration 2). Its basis is per portion: the "100 g" of the basis are one portion (`per_portion`), so the diary scales it like any product, but shows no grams, since the weight of a portion isn't known. Slot: from the plan's meal (Frühstück/Mittag/Abend); otherwise by the time today, or Abends on other days. Time: now today; otherwise 08:00, 12:30 or 19:00.
- Recording a plan entry twice for the same person gives the same entry. The planner asks `api/link/eaten?plans=…` which of the shown plan entries the person recorded. A copy made in the diary is not linked to the plan entry.

**Essensplaner recipes in the tracker (tracker → Essensplaner):**

- `GET api/link/recipes` of the Essensplaner lists the recipes whose kcal per serving are known, with their nutrition. The tracker shows them in Rezepte and in the add dialog (Rezepte tab and search) as **Aus dem Essensplaner**, read-only. They are entered by portions (only the unit "Portion"). Values from the model's whole-dish guess are marked "geschätzt".
- The list is cached on the phone like the own recipes (0041). The values are fetched from the Essensplaner when an entry is made, and copied into the entry as usual.
- Pictures go through the tracker (`planner/thumbs/...`), and the tracker's product pictures through the Essensplaner (`tracker/thumbs/...`).

**Products (option A of 0037):**

- The first time the Essensplaner finds the tracker, it moves its own products there (`POST api/link/products/import`, in batches of 20, with pictures). A product with the same EAN, or without EAN the same name and brand, is already there and is used as it is. Its ingredient links go along into the new table `tracker_products` (ingredient name → tracker product id). The day of the move is stored (`settings.products_moved`). A failed move is tried again after 10 minutes.
- From then on, the Essensplaner's product endpoints pass on to the tracker's `api/link/products...` (list, lookup, create, change, delete). The links are written to `tracker_products`, and recipe nutrition uses the tracker's products (cached for 30 s). Reading package and barcode photos stays in the Essensplaner, which has the API key. The Produkte page says that the products live in the Ernährungstagebuch.
- The own `products` and `ingredient_products` stay as they were. While the tracker is not installed or not started, the Essensplaner uses them again ("keeps its product page as it is").

## Consequences

- Nothing changes for an installation with one of the two add-ons. `hassio_api` lets both add-ons read add-on infos of the installation; HA shows that permission on the add-on page.
- Deleting a product in the Essensplaner deletes it for everyone in the tracker; diary entries keep their values (0038).
- After the move, the Essensplaner's backup file contains its own products as they were before the move, not the tracker's. The tracker's products are in HA's backup of the tracker.
- If the tracker is reinstalled empty after the move, the Essensplaner's links point to products that no longer exist and are ignored. The products are not moved a second time.
- The Essensplaner's recipe entries don't appear in "Kürzlich eingetragen" (that list groups by product and own recipe).
- A per-recipe product override (one recipe with normal Frischkäse while the household uses light) is still open.
