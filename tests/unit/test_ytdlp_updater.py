"""The yt-dlp updater: version comparison, and the outcome of a run."""

from unittest.mock import patch

import pytest

from pikaraoke.lib import ytdlp_updater
from pikaraoke.lib.ytdlp_updater import YtdlpUpdater, is_outdated


@pytest.mark.parametrize(
    "installed,latest,expected",
    [
        ("2025.01.01", "2025.02.01", True),
        ("2025.02.01", "2025.02.01", False),
        ("2025.03.01", "2025.02.01", False),
        ("2025.02.01.100000", "2025.02.01", False),
        ("2025.01.01", None, None),
        ("Not found", "2025.02.01", None),
    ],
)
def test_is_outdated(installed, latest, expected):
    assert is_outdated(installed, latest) is expected


def _run_update(installed_after, latest="2025.02.01", upgrade_raises=False):
    versions = []
    updater = YtdlpUpdater(lambda: installed_after, versions.append)
    with (
        patch.object(ytdlp_updater, "get_youtubedl_version", return_value=installed_after),
        patch.object(ytdlp_updater, "get_latest_youtubedl_version", return_value=latest),
        patch.object(
            ytdlp_updater,
            "upgrade_youtubedl",
            side_effect=OSError("denied") if upgrade_raises else None,
        ),
    ):
        try:
            updater._run()
        except OSError:
            pass
    return updater, versions


def test_update_reaching_the_latest_is_done():
    updater, versions = _run_update("2025.02.01")

    assert updater.status()["state"] == "done"
    assert versions == ["2025.02.01"]


def test_update_that_leaves_an_old_version_fails():
    updater, _ = _run_update("2025.01.01")

    assert updater.status()["state"] == "failed"


def test_a_crash_mid_update_does_not_leave_it_running():
    updater, _ = _run_update("2025.01.01", upgrade_raises=True)

    assert updater.status()["state"] == "failed"


def test_only_one_update_runs_at_a_time():
    updater = YtdlpUpdater(lambda: "2025.01.01", lambda version: None)
    updater._state = ytdlp_updater.UPDATING

    assert updater.start() is False


def test_status_reports_whether_an_update_is_available():
    updater = YtdlpUpdater(lambda: "2025.01.01", lambda version: None)
    with patch.object(
        ytdlp_updater, "get_latest_youtubedl_version", return_value="2025.02.01"
    ):
        updater.refresh_latest()

    status = updater.status()
    assert status["update_available"] is True
    assert status["latest"] == "2025.02.01"
