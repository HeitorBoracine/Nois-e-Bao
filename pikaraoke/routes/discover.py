"""Browse famous karaoke songs from the queue page, and queue one in a tap."""

import logging

from flask import jsonify, request
from flask_smorest import Blueprint
from marshmallow import Schema, ValidationError, fields, validate

from pikaraoke.lib import song_catalog
from pikaraoke.lib.auth import public
from pikaraoke.lib.current_app import get_karaoke_instance
from pikaraoke.lib.singer_manager import SINGER_NAME_MAX_LENGTH
from pikaraoke.lib.youtube_dl import get_search_results, is_karaoke_title, rank_karaoke_results
from pikaraoke.routes.search_api import queue_youtube_song

discover_bp = Blueprint("discover", __name__)

PAGE_SIZE = 10


class DiscoverQueueBody(Schema):
    title = fields.String(required=True, validate=validate.Length(min=1, max=200))
    artist = fields.String(required=True, validate=validate.Length(min=1, max=200))
    song_added_by = fields.String(
        required=True, validate=validate.Length(min=1, max=SINGER_NAME_MAX_LENGTH)
    )


@discover_bp.route("/api/discover", methods=["GET"])
@public
def discover():
    """Ten more songs of the catalog, in the order the visitor's seed fixes."""
    try:
        seed = int(request.args.get("seed", 0))
        offset = max(0, int(request.args.get("offset", 0)))
    except ValueError:
        return jsonify({"results": [], "has_more": False}), 400
    songs, has_more = song_catalog.page(seed, offset, PAGE_SIZE)
    return jsonify(
        {
            "results": [
                {"title": s.title, "artist": s.artist, "group": s.group} for s in songs
            ],
            "has_more": has_more,
            "next_offset": offset + len(songs),
        }
    )


@discover_bp.route("/api/discover/queue", methods=["POST"])
@public
@discover_bp.arguments(DiscoverQueueBody, location="json")
def queue_discovered(form):
    """Find the karaoke video of a catalog song and queue it for the singer."""
    name = form["song_added_by"]
    if not name.strip() or "<" in name or ">" in name:
        raise ValidationError("Invalid singer name", "song_added_by")
    k = get_karaoke_instance()
    title, artist = form["title"], form["artist"]
    try:
        results = rank_karaoke_results(
            get_search_results(f'{title} {artist} "karaoke"', num_results=10), f"{title} {artist}"
        )
    except Exception as exc:  # noqa: BLE001 - reported to the singer, not raised
        logging.warning(f"Discover: search for {title} - {artist} failed: {exc}")
        return jsonify({"status": "error", "message": "Falha ao buscar a música"}), 502
    if not k.preferences.get_or_default("include_non_karaoke"):
        results = [r for r in results if is_karaoke_title(r.title)]
    if not results:
        return jsonify({"status": "error", "message": "Não achei a versão karaokê"}), 404
    return queue_youtube_song(
        k,
        results[0].url,
        name,
        f"{title} - {artist}",
        True,
        karaoke=is_karaoke_title(results[0].title),
    )
