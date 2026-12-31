# Changelog

## 0.19.0

### Features

- Past days that kept the kcal goal are green: the ring in the week, the bar in „Deine Woche“, and the kcal display of the day in Übersicht and Tagebuch. A day counts from 80 % of the goal on, so days that were hardly filled in don't turn green.
- Picking an Open Food Facts result in „Eintragen“ is faster: the product is saved from what the search found, and a slow picture no longer holds it up. The picture is added as soon as it arrives, also to what was entered meanwhile. Saving a scanned product no longer waits for a slow picture either.

### Fixes

- Entries and barcodes saved when the app was first opened on a phone without a connection are now sent once Home Assistant can be reached; before, they stayed on the phone. Entries left over from such a start are sent too.
- With the phone's storage full, changes are no longer lost while the app says „gespeichert“: they are sent as usual, and without a connection the app says when a change is only kept until it is closed.
- A barcode scanned offline is no longer lost when its product has no kcal: it stays in the Tagebuch as „Ohne kcal: ergänzen“ and is entered with its amount and time once the kcal are added.
- A barcode scanned offline is looked up only once when the app is open in two tabs, is no longer entered if you discard it meanwhile, and isn't reported as „Offline“ when only Open Food Facts is slow.
- Scanning, searching or saving a product no longer reports „Keine Verbindung zu Home Assistant“ when only Open Food Facts is slow; the message names Open Food Facts.
- When Home Assistant refuses a change, „Nicht gespeichert“ stays visible instead of being covered by „eingetragen“, „gelöscht“ or „Gespeichert“.
- When Home Assistant answers with an error, Übersicht, Tagebuch and Bericht show that error instead of „Keine Verbindung“ or a day that isn't on the phone, and the „Offline“ line goes away as soon as it answers.
- „+“ (Noch einmal eintragen) on something that can't be entered as before (its portion was removed, it has no kcal, or the recipe has no weight any more) opens the amount form instead of showing an entry that was never saved.
- The kcal and macros are the same everywhere: while entering, in Übersicht, Tagebuch and „Deine Woche“, in the Home Assistant sensors, and before and after an entry is sent. „noch -0 g“, „Zu viel 0 kcal“ and a red bar at „70 / 70 g“ no longer appear.
- Bericht: body values changed, deleted or undone offline show the right change, latest value and progress, undone values no longer come back, and saving one no longer fails now and then. „Rückgängig“ that comes too late says so.
- An entry for another day, also from „Gegessen?“ in the Essensplaner, gets a time inside its meal when „Mittag ab“ or „Abend ab“ were changed.
- Changing an entry says correctly where its recipe is from: „Eigenes Rezept“, „Rezept von <Name>“ or „Aus dem Essensplaner“.
- On phones, the title of a recipe stands below its picture and buttons, over the full width. The hint in the selection bar of the Tagebuch is now „Antippen“, so it is no longer cut off.
- Messages in a sheet sit above its buttons instead of covering them, stay visible when the sheet is drawn again, opened or closed, and in long forms show directly above „Speichern“.
- In long forms, the field you type in is no longer hidden behind the buttons at the bottom and keeps the cursor when the sheet is drawn again. Very long words in the title of a sheet break onto the next line.
- A double tap on a button counts as one tap, also when Home Assistant answers very quickly.
- Two people changing the same thing at the same moment (saving the same product, deleting a product or recipe someone else is using, moving products over from the Essensplaner) no longer causes errors, duplicates or stray data, and nobody has to wait for the Essensplaner's answer to someone else's change.
- The Home Assistant sensors no longer miss a change for up to 10 minutes when it was made at the moment they were checked.
- Restoring a backup file in which „Abend ab“ isn't later than „Mittag ab“ uses the default times for the two; everything else is restored as before.
- A connection that breaks off while an answer arrives counts as offline instead of showing English browser text, and a single waiting change is called „1 Änderung wartet“.
- Screen readers and the keyboard continue at the heading when a sheet opens from another one.
- Internal: updated Python packages (anthropic, fastapi) and shared code for both add-ons.

## 0.18.1

- Picking an Open Food Facts result in „Eintragen“ no longer looks stuck: while the product and its picture load, the row shows a spinner. The same goes for „Speichern“ in the product form and „Aus Datei wiederherstellen“, which can no longer be started twice at once. Screen readers hear „Lädt …“.
- What is in progress shows the same spinner instead of the clock: „Suche bei Open Food Facts …“, „Werte werden geschätzt …“ and the barcode and photo messages. The clock now only marks entries not sent yet.

## 0.18.0

- Changing „Mittag ab“ or „Abend ab“ in the Profil now moves the existing entries to the meal the new times give, on all days. Entries you put into another meal yourself (with a meal's „+“, by choosing the meal, with „Verschieben“) stay where they are. The message says how many moved („Profil gespeichert · 3 Einträge neu zugeordnet“), and „Rückgängig“ puts them back while keeping the new times.

## 0.17.0

- „Eintragen“ now also shows what you entered at your other meals: with an empty search, „Kürzlich eingetragen · andere Mahlzeiten“ follows the meal's own list (up to 10 products and recipes, with the last amount). **+** enters one at once in the meal you are adding to; „Rückgängig“ takes it back. Works offline too.
- When picking an ingredient for a recipe, the empty search now shows the products you entered recently („Kürzlich eingetragen“).

## 0.16.1

- After reloading the page without a connection, changes still waiting are now sent as soon as Home Assistant is reachable again, instead of up to 15 s later („Noch nicht übertragen“); a parked barcode is no longer looked up twice when two syncs run at once.
- Bericht: tapping „Rückgängig“ offline for a body value saved or moved to a day before the shown period now undoes it once Home Assistant is reachable, also after the page was reloaded.
- A refused weight or waist value now keeps its „Nicht gespeichert“ message instead of being covered by „gespeichert“.
- A refresh in the background no longer takes the keyboard away from the product filter when typing started while it loaded.
- A server error while refreshing data in the background (e.g. Produkte showing the copy on the phone, or reloading days after a refused change) no longer pops up as an error message; the copy stays.
- After a week fails to load, the Übersicht's week note and the week strip's day labels say the days couldn't be loaded instead of „nicht auf dem Handy gespeichert“.
- When a portion chosen as Einheit is deleted in „Produkt bearbeiten“, the amount form goes back to the default amount instead of turning e.g. „2 Scheiben“ into „2 g“.
- The Tagebuch's selection bar now says „Einträge antippen“ before anything is picked, then „1 Eintrag“ / „3 Einträge“, on one line instead of „0 ausgewählt“ wrapped over two lines.

## 0.16.0

- In the Tagebuch, swipe an entry to the left to delete it at once: the row follows the finger over a red „Löschen“, and „Rückgängig“ in the message brings it back. A short or vertical swipe changes nothing; tapping the entry still opens it with „Löschen“. Works offline too.

## 0.15.8

- The round „+“ button („Mahlzeit eintragen“) in the Tagebuch now stays visible while scrolling down instead of disappearing.

## 0.15.7

- The Ernährungstagebuch starts again after updating from 0.12.0 or 0.13.0, instead of stopping at every start with „no such column: bls_code“; the general foods those versions added now get corrected values too, unless you changed them.

## 0.15.6

- Removing the kcal from a product that own recipes use is now refused with a message naming the recipes, instead of silently lowering their kcal.
- An entry of an Essensplaner recipe made offline is no longer lost when the recipe is deleted in the Essensplaner before the phone syncs; it is kept with the values the phone showed.
- Online, days more than 62 days ago show their entries again in the Tagebuch, the Übersicht and „Von einem anderen Tag kopieren“, instead of an empty day with the notice „nicht auf dem Handy gespeichert“.
- A barcode scanned offline whose Open Food Facts data can't be used is now marked „Nicht gefunden: antippen zum Anlegen“ instead of waiting forever, and the barcodes parked after it are entered again.
- Undoing a body value (Bericht → Gewicht, Hüfte, Taille) offline now takes effect at once and survives a reload; for a day before the shown period a notice says the undo waits for Home Assistant. Undo now restores the right earlier value even when the change had to be sent twice.
- „Produkt bearbeiten“ in the amount form: what you typed (Menge, Einheit, Mahlzeit, Uhrzeit) is kept when you come back, a double tap no longer opens the product twice, and a product deleted in the meantime now says so instead of asking to complete it.
- Offline, days not on the phone now show a dashed ring and bar in the week strip and the „Deine Woche“ chart, labelled „nicht auf dem Handy gespeichert“, instead of looking like days with nothing eaten.
- A server error while loading a day no longer shows „Dieser Tag ist nicht auf dem Handy gespeichert“: Tagebuch, Übersicht and „Von einem anderen Tag kopieren“ now say the day couldn't be loaded and why, and changes waiting at start are still sent right away.
- The Home Assistant sensors now publish at most once every 2 seconds after changes, so a burst of taps no longer sends an update per change.
- A temporary error from the Supervisor no longer switches the sensors from MQTT to plain states.
- The „Sichern und wiederherstellen“ dialog now says that a restore doesn't add entries that already exist here, including another person's entries.
- „Von einem anderen Tag kopieren“ now reads „1 Eintrag“ for a day with one entry, instead of „1 Einträge“.

## 0.15.5

- Moving a value in the Bericht to another day no longer deletes the original when the new value is refused: the value is checked on the phone first („Gewicht muss zwischen 20 und 400 kg liegen.“), and the move is saved as one change.
- „Rückgängig“ after moving or entering a body value onto a day outside the shown period now puts back that day's earlier value instead of deleting it, also offline.
- An entry made offline, or an amount changed offline, is no longer lost when its product or own recipe was deleted on another device before the sync: it is saved with the values the phone had, like entries of deleted products.
- Barcodes saved offline are no longer marked „Nicht gefunden“ when Open Food Facts is busy (too many lookups in a minute) or the add-on has an error; they are looked up again at the next sync.
- Offline, the Übersicht of a day that isn't stored on the phone now says so, as the Tagebuch does, and „Deine Woche“ no longer shows sums that count unloaded days as 0 kcal.
- A product without kcal can no longer be entered: the form says the kcal are missing and offers „Produkt bearbeiten“, and „Zutaten einzeln eintragen“ marks such an ingredient „ohne kcal“ instead of the entry being accepted and then disappearing.
- Invalid photo, barcode or estimate requests and attempts without an API key no longer count towards the daily Claude limit.
- Inside Home Assistant, a request without a signed-in user is now refused everywhere, also for the product search, deleting a product, the Essensplaner's recipes and KI-Nutzung.
- In Profil → „Ziele pro Tag“, 0 now means no goal for kcal as well as Fett, Kohlenhydrate and Eiweiß, instead of the unclear „Ungültige Eingabe: Ziele kcal“; goals of 0 saved before are turned into no goal, and the HA sensors no longer show a goal of 0.
- „Von einem anderen Tag kopieren“ no longer accepts the day being shown as the source: it says „Das ist der Tag, in den kopiert wird.“ and „Kopieren“ stays disabled, so a day can't be doubled by mistake.
- Moving or copying entries with the „Tag“ field cleared now says „Bitte einen Tag wählen.“ instead of doing nothing, and clearing „Von“ in „Von einem anderen Tag kopieren“ now disables „Kopieren“ instead of copying the day shown before.
- A recipe made only of items without a product no longer shows „pro Portion ( g)“ and „zusammen 0 g“; it shows the kcal only.
- Profil now always shows „KI-Nutzung und Kosten“, so past Claude calls and costs stay visible after the API key is removed.
- The hint for a mistyped barcode now names every accepted length (8, 12, 13 oder 14 Stellen) instead of only 8 or 13.
- Documentation: body values entered offline show in the Bericht at once, marked „Noch nicht übertragen“ until they are sent; restoring another person's backup on the same installation adds none of their diary entries, only measurements, own recipes and the profile.

## 0.15.4

- When Claude, Open Food Facts or the Essensplaner can't be reached, the app shows the add-on's message (e.g. "Der Essensplaner ist gerade nicht erreichbar.") instead of "Offline". Entries waiting to be sent keep waiting without the app going offline, and barcodes scanned offline are no longer marked "Nicht gefunden" when Open Food Facts is down.

## 0.15.3

- Internal: the code of "Eintragen" is split into the add dialog with its search and the entry forms (amount, ingredients one by one, Schnelleintrag; review FE-18). Nothing changes in the app.

## 0.15.2

- A phone shared by two Home Assistant users: the app asks Home Assistant whose it is before it shows the copy on the phone or sends changes made offline, so one person's changes no longer go into the other's diary. The copy of the other person is removed from the phone; their changes not sent yet stay until they open the app again.
- Bericht: a weight, hip or waist entered offline shows at once in the card, the chart and the list, marked as not sent yet.
- A change that went out while a sheet was open shows once the sheet closes, also with "Abbrechen".
- Undoing a deletion the server refuses (the meal was entered again via "Gegessen?" meanwhile) no longer leaves the entry on the phone.
- Two tabs of the app open at the same time no longer lose a change made offline.
- The heart of a favourite changes only once it is saved; a row from Open Food Facts or the Bundeslebensmittelschlüssel and "Speichern" of a product or recipe can be tapped again after a failure.
- An expired Home Assistant session says so, with "Neu laden", instead of looking like a dead spot.

## 0.15.1

- Errors of Claude (package and barcode photos, estimated values) and of Open Food Facts show a short German message instead of technical text; the details are in the add-on's log.
- A restore that fails partway leaves no pictures behind; pictures are written whole or not at all.
- One person's Claude action no longer holds up everyone else's while it is counted.

## 0.15.0

- One look with the Essensplaner: both apps now build their pages from the same parts, so the day, the menus, the products page, "KI-Nutzung und Kosten" and the offline notices look and work the same.
- Meals are called Frühstück, Mittag and Abend, as in the Essensplaner. Profil says "Mittag ab" and "Abend ab". Sensors and automations are not affected.
- The day on top: "Heute", "Gestern" or the weekday in bold, the date under it, a date picker, and "Zu heute" when another day is shown.
- Favourites are a heart (it was a star), on the recipe and in the amount form.
- The recipe: the heart, the pencil (your own recipes) and ✕ at the top; "Löschen" is in the editor.
- "Rezept hinzufügen" is the floating "+" on the recipes page; the recipe search is always there.
- "Auswählen" in the diary has its own icon instead of the pencil.
- The products page matches the Essensplaner's: your own products first, "Allgemeine Lebensmittel" folded below.
- "Keine Verbindung" has a "Neu laden" button; a day not stored on the phone is marked as offline.
- The report: kind and period as chips, an error of the quick entry shown in place, and undo after a quick entry.
- Accessibility: larger tap areas for small links and buttons, warning text easier to read.

## 0.14.1

- Numbers with a thousands point are read as such: "1.500" g is 1500 g, not 1.5 g ("1,5" and "1.5" stay 1.5). This holds for amounts, quick entries, profile goals and weights, measurements in Bericht and product values.
- Internal: the product pictures, saving products, the German error messages for wrong input and the loop that keeps the sensors in Home Assistant are now the same code in both add-ons; the diary's bulk changes, recipes following a changed product and the backup restore moved out of the routes into services.

## 0.13.2

- The picture of a recipe that is not shared is shown only to its owner, and to whoever has it in their diary.
- Security hardening: the Essensplaner's recipe pictures are passed on only as pictures, every page carries a Content-Security-Policy, and requests have a size limit (a restore up to 256 MB, anything else 32 MB).

## 0.13.1

- An entry or measurement that Home Assistant answers with an error for a moment stays on the phone and is sent again later; before, it was dropped with "Nicht gespeichert".
- A diary left open overnight moves on to the new day, so nothing is entered on yesterday by mistake.
- Corrected values and new general foods now reach existing installations too, at the next start of the add-on. General foods you edited or deleted stay as you left them.
- "Von einem anderen Tag kopieren" copies the day you picked last, and the tabs of the add dialog no longer show the results of the tab tapped before.
- Without a connection, the Open Food Facts search no longer spins forever.
- A request without a logged-in Home Assistant user is refused instead of landing in a shared diary.

## 0.13.0

- Search also looks in the whole Bundeslebensmittelschlüssel, the German food table with over 7,000 foods and dishes (Gulasch, Erbsensuppe, Pizza Margherita, …). When few of your products match, they appear below them under "Bundeslebensmittelschlüssel". Picking one makes it a product, found among your own from then on.
- Cooked variants ("Broccoli gekocht") appear only when you type the way of cooking.
- Open Food Facts searches by itself only when your products and the food table together have few matches.
- The values follow the BLS erratum: 411 foods had a few kcal too many (Honig 298 instead of 305 kcal, a few breads and beans 1–4 kcal less), and Sardelle roh with the dishes made from it is left out until the Max Rubner-Institut corrects its fat.

## 0.12.0

- 168 general foods without barcode come with the add-on: fruit, vegetables, potatoes, bread, grains, meat, fish, dairy, nuts and kitchen staples like passierte Tomaten or Kokosmilch. Their values are from the Bundeslebensmittelschlüssel, the German food table of the Max Rubner-Institut, and each has the weight of a piece where it has one. Search finds them like your own products ("allgemein"), also by their other names ("Porree", "Karotte", "Hüttenkäse"), and one with a piece weight starts at "1 Stück". Under Profil → Produkte they are folded under "Allgemeine Lebensmittel".
- One search: when your products have few matches, Open Food Facts is searched by itself after a short pause in typing, and its products appear below your own. With enough own matches, "Bei Open Food Facts suchen" searches on a tap as before.
- Search lists the name you typed first, then names starting with it ("Lauch/Porree" before "Knoblauch"), and finds the singular when you type the plural ("Tomaten" finds "Tomate"), also without connection.
- Open Food Facts' limits are kept: at most 6 searches a minute by themselves, 10 in all, and 15 product reads, as its documentation asks. Too many gives a short note instead of an error.

## 0.11.1

- A new recipe shows "0 kcal – Noch keine Zutaten." instead of an empty box.
- The scanner says why there is no camera picture: Home Assistant opened over http (live scanning needs https), a browser that can't read barcodes live, or a camera that isn't allowed or is used by another app. Photo and typing the number work in all cases.

## 0.11.0

- "Zutaten einzeln eintragen" on a recipe: its ingredients for one portion, with amounts and units to change and ingredients to leave out; each becomes its own entry, the recipe stays as it is. "Rückgängig" removes them all.
- The recipe editor looks and works like the Essensplaner's: compact ingredient rows, "Zutat suchen", "Scannen" (by barcode) and "Ohne Produkt" under them, and no stand-in picture until a photo is chosen.
- The buttons at the bottom of sheets sit on the lower edge on phones.

## 0.10.0

- Own recipes can have a picture ("Foto" in the editor); entries of the recipe show it.
- Own recipes can have items without product ("Ohne Produkt"): just a name and kcal, e.g. "Prise Salz" or "1 EL Öl", with how many.
- Recipes from the Essensplaner appear under "Kürzlich eingetragen", and "+" enters them again.
- Restoring a backup links meals recorded with "Gegessen?" to the Essensplaner's plan again, so they show as eaten there.

## 0.9.0

- Home Assistant downloads the add-on ready-built instead of building it on the device, so updates are faster.
- KI-Nutzung: calls through the Batch API (Essensplaner) are shown as "(Batch)" at half the price (shared code).

## 0.8.1

- KI-Nutzung: knows the Essensplaner's new purpose "Zutaten aufgeräumt" (shared code).
- Security: the image gets Alpine's latest fixes (OpenSSL, busybox, libxml2, SQLite) and no longer contains the unused tempio tool.

## 0.8.0

- Profil → "Sichern und wiederherstellen": download your diary with profile, goals, measurements, own recipes and favourites, plus all products with pictures, as one file, and restore it, e.g. on another installation. Restoring only adds what isn't there yet, to the person restoring.

## 0.7.11

- The Home Assistant sensors are only sent again after changes that affect them (entries, goals, weight), not after product edits, favourites or searches.
- "Last seen" of a person is kept up to date (once a day); a request without Home Assistant's user headers is logged as a warning.
- The database runs in WAL mode, so reading no longer waits while the add-on writes in the background; at start the log warns about references that point to deleted rows.
- Only the two newest database copies made before schema updates are kept, so Home Assistant backups no longer grow with every update.

## 0.7.10

- Diary: the add button moves out of the way while scrolling down and comes back when scrolling up.
- Saving the profile without a connection says so; the entries stay in the form.
- The colors of messages, the placeholder pictures and the delete buttons follow the Home Assistant theme; messages are dark in a light theme and light in a dark one.
- In the iOS app the bottom bar keeps clear of the home indicator inside Home Assistant.
- On the phone keyboard, the enter key of search and input fields says what it does (search, done).

## 0.7.9

- The add-on is built on a fixed release of Home Assistant's Python image instead of one that changes without notice; a weekly check reports newer releases and known vulnerabilities in the image.
- Code cleanups found by the new linter; no change in behaviour.
- The repository has a licence (MIT).

## 0.7.8

- The model option may stay empty, and is empty in new installations: the add-on then uses its recommended model and moves on with updates. Installations that kept the old default follow it too. If Anthropic no longer knows the model entered, the add-on uses its default and KI-Nutzung says to change the option, instead of every Claude call failing.
- Open Food Facts: a product or search asked again within 15 minutes is answered from memory. More than 10 searches a minute get "Open Food Facts erlaubt nur 10 Suchen pro Minute" with the wait, instead of a refusal from Open Food Facts.
- Tests: the Claude calls run through the real Anthropic SDK against recorded answers, and deprecated calls fail the tests.

## 0.7.7

- The health check that lets Home Assistant restart a stuck add-on now comes from the image itself (Docker's health check) instead of the outdated `watchdog` setting. It works as before when the add-on's watchdog is switched on.

## 0.7.6

- Fixes 0.7.4: the app again sees what Home Assistant passes to it (its access token and the time zone). Without them it didn't find the Essensplaner, didn't publish its sensors, ignored the ingress-only check, and counted days in UTC.
- The phone's back gesture closes an open sheet or question instead of leaving the app, and leaves Produkte or KI-Nutzung for the tab it belongs to.
- A page left open during an add-on update says "Das Add-on wurde aktualisiert" and offers "Neu laden".
- The barcode scanner turns the camera off while the app is in the background and back on when you return.
- Dialogs are named after their heading for screen readers and start there instead of on their first button.
- The tabs Suche, Favoriten and Rezepte in the add dialog tell screen readers which one is selected.

## 0.7.5

- When a product's piece, package or portion weight changes, the recipes using it are weighed anew. If a portion they used is removed, those recipe items keep their grams as an amount in g.
- An Essensplaner recipe can only be entered in portions; another unit is refused instead of being counted as portions.
- Photos reach Claude with their real picture type (JPEG, PNG, GIF or WebP) instead of always as JPEG; anything else is refused in German. Errors from Claude (wrong API key, quota used up, unknown model) are shown in German.
- Odd data from Open Food Facts, from Claude's answers and from the Essensplaner is repaired where possible (overlong names cut, numbers out of range dropped) or refused with a German message instead of an error.

## 0.7.4

- Built on Home Assistant's own Python base image (Python 3.14) instead of a plain Python image, with an AppArmor profile that confines the add-on. The store shows a better security rating. Nothing changes in the app.
- If the add-on doesn't start after this update, its log names what AppArmor denied; please report it.

## 0.7.3

- With the Mosquitto add-on installed, each person's sensors are real entities of a device "Ernährung <name>": they can be renamed, put in an area or hidden, and are there right after Home Assistant restarts. Their entity ids stay, so automations and the blueprint keep working. Without Mosquitto nothing changes.

## 0.7.2

- New option "Protokoll-Stufe" (log level). By default the add-on log no longer lists every single request; with `debug` it does again.
- The sensors for kcal, protein, carbs and fat today count as daily sums in Home Assistant's statistics (they start again at midnight), so the history shows one sum per day.

## 0.7.1

More robust in the background:

- Finding the Essensplaner no longer makes other requests wait while Home Assistant is asked.
- An unexpected answer from the Essensplaner gives a German error message instead of a server error.
- An unreadable add-on configuration is named in the log.

## 0.7.0

- New page **KI-Nutzung** under Profil: every call to Claude with its purpose, model, tokens and estimated cost at Anthropic's list price, and the totals per month, for the whole add-on.
- Estimating a generic food and reading a barcode from a photo now use a cheaper model, set by the new option `model_simple` (default `claude-haiku-5-5`, about a twentieth of Sonnet's price). Package photos stay on `model`. If you had set `model` to another model and want it for everything, clear `model_simple`.
- Calls to Claude are cheaper and faster: the model no longer thinks before answering, and the effort is set per task (medium for package photos, low for the rest).

## 0.6.7

Limits for requests to Claude, so the API key can't be used up by accident:

- Each person can make at most 10 requests to Claude a minute and 50 a day (reading a package or a barcode, estimating a food). The new option "Claude-Anfragen pro Person und Tag" changes the daily limit; 0 turns it off.
- At most four requests run at once. The app stays responsive while Claude is slow.

## 0.6.6

Inside work, nothing changes in the app:

- The code is split into smaller parts (one per area), and the parts both add-ons need are kept the same in both, checked by the tests.
- Open Food Facts sees one name for both add-ons when it is asked for a product.

## 0.6.5

Small things that make the app nicer to use:

- A new entry from the amount form can be undone ("Rückgängig"), like one entered again with "+".
- Portions read "2 × Scheibe (80 g)" instead of "2 Scheibe (80 g)", and packages "2 Packungen".
- The recipe and product filters keep the text and the keyboard while fresh data arrives in the background.
- A new tab opens at the top. A page that takes longer than a moment shows "Lädt …". If loading fails, the page says why and offers "Neu laden" instead of staying empty.
- Small buttons and chips are easier to hit: each reacts to at least 44 × 44 px.

## 0.6.4

- Every Python package of the add-on, including the ones the direct dependencies pull in, is now installed at a fixed, tested version and checked against its known hash. Before, each update installed whatever was newest that day for all but the direct dependencies.

## 0.6.3

Fits Home Assistant better:

- After Home Assistant restarts, the sensors are back within a minute (before: up to ten minutes), and they switch to the new day at midnight.
- Home Assistant restarts the add-on if it stops answering (watchdog).
- Backups stop the add-on for a moment, so the database is always saved whole; it starts again by itself.
- Own icon and logo in the add-on store, English option labels, and a link to the repository.

## 0.6.2

Data integrity fixes from the review:

- **Changed on another phone:** a change made offline is no longer saved over a newer change from another device, and an entry deleted elsewhere doesn't come back. The app says "Nicht gespeichert: Der Eintrag wurde inzwischen auf einem anderen Gerät geändert." and shows the newer state.
- **Gegessen?** records a meal only once, also on a double tap or when the Essensplaner tries again. Doubles recorded so far are removed when updating (the first one stays).
- A deleted product or recipe no longer passes its number on to the next new one, so the Essensplaner's links never point to the wrong product.
- Switching the sensors on twice at once, or two persons with the same name, no longer fail.

## 0.6.1

Security fixes from a review:

- Inside Home Assistant the add-on now answers only requests that come through Home Assistant (ingress), and the Essensplaner for the link. Before, another add-on on the internal network could have sent made-up user headers and read or changed someone's diary.
- Product pictures are only taken from Open Food Facts itself (not from look-alike names), without redirects and at most 5 MB.
- Requests to Claude give up after three minutes instead of ten.

## 0.6.0

- **Sensors in Home Assistant:** in Profil, "Meine Werte als Sensoren" makes six sensors of your day: `sensor.ernaehrung_<name>_kcal_heute` (with goal and remaining as attributes), `_kcal_uebrig`, `_eiweiss_heute`, `_kohlenhydrate_heute`, `_fett_heute` and `_gewicht` (latest weight, with BMI). They are off by default, since every Home Assistant user can see sensors; switching them off removes them. They update right after each change and every ten minutes (for the new day).
- **Blueprint "Ans Eintragen erinnern":** an evening notification (default 20:00) when less than a threshold (default 800 kcal) was entered today. Import link in the documentation.
- The add-on now asks Home Assistant for its API (`homeassistant_api`), only to write these sensors.

## 0.5.0

- **With the Essensplaner** (the first add-on of this repository): if it is installed, the two find each other by themselves.
  - **Gegessen?** in the Essensplaner's planner (and at the end of its cooking mode) records one portion of the planned recipe in your diary, with its nutrition.
  - **Rezepte** and the add dialog list the Essensplaner's recipes with kcal per portion ("Aus dem Essensplaner"). They are entered in portions.
  - The Essensplaner uses the products of the Ernährungstagebuch: its own products move here once (a product with the same EAN is kept as it is here).
  - Profil shows whether the Essensplaner is connected.
- The add-on now asks Home Assistant for the Supervisor API (`hassio_api`), only to find the Essensplaner.

## 0.4.0

- **Offline:** the diary keeps working without connection to Home Assistant, e.g. in the canteen or on the train. The app keeps your last two weeks, products, recipes, favourites and recent items on the phone. Entering, changing, moving, copying and deleting work offline and are sent once Home Assistant is reachable again; sums, Übersicht and the week strip are up to date meanwhile.
- A line on top says "Offline" and how many changes are waiting; entries not sent yet show a clock.
- **Scanning offline:** a product already on the phone is found as usual. An unknown barcode is kept as "Unbekanntes Produkt (EAN …)" with its amount and entered from Open Food Facts as soon as there is a connection (or, if Open Food Facts doesn't know it, can be created from photos or by hand).
- Gewicht, Hüfte and Taille can be entered offline too; the Bericht lists them until they are sent.
- Open Food Facts search, estimating, reading photos, and changing products, recipes, sharing or the profile still need a connection.

## 0.3.0

- **Bericht** (new tab): Gewicht, Hüfte and Taille, one value per day. A card with the latest value; for the weight also the change since the start, a progress bar from start to target weight ("noch 4,6 kg bis zum Ziel") and the BMI with its class. "Heute" with − and + (0,1 kg or 0,5 cm) to enter today's value quickly.
- A chart over 1 Monat, 3 Monate, 6 Monate or 1 Jahr (the target weight as a dashed line) and the list of values with date, BMI and change. Tap a value to change its day or value, or to delete it; "+" adds one for another day. All with "Rückgängig".
- The start weight comes from the profile; without one, the first weight entered counts.
- **Produkte** moved from the bottom bar into **Profil** (to make room for Bericht).

## 0.2.0

- **Übersicht** (new tab): "Dein Tag" with a gauge of eaten against the kcal goal, bars for Fett, Kohlenhydrate and Eiweiß, and where the kcal come from (grams, kcal and share per macro, with "davon Zucker"). "Deine Woche" with a bar per day against the goal, a table per day (eaten / goal, difference, %) and the week: eaten, week goal (7 × day goal), left, reached and the average per day.
- **Week strip** on Übersicht and Tagebuch: Monday to Sunday with a ring per day for the share of the kcal goal, red when over. Tap a day to show it.
- **Tagebuch:** the card on top now shows per nutrient what is left ("noch 36 g") or over ("12 g zu viel").
- **Rezepte** (new tab): own recipes from products, e.g. "Milch mit Proteinpulver" or a casserole for five portions, with the values per portion. Optionally the weight when done, to enter grams of it. Recipes follow later corrections of their products.
- **Sharing:** a recipe is private until shared, with chosen persons or with everyone in this Home Assistant. Shared recipes show "von <Name>"; only the creator changes, shares or deletes them, the others can enter them, mark them as favourite and "Als eigenes Rezept kopieren".
- **Eintragen:** new tab "Rezepte" in the add dialog; recipes also show in the search, in "Kürzlich eingetragen" (with "+") and in the favourites. Entries keep the recipe's values when it is changed, unshared or deleted later.
- Fixed: an entry whose product was deleted could no longer be changed.

## 0.1.1

- The Ernährungstagebuch now shows in the sidebar of every Home Assistant user, not only of administrators. Each person still sees only their own diary.

## 0.1.0

First version of the Ernährungstagebuch (food diary), a separate add-on next to the Essensplaner.

- **Tagebuch:** one day at a time with Morgens, Mittags and Abends, each with its sum; eaten, left and the goal for kcal, Fett, Kohlenhydrate and Eiweiß on top. Days before and after, or any day from the calendar.
- **Eintragen:** search your products (what you eat often comes first), Open Food Facts by name, barcode scanning, or "allgemein schätzen" for foods without a package. "Kürzlich eingetragen" per meal with "+" to enter the same amount again, "Zuletzt gesucht", favourites, and Schnelleintrag (name and kcal only).
- Amounts in g, ml, portions of the product ("Scheibe (40 g)"), pieces or packages, with live kcal and macros. Each entry has a time; the meal follows from it (times set in the profile).
- **Ändern:** tap an entry to change or delete it. Select several to move, copy or delete them together, or copy a day or a meal from another day. All with "Rückgängig".
- **Produkte:** shared by everyone in this Home Assistant: scanning, Open Food Facts, photos of the package read by Claude, portion sizes. Diary entries keep the values they were entered with.
- **Personen:** each Home Assistant user has a private diary, goals and favourites.
