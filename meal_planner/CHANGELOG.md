# Changelog

## 0.44.0

### Features

- Leftovers can be planned afterwards: if a dish lasts for one more day, tap „⋮“ on it in the Planer, then „Reste einplanen“, and choose the day. It shows „Reste vom …“ and isn't added to the shopping list. Today's dish no longer shows „Portionen fehlen“ because of leftovers planned from it.
- Moving a planned meal: in „⋮“, tap the new day instead of picking it from a long list. The shown week and the next are there as tiles, as in „Einplanen“; the date beside them opens the calendar for any other day. The buttons stay visible while the dialog scrolls.
- Saving a scanned product no longer waits for a slow picture from Open Food Facts: it is added as soon as it arrives.

### Fixes

- Einkaufsliste: ticks and added items are no longer lost when the phone's storage is full or two open tabs send at once. Without a connection, the app says when changes are only kept until it is closed.
- Einkaufsliste: if Home Assistant's answer didn't reach the phone, an added item is no longer saved twice, and an old tick no longer comes back after another phone has changed the item.
- Einkaufsliste: it also shows what other phones tick, add and remove while the cursor is in „Artikel hinzufügen“. A tick made right before switching to another Home Assistant page reaches the other phones at once.
- „Erledigte entfernen“ removes only what your phone showed as ticked: an item just ticked on another phone stays on the list.
- „Rückgängig“ after „Erledigte entfernen“, „Liste leeren“ or „Von der Liste nehmen“ brings back everything that was removed, also right after a tick, with long notes, and for items still under „Noch nicht einsortiert“.
- On a slow connection, an item just ticked or added on the Einkaufsliste no longer looks undone for a moment.
- „Rückgängig“ after removing a planned meal puts it back on the Einkaufsliste as it was, with its portions, chosen ingredients and ticks. A cook day comes back with its leftover days, and a slow answer no longer plans the meal twice.
- „Anderes Rezept“ keeps the Portionen, the Mahlzeit and the day already changed in „⋮“, always ends on the new recipe, and no longer opens the sheet again after it was closed.
- A double tap counts as one tap: „Anderes Rezept“, „2 mehr kochen“, „Füllen“, „Woche auf die Einkaufsliste“ and „Auf der Liste“ no longer run twice or lose their „Rückgängig“.
- Recipe editor: what you type while the recipe is being saved or „Aufräumen“ runs is no longer lost, and the cursor stays where it was. A new recipe is no longer saved twice by tapping „Speichern“ again.
- Recipe editor: when an ingredient is removed or added, the ones after it no longer take over another one's product, „Habe ich immer da“, or what was left off the list or marked as frozen.
- A product added, changed, deleted or linked while the Ernährungstagebuch is stopped no longer disappears once it runs again: the app says that the Ernährungstagebuch must be started first. Looking at products still works. A product opened before the Ernährungstagebuch was started or uninstalled has to be opened again before it can be changed.
- „Datei sichern“ no longer saves outdated products while the Ernährungstagebuch is stopped: the app says so instead. After the Ernährungstagebuch was uninstalled, saving and restoring a file work with the Essensplaner's own products; if it is installed again later, they move there once more.
- A recipe or the Kochmodus closed while it is still loading no longer opens again by itself, and no longer replaces another recipe opened meanwhile.
- Kochmodus: ✕ always leaves it, also without a connection. If „Fertig“ can't reach Home Assistant, the Kochmodus keeps working and the screen stays on. „Gegessen“ shows again once the Ernährungstagebuch is back after a restart.
- An invalid number in „Portionen“ is refused with a message when a meal is planned or changed, instead of being replaced without a word.
- Planer: a cook day says „Meal Prep“ also when its leftovers are only in the next week, and „Portionen fehlen“ says that the Einkaufsliste changes too when the cook day is in the week before.
- Recipe photos: a photo saved while an import still loads its picture is no longer replaced by it, and removing a photo while another device saves a new one no longer leaves a broken picture.
- Scanning or saving a product no longer reports „Keine Verbindung zu Home Assistant“ or „Das Ernährungstagebuch ist gerade nicht erreichbar“ when only Open Food Facts is slow.
- In the sheet of an item on the Einkaufsliste, the amount can be read again: „Menge“ and unit share the row.
- Messages in a sheet sit above its buttons instead of covering them, stay visible when the sheet is drawn again, opened or closed, and in long forms show directly above „Speichern“.
- In long forms, the field you type in is no longer hidden behind the buttons at the bottom. Very long words in the title of a sheet break onto the next line, and the chips to pick from have their check circle beside the text again.
- The keyboard stays open while typing in „Rezepte durchsuchen“, „Zutaten filtern“ or „Artikel hinzufügen“ when a run in the background ends meanwhile.
- „Im Batch“ says right away when the batch can't be sent, and determining values for all recipes reports its result also when it ends right away. The dot on „⋮“ in Sammlungen no longer comes back for hints already seen.
- The Home Assistant sensors no longer miss a change for up to 10 minutes when it was made at the moment they were checked.
- Two changes at the same moment, e.g. saving a product with the same EAN or renaming two Sammlungen to the same name, no longer end in a server error or overwrite each other.
- A connection that breaks off while an answer arrives counts as offline instead of showing English browser text, and a single waiting change is called „1 Änderung wartet“.
- Screen readers and the keyboard continue at the heading when a sheet opens from another one, and errors in „Zutat umbenennen“ and „Zutaten zusammenführen“ are read out.
- Internal: updated Python packages (anthropic, fastapi) and shared code for both add-ons.

## 0.43.2

- Slow actions now show that they are working: after a moment, the tapped button gets a small spinner in place of its icon, instead of only turning pale. This covers „Speichern“ of a recipe (which may sort new ingredients into categories first), „Speichern“ of a product (which may load its picture), „Importieren“ and „Aus Datei wiederherstellen“. A restore can no longer be started twice at once. Screen readers hear „Lädt …“.
- What is in progress shows the same spinner instead of the clock: „Wird ermittelt …“, the import and bulk-run notices, „Claude räumt die Zutaten auf …“ and the barcode and photo messages. The clock now only marks what is not sent yet.

## 0.43.1

- In Kochmodus, the open „Zutaten für N Portionen“ list is no longer cut off under a long step; the sheet scrolls to show all ingredients.
- Ticking an item on the Einkaufsliste while typing in „Artikel hinzufügen“ no longer takes the cursor out of the field and closes the keyboard.

## 0.43.0

- „Woche füllen“ now plans by portions when a household size is set: what the recipes yield beyond the household becomes a Reste-Tag in the next days („Reste vom …“, nothing to cook or buy), instead of a new recipe every day. A Reste-Tag can combine leftovers of several dishes; leftovers are planned at most 3 days after cooking. The sheet says what happens, and the toast names the Reste-Tage, e.g. „6 Gerichte eingeplant · 1 Reste-Tag“. „Rückgängig“ takes them back too. Without a household size the fill works as before.

## 0.42.7

- The round „+“ button („Rezept hinzufügen“) now stays visible while scrolling instead of moving out of the way.

## 0.42.6

- Offline, tapping the servings + or − of a recipe on the Einkaufsliste no longer leaves a count that wasn't saved: after the note the stepper shows the saved servings again and the status line shows „Offline“.
- Text typed into „Artikel hinzufügen“ is no longer lost (and the keyboard stays open) when a list change that needs the server, such as the servings of a recipe, finishes or fails offline.
- Switching off „Plan als Sensoren“ now removes the MQTT sensors even if the Supervisor answered with an error at that start; the removal is tried again at the next start.
- The Home Assistant sensors now publish at most once every 2 seconds after changes, so a burst of taps or a bulk tidy run no longer sends an update per change.
- After „Aufräumen“ of older recipes, the result message and the updated ingredient list now also show when the run ends right away (e.g. a failing Claude call).
- Pasting a text longer than 50 000 characters into „Rezept hinzufügen“ now shows a note that it was cut, instead of importing the cut text without a word.
- Planning an entry without recipe as the leftovers of a cook day is now refused instead of silently saved without the link.
- The question for „Zeiten, Nährwerte und Saison ermitteln“ now reads „Das ist höchstens eine Anfrage“ for a single recipe instead of „Das sind bis zu eine Anfrage“.
- A recipe card with one ingredient now reads „1 Zutat“ instead of „1 Zutaten“.
- Internal: the ingredients page uses the shared recipe count text.

## 0.42.5

- Restoring a backup that has products while the Ernährungstagebuch is stopped is now refused with a message, instead of putting the products where the app no longer reads them.
- Undoing the removal of a meal-prep cook day („Rückgängig“) now turns its leftover days back into „Reste vom …“ and takes them off the shopping list, so the recipe is bought only once.
- An item added by hand that is still waiting under „Noch nicht einsortiert“ is now still sorted into its category after you change its quantity.
- Requests to Claude that the add-on refuses itself (empty or already saved import, invalid input, unknown recipe, „Jetzt aufräumen“ or filling times and nutrition with nothing to do, links shared from the phone without an API key) no longer count towards the daily Claude limit. Without an API key, these requests now answer „Kein Anthropic-API-Key …“ before anything else.
- An import that finishes after the app was closed is now announced when the Essensplaner is opened again („… importiert.“ or „Import fehlgeschlagen: …“ with „Nochmal“).
- Switching off the option `plan_sensors` now removes `sensor.essensplaner_heute` and `sensor.essensplaner_morgen` from Home Assistant at the next start, instead of leaving them with a stale plan.
- Starting „Ältere Rezepte aufräumen“ now shows why it was refused (e.g. the daily Claude limit is used up) instead of silently closing the dialog.
- Pasted recipe text in „Rezept hinzufügen“ is now limited to 50 000 characters, so a whole page pasted by mistake no longer goes to Claude as one huge, expensive call.
- The sensors `sensor.essensplaner_heute`/`_morgen` now update within seconds after any change (restoring a backup, merging ingredients, changing a category on the Einkaufsliste, tidying recipes), not up to 10 minutes later.
- A link pasted without „https://“ (e.g. `www.chefkoch.de/…`) is now completed instead of refused with „Ungültige Eingabe: Link“; the same goes for a recipe's „Quelle“.
- Putting a recipe on the shopping list now refuses more than 100 servings, like everywhere else, instead of accepting any number.
- One serving now reads „1 Portion“ instead of „1 Portionen“ in the „Was brauchst du?“ dialog, the recipe list, the recipe page, the cooking view and the planner.
- The question before tidying older recipes now reads „Die Zutaten von 5 Rezepten aufräumen? Das sind 5 Anfragen …“, and for one recipe „… von 1 Rezept aufräumen? Das ist eine Anfrage …“.
- The hint for a mistyped barcode now names every accepted length (8, 12, 13 oder 14 Stellen) instead of only 8 or 13.
- Documentation: the option `claude_daily_limit` now lists everything that counts against it (tidying ingredients, sorting new ingredients into categories when saving a recipe, sorting in items added to the list by hand), and „Einkaufen ohne Empfang“ names the actions that need a connection (servings or chosen ingredients of a recipe on the list, an item's quantity or category).

## 0.42.4

- When Claude, Open Food Facts or the Ernährungstagebuch can't be reached, the app shows the add-on's message (e.g. "Das Ernährungstagebuch hat unlesbar geantwortet.") instead of "Keine Verbindung". A change to the shopping list that meets such an error waits and goes out later instead of being given up.

## 0.42.3

- Internal: the recipe sheet's code is split into the sheet, the plan form, the editor and the import dialog (review FE-18). Nothing changes in the app.

## 0.42.2

- The shopping list: a tick that waits for its moment stays ticked when another tick goes out at the same time, and the list no longer redraws under it.
- The cooking mode: closed right after it opened, the screen may dim again as usual (the screen lock or the video was kept).
- "Gegessen" in the cooking mode and the products page show again after a failed check, without loading the page again. A "Gegessen?" that failed can be tapped again.
- "Zeiten und Nährwerte ermitteln" and "Speichern" of a product can be tapped again after "Keine Verbindung".
- An expired Home Assistant session says so, with "Neu laden", instead of looking like a dead spot.

## 0.42.1

- Failed imports show a short German message ("Seite nicht abrufbar: Der Server ist nicht erreichbar.", "Der Instagram-Beitrag konnte nicht abgerufen werden …") instead of the technical text of yt-dlp, the web request or Claude; the details are in the add-on's log. The same for "Zeiten und Nährwerte", "Zutaten aufräumen", product photos and Open Food Facts.
- A recipe page or picture that loads very slowly is given up after a minute ("Die Seite lädt zu langsam.") instead of keeping an import busy.
- Recipe pages and pictures are fetched from exactly the address that was checked to be on the internet, not looked up a second time.
- A leftover day can no longer be moved before its cook day, nor the cook day after its leftover days.
- A restore that fails partway leaves no pictures behind; pictures are written whole or not at all.
- One person's Claude action no longer holds up everyone else's while it is counted.
- Faster lookups of a recipe's list entries and of a cook day's leftover days (a new index; the update migrates the database).

## 0.42.0

- One look with the Ernährungstagebuch: both apps now build their pages from the same parts, so the week in the planner, the menus, the products page, "KI-Nutzung" and the offline notices look and work the same.
- The planner's week: "Diese Woche", "Nächste Woche" or "Vorige Woche" on top, the dates under it, and a date picker to jump to any week; "Zu dieser Woche" leads back.
- The app says "du" everywhere.
- The recipe: ✕ and the pencil stay at the top while you scroll. "Löschen" is in the editor's action bar, next to Speichern.
- "Liste leeren" is a red button at the end of the shopping list (with undo, as before); the offline line on the list is the same as in the Ernährungstagebuch.
- The floating "+" (Rezept hinzufügen) moves out of the way while you scroll down.
- The entries of ⋮ Mehr carry a line on what is behind them, as in the Ernährungstagebuch's Profil.
- Errors in the household size, "Woche füllen" and a plan entry without text show in the form, not in a passing message.
- The shopping list treats "Weißwein" and "Weisswein" as one item, as the server does.
- Accessibility: a meal card's title is a button, small links and buttons get a larger tap area, warning text is easier to read.

## 0.41.1

- Numbers with a thousands point are read as such: "1.500" g is 1500 g, not 1.5 g ("1,5" and "1.5" stay 1.5). This holds for amounts in recipes and on the shopping list, times and nutrition in the recipe editor, product values and the kcal of "Gegessen?".
- Internal: the product pictures, saving products, the German error messages for wrong input and the loop that keeps the plan sensors in Home Assistant are now the same code in both add-ons; the rules behind the API moved out of the routes into the services; background services are built in one place.

## 0.40.2

- Security hardening: the Ernährungstagebuch's product pictures are passed on only as pictures, every page carries a Content-Security-Policy, and requests have a size limit (a restore up to 256 MB, anything else 32 MB).
- An import link must be a web address (http or https).

## 0.40.1

- The shopping list keeps a check-off or a new item when Home Assistant answers with an error for a moment, and sends it again later; before, it was lost without a word. A change that is refused for good now says so ("Nicht gespeichert").
- Saving a recipe no longer reports "Keine Verbindung" after 8 seconds while Claude sorts new ingredients into categories, and a second tap no longer saves it twice. "Zutaten aufräumen" waits as long, too.
- A planner left open over the weekend moves on to the new week on Monday.
- Planning a recipe, "Vorwoche übernehmen" and "Gegessen" in cooking mode can't happen twice from a double tap.
- yt-dlp runs without the add-on's Home Assistant token and API key.

## 0.40.0

- The products page (⋮ → Produkte und Nährwerte) starts with "Zutaten ohne Produkt": the ingredients of your recipes that have no product yet, those in the most recipes first. Tapping one offers Scannen, a product to choose, or "Kein Produkt nötig".
- "Kein Produkt nötig" for salt, water or spices: the ingredient keeps its general values and leaves the list. "Doch ein Produkt" takes it back. The marks are in the backup.
- With the Ernährungstagebuch: its new general foods without barcode (Lauch, Banane, Vollkornbrot, …, values from the Bundeslebensmittelschlüssel) are offered for an ingredient of the same name, also in the plural or by another name ("Karotten" for "Möhre/Karotte"), so recipes count them with fixed values instead of estimates. On the products page they are folded under "Allgemeine Lebensmittel".
- Choosing a product for an ingredient has a filter when there are many.
- Open Food Facts is asked for at most 15 products a minute, as its documentation asks.

## 0.39.0

- Recipes are planned, bought and shown with their own servings. The household size in the ⋮ menu now says how many eat per meal.
- Planning says what the portions mean for the household: "3 essen mit · 1 Portion bleibt übrig" or "Reicht für 2 von 3".
- Meal prep cooks what is entered once, on the first day. Each day the household eats from it, and the next days get what is left. The plan form shows the split per day, with a button to cook enough for all days. A day that would get nothing is refused.
- The planner marks meals with too few portions for the household ("2 Portionen fehlen"). Tapping the mark cooks more on the cook day (the shopping list follows) or plans something besides.
- Seasons: "Was kochen wir?", "Woche füllen" and "Anderes Rezept" leave out recipes that are out of season (no Kürbissuppe in June). Claude names the seasons on import. Older recipes get them with "Zeiten, Nährwerte und Saison ermitteln" in the ⋮ menu. The editor has them as chips under Schlagwörter, and the recipe shows them unless it fits the whole year.

## 0.38.1

- The scanner says why there is no camera picture: Home Assistant opened over http (live scanning needs https), a browser that can't read barcodes live, or a camera that isn't allowed or is used by another app. Photo and typing the number work in all cases.

## 0.38.0

- Items added to the shopping list by hand get their category: a name known from the recipes or from before at once, new ones under "Noch nicht einsortiert" until the list has been quiet for two minutes (at most ten), then all of them in one Claude call. What was sorted in is remembered.
- Tapping an item's quantity changes its amount, unit and category. The category sticks to the name, in the recipes too; a new amount replaces the recipes' amount until a recipe needs more.
- The HA to-do list is kept in store order, with the category in each item's description, so a phone widget of the list reads like the shopping list.
- The editor suggests more tags where they fit: "vegan", "eiweißreich", "leicht", "ofen" and "airfryer". Suggestions follow the steps and nutrition while typing, and ticked tags stay ticked when an ingredient changes.

## 0.37.0

- The recipe editor looks and works like the Ernährungstagebuch's: compact ingredient rows; variant, preparation and category are folded away under "Sorte, Zubereitung, Kategorie".
- No category to choose: an ingredient the recipes already have shows its category at once; new ones get theirs when saving, in one Claude call for all of them (counts against the daily limit; without an API key they stay "Sonstiges").
- "Scannen" in the editor adds an ingredient by its barcode and links the product to it, so its nutrition counts.
- Collections and tags are chips to tick, with a field for a new one. "vegetarisch" and "schnell" are suggested when they fit.
- A new recipe shows no stand-in picture until a photo is chosen.
- The buttons at the bottom of sheets sit on the lower edge on phones (cooking mode, editor).
- The screen stays on in cooking mode also when Home Assistant is opened over plain http.
- The product form has portions (e.g. "Scheibe = 45 g"), and the products page has "Von Hand".

## 0.36.1

- Cooking timers keep running when the add-on restarts (e.g. after an update). A timer that ended during the restart still sends its notification, if it is at most 15 minutes late.
- What a run "Im Batch" brought (times and nutrition, tidying) is shown once on every phone, whichever page is open, also when the app was closed while it ran.
- Renaming an ingredient in the editor keeps what was left off the shopping list for that recipe and what is marked "Liegt im Tiefkühler" in the plan.
- For the Ernährungstagebuch: its restore finds the planned meals again ("Gegessen?").

## 0.36.0

- "Woche füllen" asks first: from which collections (none ticked: all), for which meal (e.g. only "Mittag"; a day with a dinner still gets a lunch) and for how many servings. The collections and the meal are kept for next time, on every phone, and "Anderes Rezept" stays within the same collections.
- "Haushalt" in the "⋮" menu of Sammlungen: how many people eat. Recipes open at that many servings, and planning, the shopping list, the suggestions and "Woche füllen" start from it, whatever the recipe was written for; so a household of three plans and buys for 3, not for 4 one day and 2 the next. Empty keeps each recipe's own servings.

## 0.35.0

- A tidier Sammlungen page: "Rezept hinzufügen" is the round "+" button at the bottom right, and Zutaten und Vorrat, Produkte und Nährwerte, Sichern und wiederherstellen and KI-Nutzung und Kosten moved into the "⋮" menu at the top. The hints about recipes without times and nutrition and about possible duplicates are in that menu too; a dot on "⋮" shows when a new one waits.
- Fixed (since 0.34.0): an empty collection showed the sort bar and said "Keine Rezepte passen zum Filter." instead of "Noch keine Rezepte in dieser Sammlung."

## 0.34.0

- A recipe can be in several collections: "Auch in" in the editor ticks the others. It shows (and counts) in each of them; deleting a collection keeps its recipes in their other collections.

## 0.33.0

- "Ermitteln" (times and nutrition for all recipes) and "Ältere Rezepte aufräumen" offer "Im Batch": half the price, the results come within minutes to hours, and the app need not stay open. KI-Nutzung shows these calls as "(Batch)" with their lower cost.
- Home Assistant downloads the add-on ready-built instead of building it on the device, so updates are faster.

## 0.32.0

- Older recipes with today's rules: "Aufräumen" in the editor lets Claude tidy a recipe's ingredients (one name for the same ingredient, variant and preparation apart, the right category) for you to check before saving. Sammlungen → "Zutaten und Vorrat" → "Ältere Rezepte aufräumen" does it for all recipes imported before, in the background. Amounts stay; linked products, "Habe ich immer da" and left-off ingredients go with the new names.
- Possible duplicates: the same title, or mostly the same ingredients. An import that looks like a saved recipe says so, and the Sammlungen page shows the pairs to compare; "Kein Duplikat" keeps a pair off the list.
- Security: the image gets Alpine's latest fixes (OpenSSL, busybox, libxml2, SQLite) and no longer contains the unused tempio tool.

## 0.31.0

- Cooking timers run on every device: a timer started on the phone also shows (and rings) on the kitchen tablet, and can be changed or stopped there. An add-on update no longer drops a running timer.
- Shopping list: after checking off an item, "Rückgängig" in the notice takes it back, also for a mistap noticed a bit later.

## 0.30.0

- Planner: each day shows the planned kcal per person, one portion of each meal ("ca. 1.850 kcal"; "mind. …" when a meal has no values).
- Shopping list: an item whose ingredient is linked to a product shows that product under its name (e.g. "Exquisa Frischkäse light"), also in the shared text.

## 0.29.0

- "Sichern und wiederherstellen" now saves everything: besides recipes, collections, pantry and products also the plan (with meals, leftovers and freezer marks), the shopping list with what is checked, the nutrition estimates of the ingredients and the items often added by hand. Restoring still only adds what isn't there yet; older backup files still work.

## 0.28.0

- "Was kochen wir?" has a field "Was ist da?": enter what is in the fridge (e.g. "Zucchini, Feta") and get the recipes that use most of it, with what else they need. Plurals, synonyms and compounds count ("Tomaten" finds "Kirschtomaten"); spices, oils and the pantry staples count as at home.
- Planner: "Woche füllen" plans a suggestion on every empty day from today on, without repeating the main ingredient (not pasta twice in a week); "Rückgängig" takes them all back.
- Planner: "Anderes Rezept" in a meal's ⋮ menu swaps it for the next suggestion; leftover days and the shopping list follow.
- Shopping list: "Liste teilen" sends what is still to buy as text, by category, e.g. to WhatsApp (or copies it where the browser can't share).

## 0.27.11

- Ingredient names are compared the same way everywhere: "Weißwein" and "Weisswein" are one item on the shopping list, in the pantry, the check dialog and the to-do sync.
- yt-dlp updates (option `update_ytdlp`) only take releases that are at least three days old, so a faulty release is usually withdrawn before it arrives.
- The plan is indexed by day and recipe; the old check-off by item id (`PATCH api/shopping/{id}`), unused by the app, is gone.
- The database runs in WAL mode, so reading no longer waits while the add-on writes in the background; at start the log warns about references that point to deleted rows.
- Only the two newest database copies made before schema updates are kept, so Home Assistant backups no longer grow with every update.

## 0.27.10

- Cooking timers can ring on the phone with the Essensplaner closed or the screen locked: the new blueprint "Essensplaner: Timer abgelaufen" sends a notification when one ends. The page still rings itself while it is open.
- Cooking mode: swipe left or right to change the step. A recipe without steps says so instead of opening an empty cooking mode.
- Shopping list: a checked item stays in place for a moment (crossed out) before it moves down, so a wrong tap can be undone where it happened.
- Without a connection, the notice offers "Zur Einkaufsliste", which works offline.
- The colors of messages, the placeholder pictures and the delete buttons follow the Home Assistant theme; messages are dark in a light theme and light in a dark one.
- In the iOS app the bottom bar keeps clear of the home indicator inside Home Assistant.
- On the phone keyboard, the enter key of search and input fields says what it does (search, done).

## 0.27.9

- The add-on is built on a fixed release of Home Assistant's Python image instead of one that changes without notice; a weekly check reports newer releases and known vulnerabilities in the image.
- Code cleanups found by the new linter; no change in behaviour.
- The repository has a licence (MIT).

## 0.27.8

- The model option may stay empty, and is empty in new installations: the add-on then uses its recommended model and moves on with updates. Installations that kept the old default follow it too. If Anthropic no longer knows the model entered, the add-on uses its default and KI-Nutzung says to change the option, instead of every Claude call failing.
- Products looked up in Open Food Facts are remembered for 15 minutes, and the add-on keeps within Open Food Facts' limits per minute.
- Tests: the Claude calls run through the real Anthropic SDK against recorded answers, the Instagram fetch through yt-dlp and instaloader is tested, and deprecated calls fail the tests.

## 0.27.7

- The health check that lets Home Assistant restart a stuck add-on now comes from the image itself (Docker's health check) instead of the outdated `watchdog` setting. It works as before when the add-on's watchdog is switched on.
- The ingress port setting is left out, as Home Assistant asks; it is its default, 8099, so nothing changes.

## 0.27.6

- Fixes 0.27.4: the app again sees what Home Assistant passes to it (its access token and the time zone). Without them it didn't find the other add-on, ignored the ingress-only check, and counted days in UTC.
- The phone's back gesture closes an open sheet or question instead of leaving the app, and leaves a collection, Zutaten, Produkte or KI-Nutzung for the tab it belongs to.
- A page left open during an add-on update says "Das Add-on wurde aktualisiert" and offers "Neu laden".
- The barcode scanner turns the camera off while the app is in the background and back on when you return.
- Dialogs are named after their heading for screen readers and start there instead of on their first button.
- Recipe cards, meal cards and collections open with the keyboard (Tab, then Enter or Space).
- Cooking timers ring on iPhones too, through one sound channel set up when a timer is started.

## 0.27.5

- A backup made after the products moved to the Ernährungstagebuch now contains them, with their pictures and which ingredients they belong to; restoring it puts them back there. Before, such a backup had no products. If the Ernährungstagebuch refuses the restore, nothing is restored.
- Photos reach Claude with their real picture type (JPEG, PNG, GIF or WebP) instead of always as JPEG; anything else is refused in German. Errors from Claude (wrong API key, quota used up, unknown model) are shown in German.
- Odd data from Open Food Facts, from Claude's reading of package photos and from the Ernährungstagebuch is repaired where possible (overlong names cut, numbers out of range dropped) or refused with a German message instead of an error.

## 0.27.4

- Built on Home Assistant's own Python base image (Python 3.14) instead of a plain Python image, with an AppArmor profile that confines the add-on. The store shows a better security rating. Nothing changes in the app.
- If the add-on doesn't start after this update, its log names what AppArmor denied; please report it.

## 0.27.3

- With the Mosquitto add-on installed, `sensor.essensplaner_heute` and `_morgen` are real entities of a device "Essensplaner": they can be renamed, put in an area or hidden, and are there right after Home Assistant restarts. Their entity ids stay, so automations and blueprints keep working. Without Mosquitto nothing changes.

## 0.27.2

- New option "Protokoll-Stufe" (log level). By default the add-on log no longer lists every single request; with `debug` it does again.
- The Instagram cookie file can live in the add-on's own config folder (`/addon_configs/…_meal_planner/instagram_cookies.txt`) and is then used without setting a path. Paths under `/share` keep working.

## 0.27.1

More robust in the background:

- With the Ernährungstagebuch slow to answer, recipes, the plan sensors and the "Zeiten und Nährwerte" progress no longer wait for it. The products move to it shortly after the start, not when a recipe is opened.
- A link shared from the phone that is saved already is not imported again; the notification says "ist schon gespeichert". Notifications are no longer lost when Home Assistant reconnects during an import.
- A change to the shopping list during a sync with the HA to-do list reaches HA at once, not up to 15 s later.
- Large own photos are refused as soon as they pass 5 MB.
- An unreadable add-on configuration is named in the log.

## 0.27.0

- New page **KI-Nutzung und Kosten** (button in Sammlungen): every call to Claude with its purpose, model, tokens and estimated cost at Anthropic's list price, and the totals per month.
- The simple calls (times and nutrition, ingredient values, reading a barcode from a photo) now use a cheaper model, set by the new option `model_simple` (default `claude-haiku-5-5`, about a twentieth of Sonnet's price). Recipe import and package photos stay on `model`. If you had set `model` to another model and want it for everything, clear `model_simple`.
- Calls to Claude are cheaper and faster: the model no longer thinks before answering, and the effort is set per task (medium for recipe import and package photos, low for the rest).

## 0.26.7

Limits for requests to Claude, so the API key can't be used up by accident:

- Each person can make at most 10 requests to Claude a minute and 50 a day (importing a recipe, filling in times and nutrition, reading a package or a barcode). The new option "Claude-Anfragen pro Person und Tag" changes the daily limit; 0 turns it off. Links shared from the phone count together.
- At most four requests run at once. The app stays responsive while Claude is slow.

## 0.26.6

Inside work, nothing changes in the app:

- The code is split into smaller parts (one per area), and the parts both add-ons need are kept the same in both, checked by the tests.
- Open Food Facts sees one name for both add-ons when it is asked for a product.

## 0.26.5

Small things that make the app nicer to use:

- **Einkaufsliste:** after adding an item, the field stays ready for the next one, keyboard included.
- **Undo instead of asking:**
  - "Liste leeren" no longer asks first; "Rückgängig" brings everything back.
  - "Erledigte entfernen" and taking a recipe off the list can also be undone, in the list and in the planner. Clearing checked items, and its undo, also work offline.
- "Woche auf die Einkaufsliste" says how many recipes it added, with "Rückgängig".
- A new tab or collection opens at the top. A page that takes longer than a moment shows "Lädt …". If loading fails, the page says why and offers "Neu laden" instead of staying empty.
- Small buttons and chips are easier to hit: each reacts to at least 44 × 44 px.
- Servings and nutrition fields no longer change when scrolling over them, and they accept a decimal comma. The import link and search fields have labels for screen readers.

## 0.26.4

- Every Python package of the add-on, including the ones the direct dependencies pull in, is now installed at a fixed, tested version and checked against its known hash. Before, each update installed whatever was newest that day for all but the direct dependencies. yt-dlp stays unpinned and keeps updating itself.

## 0.26.3

Fits Home Assistant better:

- After Home Assistant restarts, the plan sensors are back within a minute (before: up to ten minutes), and they switch to the new day at midnight.
- Home Assistant restarts the add-on if it stops answering (watchdog).
- Backups stop the add-on for a moment, so the database is always saved whole; it starts again by itself.
- Own icon and logo in the add-on store, English option labels, and a link to the repository.

## 0.26.2

Data integrity fixes from the review:

- A deleted plan entry or recipe no longer passes its number on to the next new one. Before, a new plan entry could show as eaten ("Gegessen?") because the deleted one had been.
- Merging ingredients ("Zutaten") keeps what was left off under the old name: pantry staples ("Habe ich immer da"), ingredients unticked for a recipe on the list, freezer marks, and the link to a product of the Ernährungstagebuch.
- Tapping a plan entry onto the shopping list twice at once, or creating the same collection twice at once, no longer fails.
- The database is copied once when updating (the plan and recipes get the new numbering).

## 0.26.1

Security fixes from a review:

- Inside Home Assistant the add-on now answers only requests that come through Home Assistant (ingress), and the Ernährungstagebuch for the link. Other add-ons on the internal network could reach it directly before.
- Recipe links and their pictures are no longer fetched from addresses in your own network (Home Assistant itself, other add-ons, the router), also not after a redirect. Pages and pictures are limited to 5 MB, and a recipe picture is only kept if it is a picture.
- An odd answer of the model no longer breaks the shopping list: ingredients without a name are left out (with a warning), amounts like "1/2" or "1,5" are understood, unknown units and categories are emptied.
- Product pictures are only taken from Open Food Facts itself, without redirects.
- Requests to Claude give up after three minutes instead of ten.

## 0.26.0

- **With the Ernährungstagebuch** (the second add-on of this repository): if it is installed, the two find each other by themselves.
  - Planner: **Gegessen?** on every meal up to today records one portion in your food diary (for the Home Assistant user who taps it). Tap again, or "Rückgängig", to take it out. For entries without a recipe, or recipes without known kcal, the app asks for the kcal of a portion. The cooking mode has **Gegessen** at its last step.
  - Products now live in the Ernährungstagebuch: your products move there once, with their ingredient links, and products scanned in either app are available in both. The Produkte page works as before. Without the Ernährungstagebuch, nothing changes.
- The add-on now asks Home Assistant for the Supervisor API (`hassio_api`), only to find the Ernährungstagebuch.

## 0.25.1

- The Essensplaner now shows in the sidebar of every Home Assistant user, not only of administrators.

## 0.25.0

- Planner: entries without a recipe. "+" at a day → "Ohne Rezept" and type what there is, e.g. "Essen bei Oma" or "Pizza bestellen". A reminder that the day is taken: no servings, nothing on the shopping list, no nutrition. Text, day and meal slot can be changed via "⋮"; it is also shown in the HA plan sensors.
- Planner: "Liegt im Tiefkühler" in the "⋮" menu of a planned recipe marks ingredients that are in the freezer this time, e.g. Hackfleisch. They stay off the shopping list for this meal, show with a snowflake on the card, and are in the new sensor attribute `thaw`.
- Blueprint "Ans Auftauen erinnern" also reminds of the marked ingredients. Its option to always include meat and fish ("Immer an Fleisch und Fisch erinnern") is now off by default; re-import the blueprint to get the change, and turn the option on if you want the old behaviour.

## 0.24.0

- Produkte: scan the barcode of a product you buy (camera, photo of the barcode, or typing the number). Name, picture and nutrition per 100 g come from Open Food Facts; unknown products are read from photos of the front and the nutrition table, or typed in. New page "Produkte und Nährwerte" in Sammlungen.
- Link products to ingredients: after saving a product ("Für welche Zutaten?"), or by tapping an ingredient in a recipe. The linked product shows under the ingredient and counts in every recipe with that ingredient.
- Recipe nutrition is now calculated from the ingredients: your own products where linked, generic values for the rest. The recipe shows the basis ("Aus den Zutaten berechnet: 1 mit eigenem Produkt, 3 geschätzt"). Values stated by the recipe source stay until you link a product.
- The hint on the collections page also offers to fill in the ingredient values of older recipes ("… ohne vollständige Zeiten und Nährwerte").
- Products and their links are part of the backup file.

## 0.23.0

- Times and nutrition: recipes show working and total time and kcal, Eiweiß, Kohlenhydrate and Fett per serving. Imports take them from the recipe when it states them and estimate them otherwise ("geschätzt"). The total time is also on the recipe cards; the editor has fields for all of them.
- Older recipes: "Zeiten und Nährwerte ermitteln" in the recipe, or "Ermitteln" in the hint on the collections page for all at once (in the background).
- Kochmodus: a time range like "10–15 Minuten" offers both timers; running timers can be changed by −1, +1 or +5 minutes.
- Kochmodus: the ingredient list stays open when going to the next or previous step.
- "Sichern und wiederherstellen": the button "Aus Datei wiederherstellen" shows its text again.

## 0.22.0

- Cooking timers survive closing the cooking mode or reloading the app: they show in a strip at the top and ring even if they ended while the app was closed.
- Shopping list: when one recipe needs an amount and another the same ingredient "nach Belieben", the row shows both, e.g. "1 Bund + n.B." (also in the HA to-do list).
- Two automation blueprints: "Was gibt es heute?" (morning notification with today's meals) and "Ans Auftauen erinnern" (evening reminder of tomorrow's frozen ingredients). Import links in the documentation.
- The plan sensors have new attributes `frozen` and `meat_fish` with the ingredients of the categories "Tiefkühl" and "Fleisch & Fisch".

## 0.21.0

- Shopping list in store order: fruit and vegetables first, then bread, dry goods, tins, spices and drinks, with meat, dairy and frozen goods at the end.
- Spoons are folded into the other unit of a row: Milch 100 ml + 2 EL shows "130 ml", Butter 50 g + 2 EL shows "80 g".
- Items you often add by hand appear as chips under the list; one tap puts them back on.
- Planner: choose Frühstück, Mittag or Abend for a meal; a day lists them in that order.
- "Was kochen wir?": "Andere Vorschläge" shows the next ones, tag chips narrow them down (e.g. "schnell").
- Notes on a recipe ("Notiz hinzufügen"), shown in the recipe and in Kochmodus; included in the backup.
- Kochmodus: "Timer 20 Min." for times in a step; timers keep running across steps and ring at the end.
- Import from photos or screenshots ("Foto oder Screenshot"), up to four images, e.g. a cookbook page.
- Links shared to Home Assistant show up as running imports in the app too; imports interrupted by a restart report it instead of vanishing.
- New sensors `sensor.essensplaner_heute` and `sensor.essensplaner_morgen` with the planned meals, for dashboards, voice and automations (option `plan_sensors`).
- Preparation hints such as "gewürfelt" are moved out of the variant of older recipes, so they no longer appear on the shopping list.
- Missing recipe pictures fall back to the placeholder; the add-on log says which Instagram login is in use.

## 0.20.0

- Imports run in the background: the dialog closes at once, a message reports "„…“ importiert." with "Ansehen", or why it failed with "Nochmal". A link that is already saved asks before importing it twice.
- Imports keep recipes with only one or two ingredients and links that redirect to another page, with a hint to check them; Instagram fetches no longer hang for minutes.
- "Was brauchst du?": before a recipe goes on the shopping list, untick what you still have at home. Change it later under "Für N Rezepte".
- Pantry: mark ingredients as "Habe ich immer da" (salt, oil, …); they stay off the list and appear as "Vorrat prüfen". Listed under "Zutaten und Vorrat".
- Plan a recipe on several days at once, optionally as Meal Prep: cook once on the first day, leftovers on the others, shopped for once.
- Planner: ⋮ on a meal to move it to another day or change its servings; "Vorwoche übernehmen" for an empty week; "Was kochen wir?" suggests well rated recipes not cooked for a while.
- Kochmodus: one step at a time in large type; the screen stays on.
- Tags ("Schlagwörter") besides the collection, with filter chips and search.
- Ingredients: "Sorte" (e.g. light, goes on the list) and "Zubereitung" (e.g. gewürfelt, only in the recipe) are separate fields; new imports fill them separately.
- Ingredient suggestions also find synonyms such as Möhre / Karotte.
- "Sichern und wiederherstellen": all recipes with photos as one file, and restore from such a file.

## 0.19.0

- Safer updates of the database: before an update changes it, the add-on saves a copy (`meal_planner.db.before-vN.bak` in the add-on's data folder).

## 0.18.0

- More reliable updates: the add-on's libraries are installed in tested versions instead of the newest of the day.

## 0.17.0

- Recipe view: change the servings with − and + to recalculate the amounts; "Einplanen" and "Einkaufsliste" take the servings shown.

## 0.16.0

- "Zutaten zusammenführen" suggests names that probably mean the same ingredient, e.g. "Zwiebel" and "Zwiebeln" or "Knoblauch" and "Knoblauchzehen"; merge with one tap or hide the suggestion.

## 0.15.0

- Imported recipes that don't state their servings are marked "Portionen geschätzt" until you check them in the editor.

## 0.14.0

- Sort a collection by newest, A–Z, best rated, last cooked or "Lange nicht gekocht", and filter to recipes with 4 or 5 stars. The choice is remembered on the device.

## 0.13.0

- Add your own photo to a recipe in the editor (camera or gallery), or replace or remove the imported picture.

## 0.12.0

- The shopping list can appear as a to-do list in Home Assistant (new option `todo_entity`): use it in the HA app, on dashboards, in widgets and by voice with Assist. Checking off and adding items works in both directions.

## 0.11.0

- Shopping list: change the servings to buy for each recipe with − and + under "Für N Rezepte"; amounts are recalculated (the planner keeps its servings).
- Shopping list: notes from the recipes appear under the item, e.g. "light" under Schmelzkäse, so the right product ends up in the cart.

## 0.10.0

- Instagram imports keep working when Instagram changes: the add-on updates its Instagram download tool (yt-dlp) at start and once a day. New option `update_ytdlp` (on by default) to switch this off.

## 0.9.0

- Redesigned recipe view: large picture; servings, collection and link to the original at a glance; ingredients as a table; numbered steps. **Einplanen** and **Einkaufsliste** stay visible at the bottom.
- On phones, dialogs open as a full-width sheet from the bottom.
- Planner: more compact days with a "Heute" badge, an "Einkaufsliste" / "Auf der Liste" toggle on every meal, and a link back to the current week.
- Removing a meal from the plan can be undone.
- Recipes are now deleted in the editor instead of via a button on every card.
- Recipes without a picture show their first letter on a color of their own.
- Confirmations and messages appear inside the app instead of as browser pop-ups.

## 0.8.0

- New look matching Home Assistant: colors and light/dark mode follow the theme set in Home Assistant, and switching themes takes effect immediately.
- Icons as in Home Assistant instead of emojis, larger buttons, navigation with icons.
- Shopping list: large round checks on the left, quantities right-aligned, the field for new items stays visible above the navigation.
- Planner: today is highlighted, "+" sits directly in each day's header.
- Recipe editor: ingredient name on its own line so it stays readable.

## 0.7.0

- Import links from other apps (e.g. Instagram) via Share → "Home Assistant" in the Companion app. The result appears as a notification in Home Assistant.

## 0.6.0

- Rate recipes with 1–5 stars; the rating is shown on the recipe cards.

## 0.5.0

- New page "Zutaten zusammenführen" (under Sammlungen): unify or rename differently named ingredients across all recipes.

## 0.4.0

- Imports reuse ingredient names that already exist; variants such as "light" go into the note.
- Shopping list: the same ingredient in different units is one row ("50 g + 2 EL") with one check.

## 0.3.1

- Pick the collection in the import dialog and the editor from a list of all collections, or create a new one.

## 0.3.0

- Plan recipes directly from the collections (today up to two weeks ahead).
- New tab order: Sammlungen, Planer, Einkaufsliste; the app starts on Sammlungen.

## 0.2.2

- Fixed: imports aborted after 8 seconds with "Keine Verbindung zu Home Assistant"; they may now take up to 5 minutes.

## 0.2.1

- Fixed: imports failed with newer Claude models with error 400 (`tool_choice`).

## 0.2.0

- New option `instagram_sessionid`: Instagram login via the session ID instead of a cookie file.
- Clear error message when the Instagram login is missing or has expired.

## 0.1.0

- First version: import recipes from Instagram links, recipe web pages or pasted text (Claude turns them into German recipes); enter and edit recipes by hand.
- Collections with a tile overview and search across titles and ingredients.
- Weekly planner; put single meals or the whole week on the shopping list.
- Shopping list sorted by supermarket section, usable on several phones at once and without reception.
- Own "Essensplaner" entry in the Home Assistant sidebar.
