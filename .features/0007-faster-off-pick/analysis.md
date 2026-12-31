# Analysis: A faster Open Food Facts pick

Line references are to commit 4616df0 (the branch's base), checked against the code. The ones in `request.md` have moved a little: `pickOff` is now `add.js:248`, `saveProduct` `product-form.js:352`.

## Need

Tapping an Open Food Facts result in „Eintragen“ waits for two outside requests, one after the other:

1. `lookup_off` reads the product (`nutrition_tracker/app/routes/products.py:80`), although the search that listed it returned it moments before.
2. `jpeg_of` downloads its picture (`nutrition_tracker/app/catalog.py:136`), before anything is saved.

„Speichern“ of a scanned draft waits for the picture too (`meal_planner/app/routes/products.py:104`, `catalog.py:136`). So does a barcode parked offline (`nutrition_tracker/app/static/js/store.js:509`).

- **Who and how often:** everyone in the household who adds a product that isn't saved yet. Each product costs this once; after that it is an own product.
- **Already covered:** feature 0006 ([0098](../../.docs/decisions/0098-busy-state-on-slow-actions.md)) shows that the app is working, and named this as its own feature. The backlog doesn't rule it out.
- **Not known:** how the seconds split between lookup and picture. Nothing in the repository measures it (see "Measurement").

## Where it fits

No new screen, button, text or setting. The flows stay as they are and get shorter:

- **„Eintragen“ → Open Food Facts result:** the amount form opens after at most a short wait for the picture. The spinner of 0098 stays for what is left.
- **Product form, „Speichern“ / „Speichern und weiter“** (shared, both apps): the same short wait.
- **Slow picture:** the product shows the usual placeholder with its first letter (`productThumb`, `product-form.js:30`), as a product without picture does today. The picture is there the next time the page or day is loaded. No message, no jump in an open sheet.

## Architecture

### Part 1: save from the search's answer, kept on the server

The server already keeps every search answer for 15 minutes (`cached`, `shared/app/off.py:47`, `CACHE_S`). Search and lookup ask for the same fields (`OFF_FIELDS`, `off.py:163` and `:186`), and both build the draft with `off_draft` (`off.py:173`, `:200`). So the search's draft has every field the lookup gives, checked the same way.

- **`shared/app/off.py`:** a fresh search also stores each draft as the answer to `("lookup", ean)`. `lookup_off` then finds it without asking. A lookup answer that is still fresh isn't replaced, except a "not known" (`None`).
- **No route changes for this.** The app still sends only `{ean}`.
- **Fallback:** when the draft is gone (older than 15 minutes, add-on restarted, pushed out of the 500 kept answers), `lookup_off` asks as today.
- **Rate limits:** a pick after a search uses none of the 15 product reads a minute, so it also works when they are used up. The limit of 10 searches is unchanged.
- **Also affected:** a barcode scanned within 15 minutes of a search that listed it uses the search's data.

### Part 2: the answer doesn't wait for a slow picture

For a **new** product with an `image_url` and no own photo:

1. Check and insert the row without picture, in one `tx(immediate=True)` as BUG-070 does.
2. Start the download in a daemon thread and wait for it at most `PICTURE_WAIT` (proposed: 1.5 s).
3. Answer. If the picture made it, the answer has it, as today; else `image` is null and the download goes on until its deadline (from BUG-078).
4. When it arrives, one `tx(immediate=True)`: if the product still exists and still has no picture, `store_product_image` writes file and column. `write_picture` and its rollback (0085) are used unchanged.

Places:

- **`shared/app/product_data.py`** (next to `jpeg_of`, `:90`): the download with the short wait, and the late store. It takes an optional `stored(c, pid)` for what an add-on copies. Only the request that inserted the product downloads.
- **`nutrition_tracker/app/routes/products.py:75`** (`save_off_product`) and **`catalog.py:135`** (`insert_product`): use it.
- **`meal_planner/app/routes/products.py:99`** (`create_product`): use it. With the products in the tracker, the call passes through to it (`:101`) and gets the same short wait.
- **`PUT api/products/{id}` stays as it is.** The app never sends `image_url` for a saved product (`product-form.js:348`).
- **An own photo is still stored at once, with its errors** (`photo_bytes`).

### How a late picture reaches everything

- **Diary entries copy `image` when they are saved** (`nutrition_tracker/app/diary.py:96`), and so do recipe items (`recipes.py:64`). Entries are made seconds after a pick, and at once for a parked barcode (`store.js:524`), so some would keep no picture for good. The tracker's `stored` callback therefore sets `image` on `entries` and `recipe_items` with this `product_id` and no picture. That mirrors `delete_product` (`routes/products.py:203`). It leaves `entries.updated` alone, or a phone's waiting change would be refused with 409 (0045).
- **The phone (0041) needs no push.** The answer to the entry's own `PUT` replaces the phone's version (`settle`, `store.js:400`); every view loads its week again (`fetchRange`, `:182`), and the product list is refreshed by `cached`. Offline, the phone shows the placeholder until the next load.
- **Essensplaner with the tracker's products:** recipes read them from a list kept for 30 s (`TrackerProducts.TTL`, `tracker_bridge.py:74`), the products page asks every time. Nothing new crosses the link (0042).
- **Favourites, recent and searched items** read the product itself (`routes/favorites.py:69`).

### An add-on restart in between

The kept search drafts are lost, so the pick asks Open Food Facts. A picture still loading is lost, and the product stays without one. That is what already happens when a download fails; „Foto“ in the product form adds one. The window is a few seconds.

### Data and upgrade

None: no table, column, migration, `REFERENCES` or backup change. A backup made while a picture loads has the product without it.

## What this assumes from the `/bugfix` run (branch `bugfix/2026-12-30`)

| Bug | State | What it means here |
|---|---|---|
| BUG-070 | merged into the run | `save_off_product` checks and inserts in one `tx(immediate=True)`. Kept; the picture moves from before that transaction to after it. |
| BUG-085 | merged into the run | `product_here` prepares its own picture. Not touched: it never downloads. |
| BUG-078 | open, decided by the user | See below. |
| BUG-092 | open | Will make the transactions in `insert_product` and both `create_product`/`update_product` immediate: the same lines as part 2. |
| BUG-084 | being fixed | `save_bls_product`, directly below `save_off_product`. |

**BUG-078's decision:** the server's Open Food Facts work gets an overall deadline, the product is saved without a picture that misses it, and the app waits longer than that deadline. The feature builds on it:

- The deadline still limits the lookup in the fallback, and ends the download in the background.
- The app's longer wait stays. It is still needed for the lookup.
- What changes: the answer no longer waits until the deadline for the picture, and a picture that is late but within the deadline is added afterwards.

This feature doesn't replace BUG-078: without a recent search, the lookup can still be slow.

**Implementation should wait until the run is on `main`**, then rebase this branch before QA writes the tests. Likely conflicts otherwise: `save_off_product`, `insert_product`, the Essensplaner's `create_product`, `off_image`/`jpeg_of`, `ask_lookup`, and the tests next to `test_picking_an_open_food_facts_result_saves_it_once`.

**Note for the BUG-078 fixer:** its file names `pickOff` and `saveProduct` only. The same 20 s is also in `store.js:509` (a literal, for parked barcodes), the scan (`product-form.js:192`) and the search (`add.js:209`, whose server call has a 20 s timeout per read, `off.py:188`).

## Options considered

1. **Search draft kept on the server, picture with a short wait (chosen).** It reuses the existing cache, changes no API, and in the usual case the picture is there as today.
2. **The app sends the draft back.** It survives a restart and the 15 minutes. `ProductIn` and the picture host check would validate it, and `POST api/products` already accepts such data, so it opens no new hole. But it adds a second way in, and data labelled Open Food Facts would no longer be known to come from there (0044, 0057). The fallback covers the rare gap.
3. **Keep the lookup, only move the picture.** Smaller, but leaves an unnecessary request that can take up to 15 s and uses up a read.
4. **Don't wait for the picture at all.** The fastest answer, but the amount form and the products page would nearly always show the placeholder first, a visible step back when Open Food Facts is quick.
5. **Remember pictures still to load in a new column and retry after a restart.** A migration in both add-ons for a rare loss that a photo repairs.

Left out on purpose:

- retrying failed pictures;
- pushing a late picture into an open sheet;
- showing Open Food Facts' own picture address meanwhile;
- loading pictures ahead for results nobody picked;
- a faster search.

## Measurement

Not done here (no outside calls). Two checks on the real service, by hand and within its limits, would confirm the choices:

- **Time of lookup and of picture** for about 10 picks. If pictures usually take longer than 1.5 s, change `PICTURE_WAIT`.
- **Search draft against lookup draft** for about 10 EANs. The code asks for the same fields; whether Open Food Facts' search answers them all, and as up to date, can't be seen from the code. If `image_url` or `portions` are often missing, such drafts shouldn't be kept for the pick.

## Acceptance criteria

"Picture" means the download from Open Food Facts, stubbed in tests.

- **AC-1** After `GET api/products/off?text=…` listed an EAN, `POST api/products/off {ean}` saves it without another product request to Open Food Facts. Name, brand, quantity, package weight, portions and nutrients equal the listed draft's. It also answers 200 when the 15 product reads of the minute are used up.
- **AC-2** Without a kept draft (never searched, older than 15 minutes, or cache empty as after a restart), the same request asks Open Food Facts once, and 404, 422, 429 and 502 answer as before. Other fields sent with `ean` (e.g. `name`, `kcal`) don't change what is saved.
- **AC-3** With a picture that takes 5 s, `POST api/products/off` (tracker) and `POST api/products` with an `image_url` (both add-ons) answer within 3 s with the saved product and `image: null`. With a picture that comes at once, the answer already has `image`.
- **AC-4** Once the slow picture has arrived, `GET api/products/{id}` has `image` (`thumbs/p<id>.jpg?v=…`) and the file exists. In the tracker, entries and recipe items of this product saved in between have it too, and the entries' `updated` is unchanged.
- **AC-5** A late picture never overwrites or revives anything: an own photo saved meanwhile stays; for a product deleted meanwhile no row and no file is left. A picture that fails or misses its deadline leaves the product without one, usable as before.
- **AC-6** In „Eintragen“ with a slow picture, tapping an Open Food Facts result opens the amount form within 3 s with the placeholder, and „Keine Verbindung zu Home Assistant“ doesn't appear. After „Eintragen“ and the picture's arrival, opening the Tagebuch again shows the entry with its picture.
- **AC-7** Two `POST api/products/off` for the same new EAN at once give the same product, saved once, and its picture is downloaded once.

## Release

- Both add-ons, as a **feature** (a noticeably faster pick and save); shared files changed: yes (`app/off.py`, `app/product_data.py`).
- Docs: a decision record (extends 0060/0079 on kept answers and 0085 on pictures); `architecture.md` yes (pictures, `POST api/products/off`, `POST api/products`); `DOCS.md` no; translations no; no backlog item.
- Manual scenarios to adapt: NT-ADD-017 and NT-ADD-032.

## Risks

- **Security:** no new input. Drafts come from the server's own cache after `off_draft`, and `ProductIn` checks them again. Pictures keep the host, redirect, size and JPEG checks.
- **Data loss:** the late store only fills an empty picture, in one transaction. In the Ernährungstagebuch ids are never reused (0045), so it can't hit another product. **Corrected 2026-12-31:** in the Essensplaner they are: its `products` table has no AUTOINCREMENT (BUG-221), so "exists and has no picture" isn't enough there until that is fixed.
- **Database busy** (e.g. a restore running) when the picture arrives: the store can time out after 15 s. It is logged, and the product stays without picture.
- **A recipe saved in the very moment the picture arrives** can keep the placeholder for that item, because the tracker reads the items before its transaction (`routes/recipes.py`, `create_recipe`). It gets the picture when the recipe or product is next saved. Accepted.
- **Slightly older values:** up to 15 minutes, and they are the ones the user saw in the row.
- **Tests:** a thread that outlives its test would write into the next test's database. The code needs a way to wait for running downloads, and the fixtures must use it.
- **Cost and phone:** no Claude calls, no additional requests from the phone.

## Open questions

Answered by the user on 2026-12-30: the proposed default for all three.

1. How long may the answer wait for the picture? Proposed default: at most 1.5 s, so a quick picture is there at once and a slow one comes later. The alternative is not to wait at all: a little faster, but the placeholder shows first nearly every time.
2. May a picture be lost for good if the add-on restarts in those seconds? Proposed default: yes, as with a failed download today; „Foto“ in the product form adds one.
3. Start implementing only after the `/bugfix` run, with BUG-078, is on `main`? Proposed default: yes.

## Recommendation

**go**, after the `/bugfix` run with BUG-078 is on `main`. Part 1 is a few lines in the shared cache and removes one of the two waits after a search. Part 2 limits the other to 1.5 s without a schema change, and its real work is filling in the copies in the diary and recipes. Nothing changes in how the apps look or are used.
