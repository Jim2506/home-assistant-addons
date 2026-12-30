# Home Assistant Add-ons: Meal Planner

Home Assistant add-on repository with two add-ons:

- **Essensplaner** ([meal_planner/](meal_planner/)): recipes, weekly planner and shopping list (most of this page).
- **Ernährungstagebuch** ([nutrition_tracker/](nutrition_tracker/)): a private food diary per Home Assistant user, with goals, barcode scanning and Open Food Facts. Works alone or together with the Essensplaner; see [below](#ernährungstagebuch-food-diary).

The Essensplaner turns recipes from Instagram reels, recipe web pages, cookbook photos or pasted text into structured German recipes, lets you plan them in a weekly planner and builds a shopping list. You check off that list on your phone while shopping, even where there's no signal. It runs as its own tab in the Home Assistant sidebar.

The UI is German. Code and developer docs are English. The user guides are [meal_planner/DOCS.md](meal_planner/DOCS.md) and [nutrition_tracker/DOCS.md](nutrition_tracker/DOCS.md) (German, also shown in each add-on's Documentation tab). Conventions are in [CLAUDE.md](CLAUDE.md); architecture and decisions are in [.docs/](.docs/README.md).

<table>
  <tr>
    <td><img src="screenshots/collections.png" width="230" alt="Collections"></td>
    <td><img src="screenshots/planner.png" width="230" alt="Weekly planner"></td>
    <td><img src="screenshots/shopping-list.png" width="230" alt="Shopping list"></td>
  </tr>
  <tr>
    <td align="center">Collections</td>
    <td align="center">Weekly planner</td>
    <td align="center">Shopping list</td>
  </tr>
</table>

## Features

### Recipe import

- **From a link:** Instagram posts and reels, or any recipe page (Chefkoch, food blogs, …). Pages with schema.org recipe data are read directly. For other pages the model reads the visible text. English recipes are translated into German.
- **From photos:** up to four photos or screenshots, e.g. both pages of a cookbook recipe.
- **From text:** paste a caption or recipe text, or type the recipe in by hand.
- **From the phone's share menu:** share a link to Home Assistant in the Companion app. The add-on imports it, and a notification says when it's done.
- Claude extracts the title, servings, ingredients with amounts, units and categories, and the steps. Ingredient names are matched to the names already in your recipes, so "Knoblauchzehen" becomes "Knoblauch" and they add up on the list. Variants ("light", "Bio") and preparation hints ("gewürfelt") are kept in separate fields.
- Imports run in the background, so you can keep using the app. A link that's already saved asks before importing it twice.

<table>
  <tr>
    <td><img src="screenshots/import.png" width="230" alt="Import dialog"></td>
    <td><img src="screenshots/recipe.png" width="230" alt="Recipe"></td>
    <td><img src="screenshots/cooking-mode.png" width="230" alt="Cooking mode with timer (dark theme)"></td>
  </tr>
  <tr>
    <td align="center">Import by link, text or photo</td>
    <td align="center">Recipe with note, tags, rating</td>
    <td align="center">Cooking mode with timer</td>
  </tr>
</table>

### Recipes

- **Organizing:** collections shown as tiles (a recipe can be in several), plus tags ("schnell", "vegetarisch") that cut across collections. Search covers titles, tags and ingredients. The "+" button adds a recipe; everything else (ingredients, products, household, AI usage, backup, hints) is in the ⋮ menu, with a dot when there is something new.
- **Sorting and filtering:** sort by newest, A–Z, rating or last cooked; filter to 4+ stars.
- **Per recipe:** a 1–5 star rating, your own notes, and your own photo.
- **Times and nutrition:** working and total time, and kcal, protein, carbs and fat per serving. Taken from the source when it has them, otherwise estimated (marked as such). Older recipes can be filled in with one tap, now or through Anthropic's Batch API at half the price; when a batch is done, every phone shows the result once.
- **Products:** scan the barcode of what you actually buy (values from Open Food Facts, or read from photos of the package) and link it to recipe ingredients; recipe nutrition is calculated from the ingredients, so "Frischkäse" counts as your Frischkäse light. The products page lists the ingredients without a product, used most first; with the Ernährungstagebuch, its general foods (Lauch, Banane, …) can be linked too.
- **Household size:** set once how many people you cook for (e.g. 3). Every recipe then opens for that many servings, and planning, the shopping list, suggestions and "Woche füllen" use it, however many servings the recipe was written for.
- **Servings:** a stepper scales all amounts.
- **Editing:** the same editor as in the Ernährungstagebuch: compact ingredient rows, add an ingredient by scanning its barcode, collections and tags as chips (it suggests "vegetarisch", "vegan", "schnell", "eiweißreich", "leicht", "ofen" and "airfryer" where they fit). No category to pick: a known ingredient keeps its category, new ones get theirs from Claude on saving, all in one call.
- **Cooking mode:** one step at a time in large type, and the screen stays on (also when Home Assistant is opened over plain http). A time mentioned in a step ("20 Minuten köcheln") gets a timer button. Timers can be extended or shortened, keep running across steps, after a reload and after a restart of the add-on, show on every device (start on the phone, see it on the kitchen tablet), and ring and vibrate at the end.
- **Ingredients page:** merge near-duplicate ingredient names (it suggests them, including synonyms like Möhre / Karotte), mark pantry staples, and bring recipes imported under older rules up to date (one name per ingredient, variant and preparation apart), one at a time in the editor or all in the background. Renaming an ingredient keeps what was unticked for the shopping list and the "Liegt im Tiefkühler" marks in the plan.
- **Duplicates:** recipes with the same title or mostly the same ingredients are pointed out, on import and as a hint in the ⋮ menu.
- **Backup:** download everything (recipes with photos, plan, shopping list, pantry, products, nutrition estimates) as one file and restore it on another installation.

### Weekly planner

- **Planning:** plan a recipe on one or several days, with servings and a meal slot (Frühstück, Mittag, Abend). Days without a recipe get a plain text entry ("Essen bei Oma") as a reminder.
- **Meal prep:** cook once, eat the leftovers on the following days, and shop only for the cooking day. With the household size set, the portions are shared out the way you eat: 4 portions for 3 people leave 1 for the next day, and the planner shows "2 Portionen fehlen" with a one-tap fix.
- **Liegt im Tiefkühler:** mark ingredients of a planned meal that are frozen at home; they are left off the list, and the evening before you're reminded to thaw them.
- **Changing the plan:** move a meal to another day or change its servings; a removed meal can be brought back with undo. "Vorwoche übernehmen" copies last week's meals into an empty week.
- **"Was kochen wir?"** suggests well-rated recipes you haven't cooked for a while. It can page through more suggestions and filter them by tag, or find recipes for what is in the fridge ("Was ist da?").
- **"Woche füllen"** plans a suggestion on every free day without repeating the main ingredient. You choose the collections it takes from (e.g. only "Mittag"), the meal slot and the servings (the recipe's by default); collections and meal slot are kept for next time. "Anderes Rezept" swaps a single day. Suggestions keep to the season: no pumpkin soup in June.
- **Planned kcal per day:** each day shows what is planned per person (one portion of each meal).

<table>
  <tr>
    <td><img src="screenshots/plan-recipe.png" width="230" alt="Plan a recipe"></td>
    <td><img src="screenshots/suggestions.png" width="230" alt="Suggestions"></td>
    <td><img src="screenshots/fill-week.png" width="230" alt="Fill the week"></td>
  </tr>
  <tr>
    <td align="center">Several days, meal slot, meal prep</td>
    <td align="center">"Was kochen wir?"</td>
    <td align="center">"Woche füllen" from one collection</td>
  </tr>
</table>

### Shopping list

- **Adding recipes:** put a single meal, a recipe or the whole week on the list. First you untick what you already have. Pantry staples (salt, oil, …) are left off automatically and shown as "Vorrat prüfen".
- **Amounts:**
  - Amounts are scaled to the servings and summed across recipes.
  - kg/g and l/ml are combined.
  - Spoons are converted where possible, e.g. Butter 50 g + 2 EL shows as 80 g.
- **Order:** items are grouped by category, roughly in the order of a walk through a supermarket: fresh produce first, chilled and frozen goods last.
- **Manual items:** add your own items. A name it knows goes straight into its category; new ones are sorted in together a few minutes after the list is written, in one Claude call, so the list written at home is sorted by the time you're in the store. Things you add often show up as one-tap chips.
- **Changing an item:** tap its quantity to change amount, unit or category; a category sticks to the name, in the recipes too.
- **Products:** an item linked to a product names it ("Exquisa Frischkäse light"), so whoever shops buys the right one.
- **Sharing** the list as text, e.g. to WhatsApp for someone without Home Assistant.
- **Offline:** the list works without a connection. Checking items off and adding them are queued and synced when the phone is back online, across several devices.

<table>
  <tr>
    <td><img src="screenshots/check-ingredients.png" width="230" alt="Choose ingredients for the list"></td>
    <td><img src="screenshots/shopping-list-end.png" width="230" alt="Done items and one-tap chips for frequent items"></td>
  </tr>
  <tr>
    <td align="center">Untick what you already have</td>
    <td align="center">Done items, frequent items as chips</td>
  </tr>
</table>

### Home Assistant integration

- **Sidebar tab** via ingress. The app follows the Home Assistant theme, light or dark.
- **To-do list sync (optional):** two-way sync of the shopping list with an HA to-do list (e.g. *Local To-do*). This makes the list available in widgets, on dashboards and by voice ("Füge Milch zur Einkaufsliste hinzu"). Open items are kept in store order with their category in the description, so a phone widget of the to-do list reads like the shopping list.
- **Sensors:** `sensor.essensplaner_heute` and `sensor.essensplaner_morgen` hold the planned meals, for dashboards, voice assistants or automations. With the Mosquitto add-on they are proper MQTT entities of an "Essensplaner" device; without it, plain states.
- **Blueprints** in [blueprints/](blueprints/automation/essensplaner/): a morning notification "Heute gibt es …", an evening reminder of what to thaw for tomorrow, and a notification when a cooking timer ends, also with the app closed. Import links are in [DOCS.md](meal_planner/DOCS.md#fertige-automationen).
- **Share target:** links shared to Home Assistant from the Companion app are imported.
- **AI usage and costs:** every Claude call is logged with purpose, model, tokens and an estimated cost, with a monthly sum; a daily limit per person caps the spending. Simple tasks run on a cheaper model.
- **Backups:** data lives in the add-on's `/data` folder and is included in Home Assistant backups. The database is copied before every schema migration.

## Ernährungstagebuch (food diary)

A separate add-on with its own sidebar tab. It works without the Essensplaner; with both installed, they find each other: "Gegessen?" in the planner records a portion in the diary, the diary lists the Essensplaner's recipes, and both use the same products. The target picture and the phases are in [.docs/nutrition-tracking.md](.docs/nutrition-tracking.md).

<table>
  <tr>
    <td><img src="screenshots/tracker-diary.png" width="230" alt="Diary"></td>
    <td><img src="screenshots/tracker-add.png" width="230" alt="Adding food"></td>
    <td><img src="screenshots/tracker-amount.png" width="230" alt="Amount"></td>
  </tr>
  <tr>
    <td align="center">Diary with week strip and goals</td>
    <td align="center">Add: recent, search, barcode</td>
    <td align="center">Amount with live values</td>
  </tr>
  <tr>
    <td><img src="screenshots/tracker-overview.png" width="230" alt="Overview"></td>
    <td><img src="screenshots/tracker-recipe.png" width="230" alt="Own recipe"></td>
    <td><img src="screenshots/tracker-report.png" width="230" alt="Weight report"></td>
  </tr>
  <tr>
    <td align="center">Overview of the day and the week</td>
    <td align="center">Own recipe with photo, shareable</td>
    <td align="center">Weight with target and BMI</td>
  </tr>
</table>

- **Per person:** each Home Assistant user gets a private diary, goals, measurements and favourites; products are shared within the installation.
- **Diary:** Frühstück, Mittag, Abend (the same meals as in the Essensplaner) with sums, eaten and left against the day goals for kcal, fat, carbs and protein. Each entry has a time; the meal follows from it.
- **Adding food:** one search over your products, 168 general foods without barcode (values from the German Bundeslebensmittelschlüssel, other names like "Porree", piece weights) the whole German food table (over 7,000 foods and dishes) when few of your own match, and Open Food Facts after a pause in typing when that is still not enough; scan a barcode, or let Claude estimate a generic food ("Kartoffeln, gekocht"). "Recently entered" per meal with one-tap repeat (including Essensplaner recipes), recent searches, favourites, and a quick entry with just kcal.
- **Overview:** the day as a gauge with macro bars and the kcal split; the week as a chart and a table against the goal. A week strip with a ring per day on top of overview and diary.
- **Own recipes:** made of products, with values per portion and an optional photo; small things like "Olivenöl (1 EL)" can be added without a product, with just their kcal. Private until shared with chosen persons or everyone in the same Home Assistant (only the creator edits, others can copy). "Zutaten einzeln eintragen" enters a recipe's ingredients as separate entries with this time's amounts, e.g. a shake with more milk, and leaves the recipe as it is.
- **Report:** weight, hip and waist with charts over up to a year; progress from start to target weight and BMI; quick entry with −/+.
- **Offline:** the last two weeks, products and recipes stay on the phone; entries made without connection are sent later, unknown barcodes are looked up then.
- **Editing:** change, move, copy or delete entries, one or several at once, or copy a meal or a whole day from another day; everything can be undone.
- Entries keep the values they were entered with, so editing a product later doesn't rewrite the past.
- **Backup:** each person downloads their own data as one file and restores it on another installation; meals entered with "Gegessen?" are linked to the Essensplaner's plan again.
- **Sensors (opt-in per person):** kcal today and remaining, protein, carbs and fat today, and the latest weight, for dashboards and automations.
- **Blueprint** in [blueprints/](blueprints/automation/ernaehrungstagebuch/): an evening reminder when little was entered today. Import link in [DOCS.md](nutrition_tracker/DOCS.md#in-home-assistant).

## Installation

[![Add the repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJim2506%2Fhome-assistant-addons)

1. Click the button above, or: Settings → Add-ons → Add-on Store → ⋮ → Repositories → add this repository's URL
2. Install "Essensplaner" and/or "Ernährungstagebuch"
3. On the "Configuration" tab, enter the Anthropic API key and start the add-on (optional for the Ernährungstagebuch: needed only to read package photos and estimate generic foods)
4. Enable "Show in sidebar"

HA downloads ready-built images for amd64 and aarch64 from GitHub's container registry; nothing is built on the device.

## Configuration

| Option | Purpose |
|---|---|
| `anthropic_api_key` | Required. Used to extract recipes. |
| `model` | Claude model for imports and package photos. Empty (default): the add-on's current default, now `claude-sonnet-5-5`, which moves with updates. |
| `model_simple` | Cheaper model for simple tasks (times and nutrition, ingredient values, barcodes on photos). Default `claude-haiku-5-5`. |
| `claude_daily_limit` | Claude requests per person and day. Default 50, 0 = no limit. |
| `instagram_sessionid` / `instagram_cookies` | Optional Instagram login. Imports are more reliable with it. |
| `todo_entity` | Optional HA to-do list to sync the shopping list with, e.g. `todo.einkaufsliste`. |
| `update_ytdlp` | Keeps the Instagram downloader (yt-dlp) current. Default on. |
| `plan_sensors` | Today's and tomorrow's meals as sensors. Default on. |
| `log_level` | `debug`, `info` (default), `warning` or `error`. |

Details for each option, in German: [meal_planner/DOCS.md](meal_planner/DOCS.md). The Ernährungstagebuch has `anthropic_api_key` (optional there), `model`, `model_simple`, `claude_daily_limit` and `log_level`: [nutrition_tracker/DOCS.md](nutrition_tracker/DOCS.md).

## Updates

Changes land on `main` without a version bump. The `/release` skill ([.claude/skills/release/SKILL.md](.claude/skills/release/SKILL.md)) collects everything since the last published version, bumps `version` in the `config.yaml` of each changed add-on once, and writes the section in its `CHANGELOG.md`, split into features and fixes. On a push to `main`, GitHub Actions builds the images for both architectures and publishes them to GHCR under that version (each version once); Home Assistant then offers the update in the add-on store. Without a version bump nothing new is published.

## Development

Both add-ons are a FastAPI backend with SQLite and a plain ES-module frontend with no build step. Running it locally and the tests (offline, browser, live) are described in [CLAUDE.md](CLAUDE.md#running-locally).

The screenshots in [screenshots/](screenshots/) show sample data with placeholder pictures; `pytest -m screenshots` in each add-on folder writes them anew. `ruff check .` lints the Python code of both add-ons.

## License

[MIT](LICENSE).

The general foods and the food table of the Ernährungstagebuch ([nutrition_tracker/app/foods.json](nutrition_tracker/app/foods.json), [bls.json.gz](nutrition_tracker/app/bls.json.gz), built by [tools/bls.py](tools/bls.py)) take their values from: Max Rubner-Institut (2025): Bundeslebensmittelschlüssel (BLS), Version 4.0 – Deutsche Nährstoffdatenbank. Karlsruhe. DOI: [10.25826/Data20251217-134202-0](https://doi.org/10.25826/Data20251217-134202-0), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes: values rounded, the corrections of the BLS erratum (August 2026) applied (energy without oligosaccharides counted twice; raw anchovy and the 16 foods made with it left out), three foods without energy values left out; the general foods are a selection, some with other names, piece weights and portions added.
