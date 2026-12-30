# BUG-080 — The diary's selection bar cuts „Einträge antippen“ off on narrow phones and with wider fonts (CI fails every run)

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and by measuring)
- **Found:** 2026-12-29, CI run of `main` at `bbca049` (job "nutrition_tracker pytest -m ui (Playwright)"): `test_select_bar_names_the_count_on_one_line` failed. It is the test of BUG-065, whose flakiness was handled as [BUG-068](BUG-068-select-bar-one-line-test-flaky.md); this is the real cause behind it.
- **Test cases:** none yet

## What happens
After „Auswählen“ in the Tagebuch, the bar shows „Einträge antippen“ beside three icon buttons and „Fertig“. The label has `white-space: nowrap; overflow: hidden; text-overflow: ellipsis`, so it can't wrap. When it doesn't fit, the ellipsis cuts it off: „Einträge antip…“. The test checks `scrollWidth <= clientWidth` and fails.

Measured in the 390 px test viewport (label `clientWidth` / the width the text needs):

| Font | Space | Text |
|---|---|---|
| fallback on Windows (Segoe UI) | 135 px | 129 px |
| Arial | 136 px | 125 px |
| Verdana (as wide as DejaVu Sans, Ubuntu's default `sans-serif`) | 131 px | 143 px, cut off |

CI's Ubuntu runner has neither Roboto nor Noto Sans (only `fonts-noto-color-emoji`), so `--font` falls back to DejaVu Sans and the test fails **every run** there, not now and then. Locally (Windows, Edge) it passes, which is why BUG-068 looked flaky.

In the app: the label gets about 135 px at 390 px width. On a 360 px phone, which is common on Android, it gets about 105 px, so even Roboto (about 129 px) is cut off. The count texts („1 Eintrag“, „3 Einträge“) are shorter and fit.

## Steps to reproduce
1. Open the Tagebuch on a 360 px wide phone (or a 390 px viewport with `font-family: Verdana`).
2. Tap „Auswählen“.
3. The bar reads „Einträge antip…“.

## Expected
The hint is shown in full, on one line, at 360 px and with wider system fonts.

## Cause
`nutrition_tracker/app/static/js/views/diary.js:117-125`: the bar holds the label, three `.icon-btn`s and the `.btn.secondary` „Fertig“ in one row. `nutrition_tracker/app/static/css/app.css:30`: `.select-bar span { flex: 1; min-width: 0; … white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }`. With 390 px there are only about 6 px to spare in Roboto, and none at 360 px.

## Decision by the user (2026-12-30)
The shorter hint „Antippen“ instead of „Einträge antippen“. The buttons, including „Fertig“, stay as they are.

## Fix idea
Make room or shorten it: a shorter hint (e.g. „Antippen“ or „Auswählen …“), a smaller gap or padding for the bar's buttons, or „Fertig“ as an icon button (`aria-label="Fertig"`). This is a UI choice, so check it with the user in `/bugfix`. Tests: run the one-line check at 360 px too, and with a wide font forced (`page.add_style_tag` with `font-family: Verdana, "DejaVu Sans"`), so it fails locally the same way it does in CI. Optionally install `fonts-roboto` in the CI UI job so CI measures with the font the app asks for. Release: Ernährungstagebuch patch bump.
