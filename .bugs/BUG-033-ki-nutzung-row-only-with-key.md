# BUG-033 — „KI-Nutzung und Kosten“ in Profil only appears with an API key; DOCS.md doesn't say so

- **Add-on:** Ernährungstagebuch
- **Kind:** docs (the doc is wrong)
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** X-INST-009 (in .tests/cross-cutting/01-installation-and-config.md)

## The doc says
`nutrition_tracker/DOCS.md`, section „KI-Nutzung und Kosten“:

> Unter **Profil → KI-Nutzung und Kosten** steht jeder Aufruf mit Zweck, Modell, Tokens und den Kosten, dazu die Summe pro Monat, für alle Personen zusammen (ohne Namen).

No condition is named.

## The code does
`nutrition_tracker/app/static/js/views/profile.js:21`:

```js
${p.llm ? menuRow({ attrs: html`data-act="tab" data-tab="usage"`, ic: 'usage', label: 'KI-Nutzung und Kosten', … }) : ''}
```

`p.llm` is `llm.available()` (`nutrition_tracker/app/profiles.py:27`), i.e. false without `anthropic_api_key`. A user who removes the key can no longer open the log of the calls made before. The Essensplaner shows its „KI-Nutzung und Kosten“ row always (`meal_planner/app/static/js/views/collections.js:76`), so the two apps differ here (CLAUDE.md: what both apps do should look and work the same).

## Decision by the user (2026-12-23)
Show the row „KI-Nutzung und Kosten“ always, as the Essensplaner does, so past costs stay visible after the key is removed. DOCS.md stays as it is. This overrides the options in "Fix idea".

## Fix idea
Minimal: change the doc. Proposed sentence:

> Ist ein API-Key eingetragen, steht unter **Profil → KI-Nutzung und Kosten** jeder Aufruf mit Zweck, Modell, Tokens und den Kosten, …

Alternative (worth deciding with the developer): show the row always, as in the Essensplaner, so past costs stay visible after the key is removed; then DOCS.md stays as it is and X-INST-009's expectation changes. Either way an Ernährungstagebuch patch bump with a `CHANGELOG.md` entry.
