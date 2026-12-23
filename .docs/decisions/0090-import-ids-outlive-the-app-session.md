# 0090: A device's import ids outlive the app session

- **Status:** accepted
- **Date:** 2026-12-23
- **Supersedes in part:** [0026](0026-background-import.md) (where the frontend keeps its job ids)

## Context

Decision 0026 kept the ids of the imports a device started in `sessionStorage`, "so a reload still announces them". Closing the Companion app (or the browser tab) ends that session: an import that finished meanwhile was never announced. A saved recipe just appeared in its collection; a failed import (recipe only in the comments) was lost without a word, so the user believed it had worked (BUG-008, test case MP-IMP-019).

## Decision

- `js/imports.js` keeps the ids in `localStorage`. They belong to the device, not to one session: on the next start `resumeImports()` polls, announces each finished job once ("„Titel“ importiert." with "Ansehen", or "Import fehlgeschlagen: …" with "Nochmal") and dismisses it on the server.
- Ids of jobs that are gone (dismissed elsewhere, dropped from the 20 kept) are skipped and forgotten at the first poll, as before.
- The server stays as it is; links shared to HA (source "share") keep their HA notification.

## Consequences

- An import ends up announced on the device that started it, however long the app was closed.
- Two tabs of the same browser now share the list: a finished job is announced by the tab that polls first, or by both when they poll at the same moment.
