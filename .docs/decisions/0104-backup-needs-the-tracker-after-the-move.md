# 0104: After the move, a backup needs the Ernährungstagebuch, unless it isn't installed

- **Status:** accepted
- **Date:** 2026-12-31
- **Context of:** [0042](0042-tracker-essensplaner-link.md) (products move to the Ernährungstagebuch), [0057](0057-data-at-the-boundaries.md) (backups follow the products), [0091](0091-restore-needs-the-tracker-after-the-move.md) (the same for restoring); BUG-152

## Context

After the move the Essensplaner's own product table keeps the state of that day. While the Ernährungstagebuch was stopped, „Datei sichern“ wrote that table into the file: products and links added or changed since then were missing, and nothing said so.

`Partner.address()` gives None alike for "not installed", "stopped" and "no answer from the Supervisor". Refusing for all of them would leave someone who removed the Ernährungstagebuch for good without backups.

## Decision

- **After the move, `GET api/backup` answers 424 while the Ernährungstagebuch is stopped or can't be reached**, also when it stops answering while the pictures are fetched. The user chose this over a file with a warning.
- **Without the Ernährungstagebuch installed, the file has the own products**: they are the ones in use then. The same outside Home Assistant and before the move.
- **"Not installed" needs a clear answer** (`Partner.absent()`): the Supervisor answers `GET /addons/<slug>/info` with `installed: false` for an add-on it only has in its store (state `unknown`, version null), and with a 404 error for one it doesn't know. Anything else (no connection, another error, an unreadable answer) counts as "can't tell", and the backup is refused. `absent()` asks the Supervisor each time; only the backup uses it, so the read paths keep the cached address.
- **The app asks `GET api/backup/check` first** and shows the message in the dialog. A browser saves or shows an error of its own when a download link is refused. The download itself stays a plain link: big files aren't held in the page's memory, and Home Assistant's phone apps handle it as before.

## Consequences

- No backup file silently holds old products or lacks the pictures because the Ernährungstagebuch was stopped.
- While the Supervisor doesn't answer, no backup can be made after the move, even without the Ernährungstagebuch installed. Home Assistant's own backups don't depend on this.
- If the Ernährungstagebuch stops between the question and the download, the browser still shows its own error; no file with old products is written.
