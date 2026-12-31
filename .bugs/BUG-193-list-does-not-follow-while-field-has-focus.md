# BUG-193 — After an item was added, the Einkaufsliste no longer follows the other phones

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** open (confirmed in code and seen in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-167)
- **Test cases:** none yet

## What happens
After adding an item, the app puts the cursor back into „Artikel hinzufügen“. As long as it stays there, the list doesn't show what other phones tick, add or remove: 15 s later it still showed the old list. Two people shopping together can take the same item.

## Steps to reproduce
1. Add an item on phone B and don't touch it any more.
2. Tick or clear items on phone A.
3. Look at the list on B.

## Expected
The list follows within a few seconds, as without the cursor in the field, and nothing being typed is lost.

## Cause
`startSync()` in `meal_planner/app/static/js/views/shopping.js` asks the server only while `busy()` is false, and `busy()` is true while the field has the focus. So not only the redraw is left out but also the request.

## Fix idea
Always ask the server; draw the list around the field, or redraw with `restoreTyping()` (BUG-054), so the phone's keyboard stays open. UI test with two phones. Release: Essensplaner patch.
