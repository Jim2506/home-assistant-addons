"""yt-dlp self-update (decision 0021); pip and yt-dlp are faked."""
import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

from app import updater


class FakeRunner:
    def __init__(self, versions, pip_rc=0, pip_err=""):
        self.versions, self.pip_rc, self.pip_err, self.calls = list(versions), pip_rc, pip_err, []

    def __call__(self, cmd, timeout):
        self.calls.append(cmd)
        if cmd[:3] == [sys.executable, "-m", "pip"]:
            return subprocess.CompletedProcess(cmd, self.pip_rc, "", self.pip_err)
        return subprocess.CompletedProcess(cmd, 0, self.versions.pop(0) + "\n", "")


def test_update_reports_versions_before_and_after():
    runner = FakeRunner(["2026.01.01", "2026.12.01"])
    assert updater.update_ytdlp(runner) == ("2026.01.01", "2026.12.01")
    assert runner.calls[1][-2:] == ["--disable-pip-version-check", "yt-dlp"]
    assert "--upgrade" in runner.calls[1]
    assert "--uploaded-prior-to=P3D" in runner.calls[1]  # only releases that had three days to be pulled (decision 0063)
    assert "--isolated" in runner.calls[1]  # without HA's wheel index, which has no upload times


def test_the_image_waits_as_long_as_the_runtime_update():
    dockerfile = Path(updater.__file__).parents[1] / "Dockerfile"
    assert f"--uploaded-prior-to=P{updater.SETTLE_DAYS}D yt-dlp" in dockerfile.read_text(encoding="utf-8")


def test_update_raises_last_pip_line():
    runner = FakeRunner(["2026.01.01"], pip_rc=1, pip_err="Collecting yt-dlp\nERROR: No network\n")
    with pytest.raises(RuntimeError, match="ERROR: No network"):
        updater.update_ytdlp(runner)


def test_loop_logs_and_survives_failures(caplog):
    runner = FakeRunner(["1", "2", "2", "2"])
    sleeps = []

    async def sleep(s):
        sleeps.append(s)
        if len(sleeps) == 3:
            runner.pip_rc, runner.pip_err = 1, "ERROR: offline"
        if len(sleeps) == 4:
            raise asyncio.CancelledError

    caplog.set_level("INFO", "meal_planner.updater")
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(updater.keep_ytdlp_current(runner, interval=10, start_delay=1, sleep=sleep))
    assert sleeps == [1, 10, 10, 10]
    assert [r.getMessage() for r in caplog.records] == [
        "yt-dlp updated: 1 -> 2", "yt-dlp is up to date (2)", "yt-dlp update failed: ERROR: offline"]


def test_version_is_none_when_ytdlp_missing():
    def runner(cmd, timeout):
        raise FileNotFoundError(cmd[0])
    assert updater.ytdlp_version(runner) is None
