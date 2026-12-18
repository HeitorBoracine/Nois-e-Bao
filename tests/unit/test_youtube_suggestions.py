"""YouTube suggestions: the next recommended video is queued when the last song starts."""

import subprocess
from urllib.parse import unquote
from unittest.mock import MagicMock, patch

import pytest

from pikaraoke.lib import youtube_suggestions
from pikaraoke.lib.events import EventSystem
from pikaraoke.lib.preference_manager import PreferenceManager
from pikaraoke.lib.queue_manager import SUGGESTION_SINGER, QueueManager
from pikaraoke.lib.youtube_stream import make_yt_stream_uri
from pikaraoke.lib.youtube_suggestions import SuggestionManager, fetch_mix

SUGGESTIONS_WANTED = PreferenceManager.DEFAULTS["youtube_suggestions_count"]
SEED = "aaaaaaaaaaa"
OTHER = "ggggggggggg"


def title_of(path: str, *_args) -> str:
    return path.rsplit("/", 1)[-1]


def mix_for(seed: str, _proxy: str | None = None) -> list[tuple[str, str]]:
    """The seed itself, then recommendations whose ids are derived from the seed."""
    names = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel"]
    return [(seed, "Seed")] + [
        (f"{seed[:5]}r{n:05d}", f"{name} of {seed[:2]} (Karaokê)") for n, name in enumerate(names)
    ]


def uri(video_id: str) -> str:
    return make_yt_stream_uri(video_id, "Song")


@pytest.fixture
def preferences(tmp_path):
    return PreferenceManager(config_file_path=str(tmp_path / "config.ini"))


@pytest.fixture
def events():
    return EventSystem()


@pytest.fixture
def queue_manager(preferences, events):
    return QueueManager(preferences=preferences, events=events, filename_from_path=title_of)


@pytest.fixture
def fetch():
    return MagicMock(side_effect=mix_for)


@pytest.fixture
def suggestions(queue_manager, preferences, events, fetch):
    preferences.set("youtube_suggestions", "True")
    return SuggestionManager(
        queue_manager=queue_manager,
        preferences=preferences,
        events=events,
        fetch=fetch,
        search=lambda query: [],
        run_async=lambda func, *args: func(*args),
    )


def suggested(queue_manager) -> list[dict]:
    return [item for item in queue_manager.queue if item.get("suggested")]


def test_queues_a_recommendation_after_the_song_that_started(suggestions, queue_manager):
    suggestions.on_song_started(uri(SEED))

    assert len(queue_manager.queue) == SUGGESTIONS_WANTED
    item = queue_manager.queue[0]
    assert item["suggested"] is True
    assert item["user"] == SUGGESTION_SINGER
    assert item["file"].startswith(f"ytstream://{SEED[:5]}r00000")


def test_keeps_a_suggestion_at_the_end_whatever_is_queued(suggestions, queue_manager):
    queue_manager.enqueue(uri(OTHER), "Ana")
    queue_manager.enqueue("/songs/local---abc.mp4", "Bia")

    suggestions.on_song_started(uri(SEED))

    assert [item["user"] for item in queue_manager.queue] == [
        "Ana",
        "Bia",
    ] + [SUGGESTION_SINGER] * SUGGESTIONS_WANTED
    assert queue_manager.queue[-1]["file"].startswith(f"ytstream://{OTHER[:5]}r")


def test_a_song_a_singer_queues_goes_in_front_and_the_same_suggestion_stays(
    suggestions, queue_manager
):
    suggestions.on_song_started(uri(SEED))
    suggestion = queue_manager.queue[-1]["file"]

    queue_manager.enqueue(uri(OTHER), "Ana")

    assert [item["user"] for item in queue_manager.queue] == ["Ana"] + [SUGGESTION_SINGER] * SUGGESTIONS_WANTED
    assert queue_manager.queue[-1]["file"] == suggestion


def test_a_local_song_queued_last_leaves_the_suggestion_at_the_end(suggestions, queue_manager):
    suggestions.on_song_started(uri(SEED))

    queue_manager.enqueue("/songs/local---abc.mp4", "Ana")

    assert [item["user"] for item in queue_manager.queue] == ["Ana"] + [SUGGESTION_SINGER] * SUGGESTIONS_WANTED


def test_the_suggestion_is_replaced_when_it_starts_playing(suggestions, queue_manager):
    suggestions.on_song_started(uri(SEED))
    playing = queue_manager.pop_next()

    suggestions.on_song_started(playing["file"])

    assert len(queue_manager.queue) == SUGGESTIONS_WANTED
    assert playing["file"] not in [item["file"] for item in queue_manager.queue]
    assert all(item["suggested"] for item in queue_manager.queue)


def test_removing_a_suggestion_queues_the_next_one(suggestions, queue_manager):
    suggestions.on_song_started(uri(SEED))
    first = queue_manager.queue[0]["file"]

    queue_manager.queue_edit(first, "delete")

    assert len(queue_manager.queue) == SUGGESTIONS_WANTED
    assert first not in [item["file"] for item in queue_manager.queue]
    assert all(item["suggested"] for item in queue_manager.queue)


def test_a_removed_suggestion_is_not_offered_again(suggestions, queue_manager):
    suggestions.on_song_started(uri(SEED))
    offered = set()
    for _ in range(12):
        if not queue_manager.queue:
            break
        offered.add(queue_manager.queue[0]["file"])
        queue_manager.queue_edit(queue_manager.queue[0]["file"], "delete")

    assert queue_manager.queue == []
    assert len(offered) == 8


def test_does_nothing_when_the_preference_is_off(suggestions, queue_manager, preferences):
    preferences.set("youtube_suggestions", "False")

    suggestions.on_song_started(uri(SEED))

    assert queue_manager.queue == []


def test_turning_the_preference_on_queues_one_and_off_takes_it_back(
    suggestions, queue_manager, preferences
):
    preferences.set("youtube_suggestions", "False")
    suggestions.on_song_started(uri(SEED))
    preferences.set("youtube_suggestions", "True")

    suggestions.on_preference_changed()
    assert len(suggested(queue_manager)) == SUGGESTIONS_WANTED

    preferences.set("youtube_suggestions", "False")
    suggestions.on_preference_changed()
    assert queue_manager.queue == []


def test_nothing_to_follow_when_only_local_songs_play(suggestions, queue_manager, fetch):
    suggestions.on_song_started("/songs/local---abc.mp4")

    assert queue_manager.queue == []
    fetch.assert_not_called()


def test_reads_each_mix_once(suggestions, queue_manager, fetch):
    suggestions.on_song_started(uri(SEED))
    queue_manager.queue_edit(queue_manager.queue[0]["file"], "delete")
    queue_manager.queue_edit(queue_manager.queue[0]["file"], "delete")

    assert [call.args[0] for call in fetch.call_args_list].count(SEED) == 1


def test_the_mix_of_a_queued_suggestion_is_read_ahead(suggestions, queue_manager, fetch):
    suggestions.on_song_started(uri(SEED))
    suggested_id = queue_manager.queue[-1]["file"].split("/")[2]

    assert suggested_id in [call.args[0] for call in fetch.call_args_list]


def test_an_empty_mix_queues_nothing_and_is_not_retried_in_a_loop(
    suggestions, queue_manager, fetch
):
    fetch.side_effect = lambda seed, proxy=None: []

    suggestions.on_song_started(uri(SEED))
    queue_manager.enqueue("/songs/local---abc.mp4", "Ana")

    assert [item["user"] for item in queue_manager.queue] == ["Ana"]
    fetch.assert_called_once()


def test_fetch_mix_parses_ids_and_titles():
    stdout = (
        f'{{"id": "{SEED}", "title": "Seed"}}\n'
        '{"id": "bbbbbbbbbbb", "title": "Evid\\u00eancias \\u2019 Chit\\u00e3ozinho"}\n'
        '{"id": "not-an-id", "title": "Ignored"}\n'
        "garbage line\n"
    )
    done = subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")

    with patch.object(youtube_suggestions.subprocess, "run", return_value=done):
        pairs = fetch_mix(SEED)

    assert pairs == [(SEED, "Seed"), ("bbbbbbbbbbb", "Evidências ’ Chitãozinho")]


def test_fetch_mix_returns_nothing_when_yt_dlp_fails():
    failed = subprocess.CompletedProcess([], 1, stdout="", stderr="boom")

    with patch.object(youtube_suggestions.subprocess, "run", return_value=failed):
        assert fetch_mix(SEED) == []


def test_suggestion_titles_get_the_same_clean_up_as_search_results(suggestions, queue_manager, fetch):
    fetch.side_effect = lambda seed, proxy=None: [
        (seed, "Seed"),
        ("bbbbbbbbbbb", "Ed Sheeran - Perfect (Karaoke Version)"),
    ]

    suggestions.on_song_started(uri(SEED))

    assert unquote(queue_manager.queue[-1]["title"]) == "Ed Sheeran - Perfect"


class _Hit:
    def __init__(self, video_id: str, title: str) -> None:
        self.video_id, self.title, self.channel = video_id, title, ""


def test_a_video_that_does_not_say_karaoke_is_never_suggested(suggestions, queue_manager, fetch):
    fetch.side_effect = lambda seed, proxy=None: [
        (seed, "Seed"),
        ("bbbbbbbbbbb", "Ed Sheeran - Perfect (Official Video)"),
        ("ccccccccccc", "Ed Sheeran - Perfect (Karaoke Version)"),
    ]

    suggestions.on_song_started(uri(SEED))

    assert queue_manager.queue[-1]["file"].startswith("ytstream://ccccccccccc")


def test_non_karaoke_videos_are_suggested_when_the_option_is_on(
    suggestions, queue_manager, fetch, preferences
):
    preferences.set("include_non_karaoke", "True")
    fetch.side_effect = lambda seed, proxy=None: [
        (seed, "Seed"),
        ("bbbbbbbbbbb", "Ed Sheeran - Perfect (Official Video)"),
    ]

    suggestions.on_song_started(uri(SEED))

    assert queue_manager.queue[-1]["file"].startswith("ytstream://bbbbbbbbbbb")


def test_a_mix_without_karaoke_finds_the_karaoke_version_of_a_recommended_song(
    queue_manager, preferences, events, fetch
):
    preferences.set("youtube_suggestions", "True")
    fetch.side_effect = lambda seed, proxy=None: [
        (seed, "Perfect"),
        ("bbbbbbbbbbb", "Shape of You (Official Video)"),
    ]
    searched = []

    def search(query):
        searched.append(query)
        return [_Hit("ddddddddddd", "Shape of You (Karaoke Version)")]

    SuggestionManager(
        queue_manager=queue_manager,
        preferences=preferences,
        events=events,
        fetch=fetch,
        search=search,
        run_async=lambda func, *args: func(*args),
    ).on_song_started(uri(SEED))

    assert searched == ['Shape of You "karaoke"']
    assert queue_manager.queue[-1]["file"].startswith("ytstream://ddddddddddd")


def mixed_mix(seed: str, _proxy: str | None = None) -> list[tuple[str, str]]:
    return [
        (seed, "Seed"),
        ("kkkkkkkkkk1", "Song A (Karaokê)"),
        ("llllllllll1", "Song B official audio"),
        ("kkkkkkkkkk2", "Song C (Karaokê)"),
        ("llllllllll2", "Song D official audio"),
        ("kkkkkkkkkk3", "Song E (Karaokê)"),
        ("llllllllll3", "Song F official audio"),
        ("kkkkkkkkkk4", "Song G (Karaokê)"),
        ("llllllllll4", "Song H official audio"),
    ]


def test_allowing_non_karaoke_swaps_the_waiting_suggestion_for_one_to_listen_to(
    suggestions, queue_manager, preferences, fetch
):
    fetch.side_effect = mixed_mix
    suggestions.on_song_started(uri(SEED))
    assert [item["kind"] for item in suggested(queue_manager)] == ["karaoke"] * SUGGESTIONS_WANTED

    preferences.set("include_non_karaoke", "True")
    suggestions.on_karaoke_filter_changed()

    assert [item["kind"] for item in suggested(queue_manager)] == ["listen"] * SUGGESTIONS_WANTED


def test_turning_non_karaoke_off_swaps_it_back_to_a_karaoke_version(
    suggestions, queue_manager, preferences, fetch
):
    fetch.side_effect = mixed_mix
    preferences.set("include_non_karaoke", "True")
    suggestions.on_karaoke_filter_changed()
    suggestions.on_song_started(uri(SEED))

    preferences.set("include_non_karaoke", "False")
    suggestions.on_karaoke_filter_changed()

    assert [item["kind"] for item in suggested(queue_manager)] == ["karaoke"] * SUGGESTIONS_WANTED


def test_a_karaoke_only_mix_is_searched_for_a_song_to_listen_to(
    suggestions, queue_manager, preferences, fetch
):
    class Hit:
        def __init__(self, video_id: str, title: str) -> None:
            self.video_id, self.title = video_id, title

    fetch.side_effect = lambda seed, _proxy=None: [(seed, "Seed (Karaokê)"), ("kkkkkkkkkk1", "Song (Karaokê)")]
    suggestions._search = lambda query: [Hit("mmmmmmmmmm1", "Song (Official Audio)")]
    suggestions.on_song_started(uri(SEED))
    assert suggested(queue_manager)[0]["kind"] == "karaoke"

    preferences.set("include_non_karaoke", "True")
    suggestions.on_karaoke_filter_changed()

    waiting = suggested(queue_manager)
    assert [item["kind"] for item in waiting] == ["listen"]
    assert waiting[0]["file"].startswith("ytstream://mmmmmmmmmm1")


def test_the_origin_of_the_song_that_left_the_queue_is_remembered(queue_manager):
    queue_manager.enqueue("a.mp4", "Ana", kind="listen")
    queue_manager.enqueue(uri(SEED), "YouTube", suggested=True, kind="karaoke")
    queue_manager.pop_next()

    assert queue_manager.origin_of("a.mp4") == {"kind": "listen", "suggested": False}
    assert queue_manager.origin_of("other.mp4") == {"kind": None, "suggested": False}
    queue_manager.pop_next()
    assert queue_manager.origin_of(uri(SEED)) == {"kind": "karaoke", "suggested": True}


def test_the_number_of_waiting_suggestions_follows_the_setting(
    suggestions, queue_manager, preferences
):
    suggestions.on_song_started(uri(SEED))

    preferences.set("youtube_suggestions_count", "2")
    suggestions.on_count_changed()
    assert len(suggested(queue_manager)) == 2

    preferences.set("youtube_suggestions_count", "6")
    suggestions.on_count_changed()
    assert len(suggested(queue_manager)) == 6


def test_suggestions_skip_other_versions_of_the_song_queued_and_of_each_other(
    suggestions, queue_manager, fetch
):
    fetch.side_effect = lambda seed, proxy=None: [
        (seed, "Seed"),
        ("kkkkkkkkkk1", "Mulher de Fases (Karaokê) - Raimundos"),
        ("kkkkkkkkkk2", "Raimundos - Mulher de Fases | Karaoke Instrumental"),
        ("kkkkkkkkkk3", "Evidências - Chitãozinho (Karaokê)"),
        ("kkkkkkkkkk4", "Evidências Karaokê Playback - Chitãozinho & Xororó"),
        ("kkkkkkkkkk5", "Garota de Ipanema (Karaokê)"),
    ]
    queued = make_yt_stream_uri("qqqqqqqqqq1", "Raimundos - Mulher de Fases")
    queue_manager.enqueue(queued, "Ana")
    suggestions.on_song_started(queued)

    titles = [unquote(item["title"]) for item in suggested(queue_manager)]
    assert len(titles) == 2
    assert not any("Fases" in title for title in titles)
    assert sum("Evid" in title for title in titles) == 1


def test_a_short_mix_is_completed_from_the_mix_of_a_waiting_suggestion(
    suggestions, queue_manager, fetch
):
    mixes = {
        SEED: [(SEED, "Seed"), ("kkkkkkkkkk1", "Song One (Karaokê)")],
        "kkkkkkkkkk1": [
            ("kkkkkkkkkk1", "Song One (Karaokê)"),
            ("kkkkkkkkkk2", "Song Two (Karaokê)"),
            ("kkkkkkkkkk3", "Song Three (Karaokê)"),
            ("kkkkkkkkkk4", "Song Four (Karaokê)"),
        ],
    }
    fetch.side_effect = lambda seed, proxy=None: mixes.get(seed, [])

    suggestions.on_song_started(uri(SEED))

    assert len(suggested(queue_manager)) == SUGGESTIONS_WANTED


def test_a_waiting_suggestion_that_repeats_a_song_in_the_queue_is_removed(
    suggestions, queue_manager, fetch
):
    fetch.side_effect = lambda seed, proxy=None: [
        (seed, "Seed"),
        ("kkkkkkkkkk1", "Mulher de Fases - Pedro e Tiago (Karaokê)"),
        ("kkkkkkkkkk2", "Evidências (Karaokê)"),
    ]
    suggestions.on_song_started(uri(SEED))
    assert any("Fases" in unquote(item["title"]) for item in suggested(queue_manager))

    queue_manager.enqueue(make_yt_stream_uri("qqqqqqqqqq1", "Raimundos - Mulher de Fases"), "Ana")

    assert not any("Fases" in unquote(item["title"]) for item in suggested(queue_manager))


def test_clearing_the_queue_does_not_bring_suggestions_back(suggestions, queue_manager):
    """Clear all means an empty queue and silence: with nothing left to follow, no
    recommendation may be queued, even though the song that was playing is remembered."""
    suggestions.on_song_started(uri(SEED))
    assert suggested(queue_manager)

    queue_manager.queue_clear()

    assert queue_manager.queue == []
    suggestions.ensure_suggestion()
    assert queue_manager.queue == []


def test_a_suggestion_looked_up_before_the_clear_is_dropped(suggestions, queue_manager):
    suggestions.on_song_started(uri(SEED))
    queue_manager.queue_clear()
    suggestions._refresh_epoch = suggestions._epoch - 1  # a lookup that began before the clear

    suggestions._queue_next(SEED)

    assert queue_manager.queue == []
