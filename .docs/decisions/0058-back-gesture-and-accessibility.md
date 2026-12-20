# 0058: The back gesture, keyboard access, a reload after updates, and the container's environment for the app

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0012](0012-frontend-modules.md) (frontend modules, `data-*` actions), [0020](0020-screen-redesign.md) (bottom sheets, `ask()`, `toast()`), [0048](0048-ux-quick-wins.md) (UX quick wins), [0049](0049-module-split-and-shared-files.md) (shared `ui.js`, `api.js`), the review of 2026-12-20 (UX-4, FE-3, FE-4, FE-5, FE-6, FE-7, FE-10)

## Context

- **The back gesture:** in the Companion app it left the add-on even with a sheet open, and subpages such as a collection, Zutaten or Produkte could not be left with it. The apps never touched `history`.
- **Keyboard access:** recipe cards, meal cards and collection tiles in the Essensplaner were `<div data-act>`, so keyboard and screen-reader users could not open them.
- **Dialogs:** `#dlg` and `#ask` had no accessible name. Focus started on the first button, often "Schließen".
- **The tracker's add dialog:** its tabs had `role="tab"` without `aria-selected`.
- **Cooking timers:** each ring made a new `AudioContext` that was never closed. iOS keeps a context made without a tap silent.
- **The scanner:** the camera kept running while the app was in the background.
- **Updates:** a page left open across an add-on update ran its old modules against the new API until it was reloaded.

## Decision

- **One history entry per layer (shared `ui.js`):**
  - Layers are an open sheet (`openDialog`), a question (`ask`) and a subpage (`pageShown`, called by each app's `render()`). Each pushes one entry with the same URL, and the entry's state says how many layers were open with it.
  - On `popstate`, layers are closed until as many are open as the entry says.
  - A layer closed in the app takes its entry off with `history.back()`, and the `popstate` that answers it is skipped.
  - `history.back()` lands later. Entries for layers opened meanwhile are pushed only once it has landed, so a sheet that closes and another that opens at once don't close each other.
  - A browser may merge two back steps into one `popstate`, so after a second nothing waits any longer.
  - A sheet whose content is replaced keeps its single entry.
  - A subpage is a page that isn't a tab of the navigation; a collection counts as a subpage of Sammlungen. Back returns to the subpage's own tab (`navTab`) when that tab is in the navigation, else to the tab last shown.
- **Cards by keyboard:**
  - Cards that contain their own buttons get `role="button"`, `tabindex="0"` and `data-enter`, as ingredient rows already had. "Sammlung erstellen" becomes a `<button>`.
  - `data-enter` reacts to Space too on `role="button"`.
  - Keys on a control inside such a card stay that control's: the dispatcher acts only when the card is the nearest control.
- **Dialog names and first focus:**
  - `openDialog` points `aria-labelledby` at the dialog's first heading. A newly opened dialog starts on that heading, or on an `[autofocus]` element.
  - `ask()` is named by its question.
- **Tabs in the add dialog:** they get `aria-selected` and `aria-controls`, and the results are their `tabpanel`.
- **One AudioContext:** it is made (or resumed) on the tap that starts or changes a timer and reused for every ring.
- **The camera in the background:** it stops on `visibilitychange` to hidden, and starts again on return if the scanner is still open.
- **Reload after an update:**
  - The Dockerfile turns HA's `BUILD_VERSION` into `ADDON_VERSION`. `config.VERSION` reads it, and every `api/` answer carries it as `X-Addon-Version`.
  - `api.js` keeps the first version it sees. On a different one it shows "Das Add-on wurde aktualisiert" with "Neu laden", at most once a minute.
- **The container's environment reaches the app** (a fix of [0056](0056-ha-base-image-and-apparmor.md), found while adding the version):
  - s6-overlay's `/init` starts the CMD with an empty environment. `docker exec` gets the full one, which hid this in the 0056 checks.
  - Without it the app had no `SUPERVISOR_TOKEN`, so the ingress-only check, finding the other add-on, the share import and the sensors were off. It also had no `TZ`, so dates were in UTC.
  - The CMD now starts through `/command/with-contenv`.
  - The CI image step builds with a version and checks that `api/health` answers with it, which only works when the app sees the environment.

## Consequences

- After a reload, the old entries are still in the history: a back press there does nothing visible once per old entry.
- Navigating within a sheet (recipe detail to editor) is one layer: back closes the sheet, not the step.
- Outside an image the version is "dev", so no reload is offered during development unless it changes.
