# BUG-031 — Doc says offline body values show in the Bericht only once sent

- **Add-on:** Ernährungstagebuch
- **Kind:** docs (the doc is wrong)
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-OFF-014 (in .tests/ernaehrungstagebuch/09-offline.md)

## The doc says
`nutrition_tracker/DOCS.md`, section „Ohne Verbindung“:

> **Gewicht und Maße** lassen sich offline eintragen; der Bericht zeigt sie, sobald sie übertragen sind.

## The code does
`nutrition_tracker/app/static/js/views/report.js:22` merges the queue into the cached report: `current = withWaiting(await cached(...), queue(), ...)`. The comment at `:104-105`: „Values entered offline that are not on the server yet (decision 0041); the card, chart and list show them already, marked as waiting.“ `:106-112` adds a notice „Noch nicht übertragen: …“, and `:119` marks each such list row with a clock (`title="Noch nicht übertragen"`). Covered by `tests/test_ui.py::test_a_weight_entered_offline_shows_in_the_card_chart_and_list`.

## Fix idea
Change the doc (the code is the intended, better behaviour). Proposed line:

> - **Gewicht und Maße** lassen sich offline eintragen; der Bericht zeigt sie gleich, mit einer kleinen Uhr und „Noch nicht übertragen“, bis sie übertragen sind.

Release: Ernährungstagebuch patch bump with a `CHANGELOG.md` entry.
