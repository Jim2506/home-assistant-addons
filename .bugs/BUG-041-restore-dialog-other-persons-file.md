# BUG-041 — The restore dialog doesn't say that another person's file adds no entries on the same installation

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while fixing BUG-034, which fixed only DOCS.md)
- **Test cases:** X-BAK-010 (in .tests/cross-cutting/05-backup-and-restore.md)

## What happens
Profil → Sichern und wiederherstellen says:

> Beim Wiederherstellen kommt nur dazu, was es noch nicht gibt, und zwar zu dir; nichts wird überschrieben.

„und zwar zu dir“ suggests that restoring Anna's file while logged in as Ben gives Ben Anna's diary. On the same installation it adds none of the entries (their ids exist already, at Anna's), only measurements, own recipes and the profile. This is intended (decision 0065), and since BUG-034 (0.15.5) DOCS.md „Daten“ says so („Auf derselben Installation lässt sich das Tagebuch so nicht einer anderen Person übertragen: …“), but the dialog, where the user decides, doesn't.

## Steps to reproduce
1. As Anna: Profil → Sichern und wiederherstellen → Datei sichern.
2. As Ben on the same installation: Aus Datei wiederherstellen with Anna's file.
3. The dialog text promised the data „zu dir“; Ben's diary gets 0 entries.

## Expected
The dialog says it in one short sentence, like DOCS.md.

## Cause
`nutrition_tracker/app/static/js/views/profile.js:75`:
```js
<p class="mut">Beim Wiederherstellen kommt nur dazu, was es noch nicht gibt, und zwar zu dir; nichts wird überschrieben.</p>
```
The behaviour: `nutrition_tracker/app/backup.py:151-153` skips an entry whose id exists for anyone (`SELECT 1 FROM entries WHERE id=?`).

## Fix idea
- Extend the text, e.g.: „Beim Wiederherstellen kommt nur dazu, was es noch nicht gibt, und zwar zu dir; nichts wird überschrieben. Einträge, die es hier schon gibt, auch bei einer anderen Person, kommen nicht noch einmal dazu.“ Optionally, after a restore with 0 entries added from a file that had entries, the result toast could say why.
- Tests: none needed for a text change (a static check in `nutrition_tracker/tests/test_ui.py` only if the wording should be pinned).
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.
