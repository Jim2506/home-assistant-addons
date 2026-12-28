# BUG-060 — A check-off sent while typing in „Artikel hinzufügen“ closes the keyboard

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in Essensplaner 0.43.1 (/bugfix, 2026-12-28)
- **Found:** 2026-12-23, during `/bugfix` (the verifier of BUG-054)
- **Test cases:** none yet (closest: `test_typing_a_new_item_survives_a_slow_list_request` and `test_the_keyboard_stays_open_for_the_next_item` in meal_planner/tests/test_ui.py)

## What happens
A ticked item is sent 600 ms after the tap (`CHECK_DELAY_MS`). If the person taps „Artikel hinzufügen“ and starts typing within that time, the delayed send redraws the list. Since BUG-054 the typed text stays, but the field loses focus and caret, so the phone keyboard closes mid-word. The same happens for any other `change()` (e.g. adding a frequent item) while the field has focus.

## Steps to reproduce
1. Einkaufsliste with a few items.
2. Tick an item, and within 0.6 s tap „Artikel hinzufügen“ and type.
3. The field loses focus; the keyboard closes.

## Expected
The field keeps focus and caret, as it does after server actions since BUG-054.

## Cause
`meal_planner/app/static/js/views/shopping.js`:
```js
function change(...ops) {               // :156
  ops.forEach(list.enqueue);
  if (state.tab === 'shop') setApp(build());   // no focus/caret restore, unlike redraw()
  refreshQuietly();
}
```
reached from the timer in `on('checkItem')` (:179-183). `redraw()` (:265) restores the focus and caret from `typing`; `change()` doesn't.

## Fix idea
Share the focus/caret restore of `redraw()` in a helper (e.g. `restoreTyping()`) and call it in `change()` after `setApp(build())`. A UI test: focus `#n`, type, let a delayed check-off fire, the field keeps focus and caret. While there: the comment „Removing recipes or emptying the list needs the server … Resolves with the server's answer …“ now sits above `redraw()` instead of `needsServer()`; move it back.
