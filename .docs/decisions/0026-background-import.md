# 0026: Import in the background, with duplicate check and warnings

- **Status:** accepted; where the frontend keeps its job ids superseded by [0090](0090-import-ids-outlive-the-app-session.md)
- **Date:** 2026-12-18
- **Extends:** [0004](0004-import-pipeline.md), [0008](0008-web-page-import.md)

## Context

An import takes from seconds to a few minutes (yt-dlp, instaloader, the model). The import dialog waited for it with a five-minute request timeout, blocking the app; closing the app or a dropped connection lost the result message. The same link could be imported twice unnoticed, a dead link redirected to another recipe went unnoticed, and recipes with fewer than three ingredients were rejected outright.

## Decision

- **Background jobs:** `POST api/imports` checks the input, starts the import in a thread and returns the job at once (`{id, url, status: running|done|failed, recipe_id, title, error, warnings}`). `GET api/imports` lists the jobs, `DELETE api/imports/{id}` dismisses a finished one. Jobs live in memory only (lost on an add-on restart; the recipe itself is saved as soon as it is imported); at most 20 finished jobs are kept.
- **Frontend:** the dialog closes immediately; `js/imports.js` remembers this device's job ids in `sessionStorage` (so a reload still announces them), polls every 3 s while any runs, and emits `done` / `failed` / `changed`. The collections show "Ein Rezept wird importiert …", a snackbar reports "„Titel“ importiert." with "Ansehen", or the error with "Nochmal" (reopens the dialog with the link, focus on the text field for pasting the description).
- **Duplicate check:** links are compared in a normalized form (`importer.normalize_url`: host without www, no scheme/query/fragment/trailing slash; Instagram `/p/`, `/reel/`, `/reels/`, `/tv/` of one shortcode are equal). A saved link gives 409 "Dieser Link ist schon als „X“ gespeichert."; the dialog asks and sends `force: true` to import anyway.
- **Warnings instead of rejection:** fewer than 3 ingredients is kept with a warning (0 is still an error); a redirect to a different page is kept with a warning and the final URL as `source_url`. Warnings are returned by both import endpoints and shown in the snackbar.
- `POST api/recipes/import` (synchronous) stays for the share listener's path and scripts.
- instaloader gets `max_connection_attempts=1` and a 20 s request timeout, so a rate-limited Instagram fails fast instead of stalling the job.

## Consequences

- The app stays usable during an import; several imports can run at once.
- Imports started from another device or shared via the Companion app aren't shown as jobs here (the share listener has its own notification path).
