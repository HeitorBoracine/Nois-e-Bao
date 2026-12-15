"""Update checks and installs from the GitHub releases (host only)."""

import threading
import time

from flask import jsonify, request
from flask_smorest import Blueprint

from pikaraoke.lib import updater
from pikaraoke.lib.current_app import get_karaoke_instance

update_bp = Blueprint("update", __name__)


@update_bp.route("/api/update/check", methods=["GET"])
def check():
    """Compare this version with the latest GitHub release."""
    info = updater.check_for_update(force=request.args.get("force") == "1")
    return jsonify({k: v for k, v in info.items() if k != "asset_url"})


@update_bp.route("/api/update/apply", methods=["POST"])
def apply():
    """Download and install the latest release in the background."""
    k = get_karaoke_instance()
    ok, message = updater.start_update(on_installed=lambda: _restart_app(k))
    return jsonify({"ok": ok, "message": message}), (200 if ok else 400)


@update_bp.route("/api/update/status", methods=["GET"])
def status():
    """Progress of a running update."""
    return jsonify(updater.get_state())


def _restart_app(k) -> None:
    """Start the app again from scratch and stop this run (the queue is persisted)."""

    def _go() -> None:
        time.sleep(1.0)
        updater.spawn_relaunch()
        k.stop()

    threading.Thread(target=_go, daemon=True).start()

