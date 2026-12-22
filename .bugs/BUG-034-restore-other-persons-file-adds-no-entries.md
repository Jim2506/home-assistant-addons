# BUG-034 — Restoring another person's diary file on the same installation adds no entries

- **Add-on:** Ernährungstagebuch
- **Kind:** docs (the doc is wrong)
- **Severity:** medium
- **Status:** open (confirmed; the behaviour itself is intended, decision 0065)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** X-BAK-010 (in .tests/cross-cutting/05-backup-and-restore.md)

## The doc says
`nutrition_tracker/DOCS.md`, section „Daten“:

> **Aus Datei wiederherstellen** fügt die Daten der Person hinzu, die gerade angemeldet ist, und nur, was es noch nicht gibt: … ein Eintrag, der schon da ist, … bleiben, wie sie sind; …

Read together, a user expects that restoring Anna's file while logged in as Ben copies (or moves) Anna's diary to Ben on the same installation. Nothing says that entries are matched across persons. The dialog (`views/profile.js`) says „Beim Wiederherstellen kommt nur dazu, was es noch nicht gibt, und zwar zu dir; nichts wird überschrieben.“

## The code does
Entry ids are made by the phones and are unique across persons, so an entry whose id exists for Anna counts as „schon da“ for Ben. `nutrition_tracker/tests/test_backup.py:121-132` (`test_the_file_moves_to_another_person`) asserts it:

```python
assert ben.post("/api/backup", json=backup).json()["entries"] == 0  # here Anna's entries are taken (same ids)
```

Only after Anna's entries are gone (another installation) does the same file give Ben all entries. Recipes, measurements and the profile do go to Ben. Decision 0065 line 49 records this: „on the same installation another person's restore of the file adds no entries.“

## Fix idea
Change the doc; the code follows 0065. Add after the sentence on restoring:

> Auf derselben Installation lassen sich Einträge nicht einer anderen Person übertragen: Einträge, die es dort schon gibt, auch bei einer anderen Person, kommen nicht noch einmal dazu. Messwerte, eigene Rezepte und das Profil kommen dazu.

If moving a diary between HA users on one installation should be supported, that is a feature (new ids on restore for another person) with its own decision, not this fix. Release: Ernährungstagebuch patch bump with a `CHANGELOG.md` entry.
