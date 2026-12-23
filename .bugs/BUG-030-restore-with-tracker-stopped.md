# BUG-030 — Restoring an Essensplaner backup while the Ernährungstagebuch is stopped puts its products into the old table

- **Add-on:** both (Essensplaner restore, products living in the Ernährungstagebuch)
- **Kind:** code (the code is wrong)
- **Severity:** medium
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** X-BAK-012 (in .tests/cross-cutting/05-backup-and-restore.md)

## The doc says
`meal_planner/DOCS.md`, section „Mit dem Ernährungstagebuch“:

> Die Backup-Datei enthält dann die Produkte des Ernährungstagebuchs mit ihren Bildern und Zutaten-Verknüpfungen. Beim Einspielen landen sie wieder dort (ein Produkt mit derselben EAN wird nicht doppelt angelegt); dafür muss das Ernährungstagebuch laufen, sonst wird nichts eingespielt.

Decision 0057 („Backups follow the products (MP-3)“) only says: „If the tracker refuses, nothing is restored.“

## The code does
`meal_planner/app/routes/backup.py:29`:

```python
tracker_ids = backup.products_to_tracker(b.products) if b.products and in_tracker() else None
```

`in_tracker()` (`meal_planner/app/tracker_bridge.py:148`) is `False` while the tracker isn't available, so the restore goes on and `meal_planner/app/backup.py:202-210` inserts the products into the Essensplaner's own `products` table and the links into `ingredient_products`. Recipes, plan and list are restored too, so it is not "nothing".

Why this is a code bug and not only a doc bug: on an installation where the products already moved (`settings.products_moved` set), the move never runs again (`tracker_bridge.py:122`). Once the tracker runs again, `in_tracker()` is `True` and the app reads only `tracker_products`, so the restored products and their links sit unused in the old table: to the user they are lost, with no message. (On a fresh installation, where the move hasn't happened yet, the restored products move to the tracker on its next start, so that case works.)

## Fix idea
Change the code to match the doc for the moved case: in `routes/backup.py`, when the file has products, `setting("products_moved")` is set and `in_tracker()` is false, refuse before anything is written (e.g. 424/503) with a German message such as „Das Ernährungstagebuch läuft nicht. Die Produkte des Backups gehören dorthin: starte es und spiele das Backup dann noch einmal ein.“ Add a test in `meal_planner/tests/test_tracker.py` (products moved, tracker unavailable → refused, nothing restored). Then make the doc precise for the fresh-install case:

> … dafür muss das Ernährungstagebuch laufen, sonst wird nichts eingespielt. (Wurden die Produkte noch nie ins Ernährungstagebuch übernommen, landen sie im Essensplaner und ziehen beim nächsten Start des Ernährungstagebuchs um.)

Record the refusal rule in a new decision (or in the next fix decision) instead of editing 0057. Release: Essensplaner patch bump with a `CHANGELOG.md` entry.
