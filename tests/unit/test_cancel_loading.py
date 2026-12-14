from unittest.mock import MagicMock, patch

from pikaraoke.lib.events import EventSystem
from pikaraoke.lib.playback_controller import PlaybackController
from pikaraoke.lib.preference_manager import PreferenceManager
from pikaraoke.lib.queue_manager import QueueManager


def _queue(tmp_path) -> QueueManager:
    prefs = PreferenceManager(config_file_path=str(tmp_path / "c.ini"))
    return QueueManager(preferences=prefs, events=EventSystem(), filename_from_path=lambda p, *_: p)


def test_restore_puts_a_song_back_at_the_slot_it_was_noted_in(tmp_path):
    queue = _queue(tmp_path)
    for name in ("a", "b", "c"):
        queue.enqueue(name, "Ana")
    queue.note_position("c")
    queue.move_to_top("c")
    item = queue.take("c")

    queue.restore(item)

    assert [song["file"] for song in queue.queue] == ["a", "b", "c"]


def test_restore_without_a_noted_slot_puts_the_song_in_front(tmp_path):
    queue = _queue(tmp_path)
    queue.enqueue("a", "Ana")
    queue.enqueue("b", "Bia")
    popped = queue.pop_next()

    queue.restore(popped)

    assert [song["file"] for song in queue.queue] == ["a", "b"]


def _controller() -> PlaybackController:
    prefs = MagicMock()
    with patch("pikaraoke.lib.playback_controller.StreamManager"):
        return PlaybackController(
            preferences=prefs, events=EventSystem(), filename_from_path=lambda p, *_: p
        )


def test_cancelling_a_loading_song_empties_the_stage_and_holds_autoplay():
    controller = _controller()
    controller.claim("song.mp4", title="Song", user="Ana")
    controller.request_start()

    assert controller.cancel_loading() is True

    assert controller.loading_song is None
    assert controller.now_playing_filename is None
    assert controller.autoplay_held is True
    assert controller.start_requested is False
    controller.stream_manager.abort_load.assert_called_once()


def test_nothing_to_cancel_when_no_song_is_loading():
    assert _controller().cancel_loading() is False


def test_each_cancel_bumps_the_count_the_run_loop_checks_before_starting_a_song():
    controller = _controller()
    controller.claim("song.mp4", title="Song", user="Ana")
    before = controller.cancel_count

    controller.cancel_loading()

    assert controller.cancel_count == before + 1
