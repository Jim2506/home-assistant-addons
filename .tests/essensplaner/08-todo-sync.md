# Two-way sync with a Home Assistant to-do list

**Scope:** The option `todo_entity` (label „To-do-Liste in Home Assistant“) and `app/todo_sync.py` (decisions 0022, 0077): open shopping items mirrored to an HA to-do list in store order with quantity, variant and category in the description; check-offs, additions and removals in both directions; conflict rule; failure handling; reordering over the WebSocket API. Sources: `meal_planner/app/todo_sync.py`, `shopping.py` (`TodoStore`), `main.py` (sync wake-ups), DOCS.md section „Einkaufsliste in Home Assistant“.

**Preconditions / test data**
- **Real Home Assistant install** with the add-on; the sync only starts inside HA (`SUPERVISOR_TOKEN` present) and when `todo_entity` is non-empty.
- Integration **Lokale To-do-Liste** („Local To-do“) added and named „Einkaufsliste“ → entity `todo.einkaufsliste`, initially empty. For one case a second list of an integration that cannot reorder (e.g. the core **Shopping List** integration, `todo.shopping_list`).
- `todo_entity: todo.einkaufsliste` in the add-on configuration, add-on restarted after each change of the option.
- HA Companion app on a phone (to-do widget/Assist cases), HA web UI on a computer, add-on log (`log_level: info`, `debug` for details).
- Shopping list content: R1 „Pasta“ on the list (Spaghetti 200 g, Frischkäse 1 Packung note „light“, Basilikum 1 Bund, Salz n.B. ticked in), plus hand items „Klopapier“ and „Milch“.
- Sync timing: every 15 s, and immediately after any non-GET API call of the app.

---

### MP-TODO-001 — First sync fills an empty HA list
**Priority:** P1   **Type:** Integration
**Preconditions:** Empty `todo.einkaufsliste`; option set; add-on restarted.
**Steps:**
1. Wait up to 15 s after the add-on started; open the to-do list in HA.
**Expected:**
- Every open item of the shopping list is an HA to-do item, one per name (all units of a name in one item).
- Descriptions: „200 g · Nudeln, Reis & Getreide“, „1 Packung · light · Milch, Käse & Eier“, „1 Bund · Obst & Gemüse“; hand items without amount only the category („Sonstiges“); amount-free recipe items „n.B. · …“; ≥ 1000 g/ml as kg/l with comma („1,5 kg“).
- Checked app items are not added to HA.
- Items are in the app's store order (category order, then name).
**Automated:** `meal_planner/tests/test_todo_sync.py::test_first_sync_adds_our_open_items_and_takes_new_ones_from_ha`, `meal_planner/tests/test_todo_sync.py::test_our_items_group_by_name_with_quantity_and_notes`, `meal_planner/tests/test_todo_sync.py::test_fmt_matches_frontend`

### MP-TODO-002 — First sync with an existing, non-empty HA list
**Priority:** P2   **Type:** Integration
**Preconditions:** HA list has open „Brot“ and completed „Käse“ before the option is set; the app list has „Milch“.
**Steps:**
1. Set the option, restart, wait 15 s.
**Expected:**
- „Brot“ becomes a hand item in the app (DOCS warns that open entries are taken over).
- Completed „Käse“ (never ours) is left alone in HA and not added to the app.
- „Milch“ is added to HA.
**Automated:** `meal_planner/tests/test_todo_sync.py::test_first_sync_adds_our_open_items_and_takes_new_ones_from_ha`

### MP-TODO-003 — Tick in the app → completed in HA, and back
**Priority:** P1   **Type:** Integration
**Preconditions:** Synced lists.
**Steps:**
1. Tick „Basilikum“ in the app; watch HA.
2. Untick it in the app.
**Expected:**
- HA shows „Basilikum“ completed within a few seconds (the API call wakes the sync at once).
- Unticking sets it back to needs action.
**Automated:** `meal_planner/tests/test_todo_sync.py::test_check_in_ha_checks_here_and_the_other_way_round`, `meal_planner/tests/test_todo_sync.py::test_api_changes_wake_the_sync`

### MP-TODO-004 — Tick in HA → checked in the app
**Priority:** P1   **Type:** Integration
**Preconditions:** Synced lists; app open on the **Einkaufsliste** tab.
**Steps:**
1. Complete „Klopapier“ in the HA to-do card (or Companion widget).
2. Wait.
**Expected:**
- Within ≤ 15 s (+ up to 5 s app polling) „Klopapier“ is in **Erledigt** in the app.
- A multi-unit row (e.g. „Milch“ ml + EL) completed in HA ticks all its units.
**Automated:** `meal_planner/tests/test_todo_sync.py::test_check_in_ha_checks_here_and_the_other_way_round`

### MP-TODO-005 — Add in HA (UI or Assist) → hand item in the app
**Priority:** P1   **Type:** Integration
**Preconditions:** Companion app with Assist; API key set.
**Steps:**
1. Say/type „Füge Eier zur Einkaufsliste hinzu“ (Assist targets `todo.einkaufsliste`).
2. Add „Grillanzünder“ in the HA to-do UI.
**Expected:**
- Both appear in the app as hand items within ≤ 15 s; „Eier“ (known name) directly in its category; „Grillanzünder“ under **Noch nicht einsortiert**, sorted in later; then its HA description updates to the new category.
- They count for the „Häufig“ suggestions like items added in the app.
- If the name is already on the list (any case), nothing is added twice.
**Automated:** `meal_planner/tests/test_todo_sync.py::test_full_rounds`, `meal_planner/tests/test_categories.py::test_items_added_in_ha_wait_too`

### MP-TODO-006 — Delete in HA → counts as done in the app
**Priority:** P2   **Type:** Integration
**Preconditions:** Synced; „Basilikum“ open on both sides.
**Steps:**
1. Delete „Basilikum“ in HA.
2. Wait 15 s.
**Expected:**
- „Basilikum“ is ticked (in **Erledigt**) in the app, not re-added to HA.
**Automated:** `meal_planner/tests/test_todo_sync.py::test_removed_in_ha_counts_as_done_here_and_is_not_added_again`

### MP-TODO-007 — Cleared / removed in the app → removed in HA
**Priority:** P1   **Type:** Integration
**Preconditions:** Synced; some items ticked.
**Steps:**
1. In the app tap the **Erledigt** trash.
2. Take R1 off the list (✕).
3. Tap **Liste leeren**, then **Rückgängig**.
**Expected:**
- Cleared items disappear from HA.
- The recipe's items disappear from HA.
- After emptying, HA's list is empty; after undo the items are back in HA (open ones as needs action; ticked ones are not re-added).
**Automated:** `meal_planner/tests/test_todo_sync.py::test_removed_here_is_removed_in_ha`

### MP-TODO-008 — Conflict: both sides change the same item between two syncs
**Priority:** P2   **Type:** Edge case
**Preconditions:** Synced; to provoke it reliably stop HA's network to the add-on briefly or act within the same 15 s window without app API calls in between (e.g. change in HA, then in the app offline and reconnect).
**Steps:**
1. Complete „Milch“ in HA and untick/tick it differently in the app before the next sync.
**Expected:**
- The app's state wins and is written to HA.
**Automated:** `meal_planner/tests/test_todo_sync.py::test_conflict_we_win`

### MP-TODO-009 — Quantity and variant changes update the description
**Priority:** P2   **Type:** Integration
**Preconditions:** Synced.
**Steps:**
1. Raise R1's servings on the list from 2 to 4.
2. Edit „Milch“ quantity to 1,5 l and category „Getränke“.
**Expected:**
- HA descriptions follow: „400 g · Nudeln, Reis & Getreide“; „1,5 l · Getränke“, and the item moves to its new store position.
- The HA item keeps its uid (updated, not re-created).
**Automated:** `meal_planner/tests/test_todo_sync.py::test_description_follows_our_quantity`

### MP-TODO-010 — Store order in HA and a list that cannot be reordered
**Priority:** P2   **Type:** Integration
**Preconditions:** Lokale To-do-Liste; then switch the option to `todo.shopping_list` (core Shopping List integration) and restart.
**Steps:**
1. In HA move „Klopapier“ (Sonstiges) to the top by drag & drop; wait 15 s.
2. With the second list add items in the app.
**Expected:**
- Local To-do: open items are moved back into store order (moves over the WebSocket `todo/item/move`); foreign items not on the app list go to the end in their order.
- Non-reorderable list: log once „to-do sync: todo.shopping_list can't be reordered (…); the items stay in the order they were added“; items are still added/checked; no further move attempts until restart.
**Automated:** `meal_planner/tests/test_todo_sync.py::test_order_moves_put_open_items_in_store_order`, `meal_planner/tests/test_todo_sync.py::test_moves_go_over_the_websocket_and_a_list_without_reordering_is_left_alone`

### MP-TODO-011 — Renaming an item in HA
**Priority:** P3   **Type:** Edge case
**Preconditions:** Synced; „Klopapier“ open.
**Steps:**
1. Rename „Klopapier“ to „Toilettenpapier“ in HA.
**Expected (per code; items are matched by name):**
- „Klopapier“ counts as removed in HA → ticked in the app.
- „Toilettenpapier“ is new in HA → added as a hand item in the app.
**Automated:** none (manual only)

### MP-TODO-012 — Duplicate and differently cased names in HA
**Priority:** P3   **Type:** Edge case
**Preconditions:** Synced.
**Steps:**
1. In HA add „milch“ while „Milch“ exists; add „Äpfel“ twice.
**Expected:**
- Names compare casefolded: „milch“ matches the existing item and is not added to the app; only the first of duplicate HA items is considered, later duplicates are ignored (left in HA).
**Automated:** `meal_planner/tests/test_todo_sync.py::test_their_items_ignore_duplicates_and_empty_names`

### MP-TODO-013 — Wrong or missing entity, HA restarting
**Priority:** P2   **Type:** Negative
**Preconditions:** Set `todo_entity: todo.gibt_es_nicht`; restart. Later fix the option and restart; later restart HA Core while the add-on runs.
**Steps:**
1. Use the shopping list for a minute; read the add-on log.
2. Restart HA Core during normal sync.
**Expected:**
- The shopping list works normally; the log shows one warning „to-do sync with todo.gibt_es_nicht failed: …“ (not repeated every 15 s).
- After HA is back: „to-do sync: working again“; no duplicate items are created after a failed round.
**Automated:** `meal_planner/tests/test_todo_sync.py::test_run_logs_failure_once_and_syncs_on_change`, `meal_planner/tests/test_todo_sync.py::test_failed_round_does_not_duplicate_items_from_ha`, `meal_planner/tests/test_todo_sync.py::test_ha_error_is_raised`

### MP-TODO-014 — Option empty: no sync; option outside HA
**Priority:** P3   **Type:** Functional
**Preconditions:** `todo_entity` empty (default); separately a local run without `SUPERVISOR_TOKEN` and the env option set.
**Steps:**
1. Use the list; look at the log and at HA's to-do lists.
**Expected:**
- No to-do sync starts; no HA calls; no log lines about to-do sync.
**Automated:** `meal_planner/tests/test_todo_sync.py::test_sync_starts_only_with_todo_entity`

### MP-TODO-015 — Change during a running sync is not lost
**Priority:** P3   **Type:** Edge case
**Preconditions:** Synced; slow HA (large list of 100+ items).
**Steps:**
1. Tick an item in the app at the moment a sync round runs (watch `debug` log).
**Expected:**
- The tick reaches HA in the following round at the latest (wake flag cleared before the round, set again by the change).
**Automated:** `meal_planner/tests/test_todo_sync.py::test_a_change_during_a_sync_is_not_lost`

### MP-TODO-016 — Offline phone and HA edits meet
**Priority:** P2   **Type:** Integration
**Preconditions:** Phone A offline with the list cached; HA list reachable from another device.
**Steps:**
1. On A (offline) tick „Basilikum“ and add „Brot“.
2. Meanwhile in HA complete „Klopapier“ and add „Butter“.
3. Bring A online.
**Expected:**
- After A's queue is replayed and the next sync runs, both sides show: Basilikum and Klopapier ticked/completed, Brot and Butter present once each.
**Automated:** none (manual only)
