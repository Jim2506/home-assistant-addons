"""Keeps yt-dlp current while the add-on runs (decision 0021).

Instagram changes often and yt-dlp follows within days; the version installed when the image
was built goes stale. Inside HA the add-on upgrades yt-dlp with pip shortly after start and then
once a day. The upgrade lives in the container only: after a restart the image's version is back
until the next upgrade. The importer calls the `yt-dlp` command per import, so a new version is
used from the next import on, without a restart.

Only releases at least SETTLE_DAYS old are taken (pip's --uploaded-prior-to): a broken or malicious
upload is usually found and pulled within that time, before it reaches every installation with the
Supervisor token in its environment (decision 0063). --isolated ignores PIP_EXTRA_INDEX_URL: HA's
wheel index, which the base image adds, has no upload times, and yt-dlp comes from PyPI anyway.
"""
import asyncio
import logging
import subprocess
import sys

log = logging.getLogger("meal_planner.updater")

INTERVAL_S = 24 * 3600
START_DELAY_S = 30  # let the app come up first
SETTLE_DAYS = 3
PIP = [sys.executable, "-m", "pip", "install", "--isolated", "--root-user-action=ignore", "--upgrade", "--quiet",
       "--no-cache-dir", f"--uploaded-prior-to=P{SETTLE_DAYS}D", "--disable-pip-version-check", "yt-dlp"]


def run(cmd, timeout):
    # pip and yt-dlp without the add-on's secrets (review 2026-12-22 SEC-1).
    from app.importer import tool_env
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=tool_env())


def ytdlp_version(runner=run):
    try:
        r = runner([sys.executable, "-m", "yt_dlp", "--version"], 30)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def update_ytdlp(runner=run):
    """Upgrades yt-dlp; returns (before, after). Raises RuntimeError if pip fails."""
    before = ytdlp_version(runner)
    r = runner(PIP, 300)
    if r.returncode != 0:
        lines = (r.stderr or r.stdout).strip().splitlines()
        raise RuntimeError(lines[-1] if lines else f"pip exit {r.returncode}")
    return before, ytdlp_version(runner)


async def keep_ytdlp_current(runner=run, interval=INTERVAL_S, start_delay=START_DELAY_S, sleep=asyncio.sleep):
    await sleep(start_delay)
    while True:
        try:
            before, after = await asyncio.to_thread(update_ytdlp, runner)
            if before != after:
                log.info("yt-dlp updated: %s -> %s", before, after)
            else:
                log.info("yt-dlp is up to date (%s)", after)
        except Exception as e:  # no network, PyPI down: try again tomorrow
            log.warning("yt-dlp update failed: %s", e)
        await sleep(interval)
