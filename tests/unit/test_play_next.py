from unittest.mock import MagicMock, patch

from flask import Flask

from pikaraoke.routes.search_api import queue_youtube_song

VIDEO_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def _karaoke() -> MagicMock:
    k = MagicMock()
    k.preferences.get_or_default.return_value = True
    k.db.get_paths_by_youtube_ids.return_value = {}
    k.queue_manager.enqueue.return_value = [True, "ok"]
    return k


def _call(k: MagicMock, admin: bool, **kwargs) -> None:
    with Flask(__name__).app_context(), patch(
        "pikaraoke.routes.search_api.is_admin", return_value=admin
    ):
        queue_youtube_song(k, VIDEO_URL, "Ana", "Titulo", True, **kwargs)


def test_play_next_moves_stream_to_head_for_admin():
    k = _karaoke()
    _call(k, admin=True, play_next=True)
    uri = k.queue_manager.enqueue.call_args.args[0]
    k.queue_manager.move_to_top.assert_called_once_with(uri)


def test_play_next_ignored_for_non_admin():
    k = _karaoke()
    _call(k, admin=False, play_next=True)
    k.queue_manager.move_to_top.assert_not_called()
