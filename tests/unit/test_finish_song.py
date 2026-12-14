from unittest.mock import MagicMock, patch

from flask import Flask

from pikaraoke.routes import controller


def _finish(is_playing: bool) -> MagicMock:
    k = MagicMock()
    k.playback_controller.is_playing = is_playing
    with Flask(__name__).app_context(), patch.object(
        controller, "get_karaoke_instance", return_value=k
    ), patch.object(controller, "broadcast_event") as broadcast:
        controller.finish()
    return broadcast


def test_finish_tells_the_screens_to_show_the_score_while_a_song_plays():
    _finish(True).assert_called_once_with("finish_song")


def test_finish_does_nothing_when_no_song_is_playing():
    _finish(False).assert_not_called()
