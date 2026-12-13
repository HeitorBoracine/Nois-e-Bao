"""Tests for the song catalog paging and the discover routes."""

from unittest.mock import MagicMock, patch

import pytest
from flask import Flask

from pikaraoke.lib import song_catalog
from pikaraoke.routes.discover import discover_bp


class _Hit:
    def __init__(self, title: str, video_id: str = "abcdefghijk", channel: str = "Canal"):
        self.title = title
        self.video_id = video_id
        self.channel = channel
        self.url = f"https://www.youtube.com/watch?v={video_id}"


def test_catalog_pages_are_deterministic_and_complete():
    first, more = song_catalog.page(7, 0)
    again, _ = song_catalog.page(7, 0)
    assert first == again
    assert len(first) == 10
    assert more is True

    seen = []
    offset = 0
    while True:
        songs, more = song_catalog.page(7, offset)
        seen.extend(songs)
        offset += len(songs)
        if not more:
            break
    assert len(seen) == len(set(seen)) == len(song_catalog.CATALOG)


@pytest.fixture
def client_and_karaoke():
    app = Flask(__name__)
    app.register_blueprint(discover_bp)
    karaoke = MagicMock()
    karaoke.preferences.get_or_default.return_value = False
    app.config["KARAOKE"] = karaoke
    return app.test_client(), karaoke


def test_discover_returns_a_page(client_and_karaoke):
    client, karaoke = client_and_karaoke
    with patch("pikaraoke.routes.discover.get_karaoke_instance", return_value=karaoke):
        data = client.get("/api/discover?seed=3&offset=0").get_json()
    assert len(data["results"]) == 10
    assert data["next_offset"] == 10


def _queue(client, karaoke, hits):
    body = {"title": "Evidências", "artist": "Chitãozinho", "song_added_by": "Ana"}
    with patch("pikaraoke.routes.discover.get_karaoke_instance", return_value=karaoke), patch(
        "pikaraoke.routes.discover.get_search_results", return_value=hits
    ), patch("pikaraoke.routes.discover.queue_youtube_song") as queue:
        queue.return_value = ({"status": "ok"}, 200)
        response = client.post("/api/discover/queue", json=body)
    return response, queue


def test_queue_picks_a_karaoke_title(client_and_karaoke):
    client, karaoke = client_and_karaoke
    hits = [_Hit("Evidencias (cover)", "aaaaaaaaaaa"), _Hit("Evidências - Karaokê", "bbbbbbbbbbb")]
    response, queue = _queue(client, karaoke, hits)
    assert response.status_code == 200
    assert queue.call_args.args[1].endswith("bbbbbbbbbbb")


def test_queue_without_karaoke_version_is_404(client_and_karaoke):
    client, karaoke = client_and_karaoke
    response, queue = _queue(client, karaoke, [_Hit("Evidencias (cover)")])
    assert response.status_code == 404
    queue.assert_not_called()
