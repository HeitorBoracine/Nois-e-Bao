"""Playback control routes for skip, pause, volume, and transpose."""

import os
import threading

import flask_babel
import psutil
from flask import abort, jsonify
from flask_smorest import Blueprint

from pikaraoke.lib.current_app import broadcast_event, get_karaoke_instance

_ = flask_babel.gettext

controller_bp = Blueprint("controller", __name__)


@controller_bp.route("/api/skip", methods=["POST"])
def skip():
    """Skip the playing song, or drop the song cued to start when autoplay is off."""
    k = get_karaoke_instance()
    # Fade the splash video only when one is playing; a cued song has no player to stop.
    if k.playback_controller.is_playing:
        broadcast_event("skip", "user command")
    k.skip()
    return jsonify({"success": True})


@controller_bp.route("/api/previous", methods=["POST"])
def previous():
    """Play the song sung before this one: it jumps the queue and replaces the playing song."""
    k = get_karaoke_instance()
    if not k.queue_previous():
        return jsonify({"success": False, "error": _("No previous song")}), 409
    # Only a song on stage is skipped; with nothing playing the queued one just starts.
    if k.playback_controller.is_playing:
        broadcast_event("skip", "user command")
        k.skip()
    return jsonify({"success": True})


@controller_bp.route("/api/playback/neighbors")
def neighbors():
    """The song before and the song after the one on stage, null where there is none."""
    k = get_karaoke_instance()
    previous_song = k.previous_song()
    queue = k.queue_manager.queue
    return jsonify(
        {
            "previous": previous_song["title"] if previous_song else None,
            "next": queue[0]["title"] if queue else None,
        }
    )


@controller_bp.route("/api/finish", methods=["POST"])
def finish():
    """End the playing song as if it had played out, so its score shows at once.

    Meant for the tail of a video (credits, silence) after the singing is over.
    """
    k = get_karaoke_instance()
    if k.playback_controller.is_playing:
        broadcast_event("finish_song")
    return jsonify({"success": True})


def is_dev_mode() -> bool:
    """True when started by the development launcher (iniciar_noisebao.bat)."""
    return os.environ.get("NOISEBAO_DEV") == "1"


def _exit_for_restart() -> None:
    # No graceful stop: it can hang. Kill the children (ffmpeg, the TV window) ourselves,
    # since the launcher cannot reach them once this process is gone, then leave a
    # flag file that makes the launcher start the server again (exit codes do not survive
    # the console-script wrappers reliably).
    for child in psutil.Process().children(recursive=True):
        try:
            child.kill()
        except psutil.Error:
            pass
    flag = os.environ.get("NOISEBAO_RESTART_FLAG")
    if flag:
        with open(flag, "w", encoding="utf-8"):
            pass
    os._exit(0)


@controller_bp.route("/api/dev/restart", methods=["POST"])
def dev_restart():
    """Restart the whole server (development launcher only; 404 elsewhere)."""
    if not is_dev_mode():
        abort(404)
    threading.Timer(0.5, _exit_for_restart).start()
    return jsonify({"success": True})


@controller_bp.route("/api/cancel_loading", methods=["POST"])
def cancel_loading():
    """Cancel the song that is loading: it returns to the queue and the stage stays empty."""
    return jsonify({"success": get_karaoke_instance().cancel_loading()})


@controller_bp.route("/api/pause", methods=["POST"])
def pause():
    """Toggle pause/resume playback."""
    k = get_karaoke_instance()
    if k.playback_controller.is_paused:
        broadcast_event("play")
    else:
        broadcast_event("pause")
    k.playback_controller.pause()
    return jsonify({"success": True})


@controller_bp.route("/api/play", methods=["POST"])
def play():
    """Start the song waiting on the splash when autoplay is off.

    No socket broadcast: the run loop pops the song and the now_playing update
    carries the player into playback.
    """
    k = get_karaoke_instance()
    k.playback_controller.request_start()
    return jsonify({"success": True})


@controller_bp.route("/api/transpose/<semitones>", methods=["POST"])
def transpose(semitones):
    """Transpose (pitch shift) the current song."""
    k = get_karaoke_instance()
    broadcast_event("skip", "transpose current")
    k.transpose_current(int(semitones))
    return jsonify({"success": True})


@controller_bp.route("/api/restart", methods=["POST"])
def restart():
    """Restart the current song, or re-cue it to wait when autoplay is off."""
    k = get_karaoke_instance()
    # Autoplay off re-cues to the waiting state (a skip-like stop); on replays in place.
    if k.preferences.get_or_default("autoplay"):
        broadcast_event("restart")
    else:
        broadcast_event("skip", "restart")
    k.restart()
    return jsonify({"success": True})


@controller_bp.route("/api/seek/<position>", methods=["POST"])
def seek(position):
    """Seek the currently playing song to a specific timestamp in seconds."""
    k = get_karaoke_instance()
    try:
        seconds = float(position)
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": _("Invalid position")}), 400
    target = k.playback_controller.seek(seconds)
    if target is None:
        return jsonify({"success": False, "error": _("Nothing playing")}), 409
    broadcast_event("seek", target)
    return jsonify({"success": True, "position": target})


@controller_bp.route("/api/volume/<volume>", methods=["POST"])
def volume(volume):
    """Set the playback volume."""
    k = get_karaoke_instance()
    broadcast_event("volume", volume)
    k.volume_change(float(volume))
    return jsonify({"success": True})


@controller_bp.route("/api/vol_up", methods=["POST"])
def vol_up():
    """Increase volume by 10%."""
    k = get_karaoke_instance()
    broadcast_event("volume", "up")
    k.vol_up()
    return jsonify({"success": True})


@controller_bp.route("/api/vol_down", methods=["POST"])
def vol_down():
    """Decrease volume by 10%."""
    k = get_karaoke_instance()
    broadcast_event("volume", "down")
    k.vol_down()
    return jsonify({"success": True})
