# BUG-117 — More manual test cases still describe bugs that are already fixed

- **Add-on:** both (manual test cases)
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-076)
- **Test cases:** none yet

## What happens
These cases tell the tester to expect or record behaviour that Essensplaner 0.42.5 and Ernährungstagebuch 0.15.5 removed:

- NT-BODY-011, note: undo onto a day outside the period deletes its value (BUG-016).
- NT-BODY-012, note: a refused move loses the original (BUG-015). The fixer also reports that the form now checks the value itself, so the expected toast is outdated.
- NT-OFF-013, note: a barcode is marked not found on 429, "still open" (BUG-018).
- NT-OFF-020: an offline entry of a deleted product is refused and lost (BUG-017).
- NT-OVW-025, note: the Übersicht shows 0 kcal without a notice (BUG-019). Filed on its own as [BUG-094](BUG-094-stale-overview-offline-scenario.md).
- X-INST-008: attempts without an API key count towards the daily limit (BUG-001).
- NT-OFF-009: saving the profile offline shows a toast; per NT-GOAL-015 the form shows its own text.
- X-BAK-012, expected 3 and note: a restore with the Ernährungstagebuch stopped puts the products into the Essensplaner's own table. Once the products have moved it is refused with 424 (BUG-030, decision 0091; found by the verifier of BUG-076).

## Steps to reproduce
Follow the cases against the current versions.

## Expected
The cases match the app.

## Cause
The cases in `.tests/ernaehrungstagebuch/07-overview.md`, `08-body-and-report.md`, `09-offline.md` and `.tests/cross-cutting/01-installation-and-config.md`, `05-backup-and-restore.md` weren't updated with those fixes.

## Fix idea
Check each against the code, rewrite it and name the tests that cover it now. No release (test documentation only).
