"""Check for, and run, a yt-dlp update while reporting how far it has got.

The settings page polls `status()`: the update runs on a thread of its own, and
the page needs to say whether an update is needed at all, what step it is on and
how it ended.
"""

import logging
import threading
from collections.abc import Callable

from pikaraoke.lib.youtube_dl import (
    get_latest_youtubedl_version,
    get_youtubedl_version,
    upgrade_youtubedl,
)

# State names double as the keys the settings page translates.
IDLE = "idle"
CHECKING = "checking"
UPDATING = "updating"
VERIFYING = "verifying"
DONE = "done"
FAILED = "failed"

# Progress shown for each step. UPDATING has none: the download and install happen
# inside one yt-dlp call that reports nothing, so the bar there is indeterminate
# rather than a number made up.
_PROGRESS = {CHECKING: 15, UPDATING: None, VERIFYING: 90, DONE: 100}


def _version_key(version: str) -> tuple[int, ...] | None:
    """Order key for a yt-dlp version like 2025.01.15 or 2025.01.15.232754."""
    try:
        return tuple(int(part) for part in version.split("."))
    except ValueError:
        return None


def is_outdated(installed: str, latest: str | None) -> bool | None:
    """Whether installed is older than latest, or None when that cannot be told."""
    installed_key = _version_key(installed)
    latest_key = _version_key(latest) if latest else None
    if installed_key is None or latest_key is None:
        return None
    return installed_key < latest_key


class YtdlpUpdater:
    """One update at a time, with its state readable from any request thread."""

    def __init__(
        self, installed_version: Callable[[], str], on_installed: Callable[[str], None]
    ) -> None:
        """Args:
        installed_version: Reads the version last known, without running yt-dlp:
            the page asks on every poll.
        on_installed: Told the new version once an update has finished.
        """
        self._installed_version = installed_version
        self._on_installed = on_installed
        self._lock = threading.Lock()
        self._state = IDLE
        self._latest: str | None = None

    def _busy(self) -> bool:
        return self._state in (CHECKING, UPDATING, VERIFYING)

    def refresh_latest(self) -> None:
        """Ask GitHub for the newest release, unless an update is under way.

        Also lets a finished update's verdict go: it was news when it happened.
        """
        with self._lock:
            if self._busy():
                return
            self._state = IDLE
        latest = get_latest_youtubedl_version()
        with self._lock:
            if not self._busy():
                self._latest = latest

    def status(self) -> dict:
        """The state, step progress and versions, for the settings page."""
        installed = self._installed_version()
        with self._lock:
            return {
                "state": self._state,
                "progress": _PROGRESS.get(self._state),
                "installed": installed,
                "latest": self._latest,
                "update_available": is_outdated(installed, self._latest),
            }

    def start(self) -> bool:
        """Begin an update in the background. False when one is already running."""
        with self._lock:
            if self._busy():
                return False
            self._state = CHECKING
        threading.Thread(target=self._run, daemon=True).start()
        return True

    def _set_state(self, state: str) -> None:
        with self._lock:
            self._state = state

    def _run(self) -> None:
        """Check, update, then confirm the version actually moved.

        FAILED is the default outcome: the state only becomes DONE once the
        installed version is seen to be current, so a crash anywhere in between
        cannot leave the page waiting on a thread that is gone.
        """
        outcome = FAILED
        try:
            latest = get_latest_youtubedl_version()
            with self._lock:
                self._latest = latest
            self._set_state(UPDATING)
            upgrade_youtubedl()
            self._set_state(VERIFYING)
            installed = get_youtubedl_version()
            self._on_installed(installed)
            if not is_outdated(installed, latest):
                outcome = DONE
        finally:
            if outcome == FAILED:
                logging.error("yt-dlp update did not reach the latest version")
            self._set_state(outcome)
