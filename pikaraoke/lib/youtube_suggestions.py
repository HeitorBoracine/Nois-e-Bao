"""Keeps the queue going with YouTube's own recommendations.

When the last song in the queue starts playing, the next one is picked from the
YouTube "Mix" of that video (the list YouTube autoplays from) and queued as a
suggestion, so the singer can see it, remove it, or let it play. Only karaoke
versions are suggested (a title that says so), unless "include non-karaoke" is on.
"""

import json
import logging
import re
import subprocess
import threading
import unicodedata
from urllib.parse import unquote
from typing import Any, Callable

from gevent import spawn

from pikaraoke.lib.events import EventSystem
from pikaraoke.lib.preference_manager import PreferenceManager
from pikaraoke.lib.queue_manager import QueueManager, SUGGESTION_SINGER
from pikaraoke.lib.title_formatter import clean_karaoke_title, standardize_song_identity
from pikaraoke.lib.youtube_dl import (
    YOUTUBE_ID_PATTERN,
    _js_runtime_args,
    get_search_results,
    is_karaoke_title,
    rank_karaoke_results,
)
from pikaraoke.lib.youtube_stream import (
    is_yt_stream_uri,
    make_yt_stream_uri,
    parse_yt_stream_uri,
)
from pikaraoke.lib.ytdlp_binary import ytdlp_command

MIX_SIZE = 25
# Bounds of the "suggestions in the queue" setting, applied however the value arrives.
MIN_SUGGESTIONS = 1
MAX_SUGGESTIONS = 10
_MIX_TIMEOUT_S = 40


def fetch_mix(video_id: str, proxy: str | None = None) -> list[tuple[str, str]]:
    """The (video id, title) pairs of the YouTube Mix started by `video_id`.

    The Mix is the closest public stand-in for the video YouTube would autoplay
    next. Empty when yt-dlp fails: a suggestion is never worth an error.
    """
    url = f"https://www.youtube.com/watch?v={video_id}&list=RD{video_id}"
    cmd = ytdlp_command() + [
        "--flat-playlist",
        "--playlist-end",
        str(MIX_SIZE),
        # JSON, because yt-dlp prints plain text in the Windows code page: accents
        # would arrive as broken bytes, JSON escapes them into plain ASCII.
        "--print",
        "%(.{id,title})j",
        "--no-warnings",
    ]
    cmd += _js_runtime_args()
    if proxy:
        cmd += ["--proxy", proxy]
    cmd += ["--", url]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_MIX_TIMEOUT_S,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        logging.warning(f"YouTube suggestions: could not read the Mix of {video_id}: {exc}")
        return []
    if proc.returncode != 0:
        logging.warning(f"YouTube suggestions: yt-dlp failed for {video_id}: {proc.stderr[:300]}")
        return []

    pairs = []
    for line in proc.stdout.splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        found_id = str(entry.get("id") or "")
        if YOUTUBE_ID_PATTERN.fullmatch(found_id):
            pairs.append((found_id, str(entry.get("title") or "").strip() or f"YouTube ({found_id})"))
    return pairs


# Words that say which version of a song a video is, not which song: dropped to compare songs.
_VERSION_WORDS = frozenset(
    (
        "karaoke karaoké instrumental playback version versao official oficial video clipe "
        "hd lyrics letra audio live vivo ao cover completo full original com with sing along "
        "backing track tom key remastered remasterizado"
    ).split()
)


def _song_tokens(title: str) -> frozenset[str]:
    """The words that identify a song in a video title, whatever version it is."""
    plain = unicodedata.normalize("NFKD", clean_karaoke_title(unquote(title)).lower())
    plain = "".join(ch for ch in plain if not unicodedata.combining(ch))
    return frozenset(re.findall(r"[a-z0-9]+", plain)) - _VERSION_WORDS


def _same_song(a: frozenset[str], b: frozenset[str]) -> bool:
    """Whether two titles name one song, whoever sings it or however it is labelled.

    "Raimundos - Mulher de Fases" and "Mulher de Fases - Pedro e Tiago" share the song's
    words, and only the artist differs, so most of the shorter title appearing in the other
    is the sign.
    """
    if not a or not b:
        return False
    smaller = a if len(a) <= len(b) else b
    shared = len(a & b)
    return shared >= min(2, len(smaller)) and shared / len(smaller) >= 0.75


class SuggestionManager:
    """Keeps one YouTube recommendation waiting at the end of the queue."""

    def __init__(
        self,
        queue_manager: QueueManager,
        preferences: PreferenceManager,
        events: EventSystem,
        get_proxy: Callable[[], str | None] = lambda: None,
        fetch: Callable[[str, str | None], list[tuple[str, str]]] = fetch_mix,
        run_async: Callable[..., Any] = spawn,
        search: Callable[[str], list[Any]] = get_search_results,
    ) -> None:
        self._queue = queue_manager
        self._preferences = preferences
        self._get_proxy = get_proxy
        self._fetch = fetch
        self._run_async = run_async
        self._search = search
        # Re-entrant: queueing a suggestion announces a queue update that lands back here.
        self._lock = threading.RLock()
        self._busy = False
        # Unused recommendations per seed video; an empty list means the Mix ran out.
        self._mixes: dict[str, list[tuple[str, str]]] = {}
        self._seen_ids: set[str] = set()
        # The songs already queued, playing or suggested, so another version of one is not offered.
        self._seen_songs: list[frozenset[str]] = []
        self._playing_id: str | None = None
        self._prefetching: set[str] = set()
        # Seed titles, and the seeds whose Mix ran dry of karaoke and was searched instead.
        self._titles: dict[str, str] = {}
        self._searched_listen: set[str] = set()
        # Recommendations skipped for not being karaoke, per seed.
        self._set_aside: dict[str, list[tuple[str, str]]] = {}
        # How many of the next suggestions must be songs to listen to: set when the singer
        # just allowed non-karaoke, so every waiting suggestion follows the new choice.
        self._wants_listen = 0
        # Bumped when the queue is emptied, so a suggestion still being looked up for
        # the old queue is dropped instead of appearing in the new, empty one.
        self._epoch = 0
        self._refresh_epoch = 0
        events.on("queue_update", self.ensure_suggestion)
        events.on("skip_requested", self._on_queue_cleared)
        events.on("queue_cleared", self._on_queue_emptied)
        events.on("song_ended", lambda *_: self._on_song_ended())

    def on_song_started(self, song_path: str) -> None:
        """Called when a song starts playing."""
        with self._lock:
            if is_yt_stream_uri(song_path):
                self._playing_id = parse_yt_stream_uri(song_path)[0]
                self._seen_ids.add(self._playing_id)
            else:
                self._playing_id = None
        self.ensure_suggestion()

    def on_preference_changed(self) -> None:
        """The singer switched suggestions on (queue one now) or off (take it back)."""
        if self._enabled():
            self.ensure_suggestion()
        else:
            self._queue.remove_suggested()

    def on_karaoke_filter_changed(self) -> None:
        """"Include non-karaoke" was flipped: swap the waiting suggestion for the other kind.

        Switching it on turns the suggestion into a song only to listen to, switching it off
        into a karaoke version. One with no equivalent is simply dropped for another song.
        """
        if not self._enabled():
            return
        with self._lock:
            wants = bool(self._preferences.get_or_default("include_non_karaoke"))
            for seed, entries in self._set_aside.items():
                self._mixes.setdefault(seed, []).extend(entries)
            self._set_aside.clear()
            self._wants_listen = self._wanted() if wants else 0
            # The swap may bring back the same song in its other version.
            for item in self._queue.queue:
                if item.get("suggested") and _song_tokens(item["title"]) in self._seen_songs:
                    self._seen_songs.remove(_song_tokens(item["title"]))
        self._queue.remove_suggested()
        self.ensure_suggestion()

    def ensure_suggestion(self, *_args: Any) -> None:
        """Keep one suggestion waiting last in the queue; a waiting one is never replaced."""
        if not self._enabled():
            return
        with self._lock:
            self._remember_songs()
            if self._busy:
                return
            self._drop_repeated_suggestions()
            waiting = [item for item in self._queue.queue if item.get("suggested")]
            if waiting and not all(
                item.get("suggested") for item in self._queue.queue[-len(waiting) :]
            ):
                self._busy = True
                try:
                    for item in waiting:  # in their order, so they all end up last
                        self._queue.move_to_bottom(item["file"])
                finally:
                    self._busy = False
            if len(waiting) >= self._wanted():
                return
            for seed in self._seeds():
                # A swap to a song to listen to may still search, even when the Mix has run dry.
                can_search_listen = bool(self._wants_listen) and seed not in self._searched_listen
                if self._mixes.get(seed) != [] or can_search_listen or self._set_aside.get(seed):
                    break
            else:
                return  # nothing to follow, or every Mix has nothing left to offer
            self._busy = True
            self._refresh_epoch = self._epoch
        self._run_async(self._refresh, seed)

    def _drop_repeated_suggestions(self) -> None:
        """Remove a waiting suggestion that is a song also queued or playing, or already waiting."""
        known = [_song_tokens(item["title"]) for item in self._queue.queue if not item.get("suggested")]
        if self._playing_id in self._titles:
            known.append(_song_tokens(self._titles[self._playing_id]))
        self._busy = True  # the removals announce queue updates that land back here
        try:
            for item in [i for i in self._queue.queue if i.get("suggested")]:
                tokens = _song_tokens(item["title"])
                if any(_same_song(tokens, other) for other in known):
                    self._queue.queue_edit(item["file"], "delete")
                else:
                    known.append(tokens)
        finally:
            self._busy = False

    def _seeds(self) -> list[str]:
        """Videos to take recommendations from, best first.

        One Mix may hold too few songs to fill every suggestion, so the Mix of each waiting
        suggestion (what YouTube would autoplay after it) and of the playing song follow.
        """
        waiting = [
            parse_yt_stream_uri(item["file"])[0]
            for item in reversed(self._queue.queue)
            if item.get("suggested") and is_yt_stream_uri(item["file"])
        ]
        seeds: list[str] = []
        for video_id in [self._seed_id(), *waiting, self._playing_id]:
            if video_id and video_id not in seeds:
                seeds.append(video_id)
        return seeds

    def _remember_songs(self) -> None:
        """Note every song in the queue and the one playing: no suggestion repeats them."""
        titles = [item["title"] for item in self._queue.queue]
        if self._playing_id in self._titles:
            titles.append(self._titles[self._playing_id])
        for title in titles:
            self._remember_song(_song_tokens(title))

    def _remember_song(self, tokens: frozenset[str]) -> None:
        if tokens and tokens not in self._seen_songs:
            self._seen_songs.append(tokens)

    def _wanted(self) -> int:
        """How many suggestions wait at the end of the queue (the singer's setting)."""
        count = self._preferences.get_or_default("youtube_suggestions_count")
        return max(MIN_SUGGESTIONS, min(MAX_SUGGESTIONS, int(count)))

    def on_count_changed(self) -> None:
        """The singer changed how many suggestions to keep: drop the extra ones, or add more."""
        if not self._enabled():
            return
        extra = [item for item in self._queue.queue if item.get("suggested")][self._wanted() :]
        for item in extra:
            self._queue.queue_edit(item["file"], "delete")
        self.ensure_suggestion()

    def _enabled(self) -> bool:
        return bool(self._preferences.get_or_default("youtube_suggestions"))

    def _seed_id(self) -> str | None:
        """The video recommendations follow: the last YouTube song queued, else the one playing."""
        for item in reversed(self._queue.queue):
            if not item.get("suggested") and is_yt_stream_uri(item["file"]):
                return parse_yt_stream_uri(item["file"])[0]
        return self._playing_id

    def _on_song_ended(self) -> None:
        with self._lock:
            self._playing_id = None

    def _on_queue_cleared(self) -> None:
        with self._lock:
            self._playing_id = None

    def _on_queue_emptied(self) -> None:
        """"Clear all" was pressed: nothing is left to follow, so no suggestion is wanted."""
        with self._lock:
            self._playing_id = None
            self._epoch += 1

    def _refresh(self, seed: str) -> None:
        """Queue the next recommendation for `seed`."""
        try:
            with self._lock:
                needs_mix = seed not in self._mixes
            # Outside the lock: reading the Mix takes seconds and must not stall playback.
            mix = self._fetch(seed, self._get_proxy()) if needs_mix else []
            if needs_mix:
                with self._lock:
                    self._titles.update(dict(mix))
                    self._mixes[seed] = [pair for pair in mix if pair[0] not in self._seen_ids]
            self._queue_next(seed)
        finally:
            with self._lock:
                self._busy = False
        # A song may have been queued while this ran.
        self.ensure_suggestion()

    def _prefetch(self, video_id: str) -> None:
        """Read the Mix of a suggestion ahead of time so the one after it appears instantly."""
        with self._lock:
            if video_id in self._mixes or video_id in self._prefetching:
                return
            self._prefetching.add(video_id)
        try:
            mix = self._fetch(video_id, self._get_proxy())
            with self._lock:
                self._titles.update(dict(mix))
                self._mixes.setdefault(video_id, mix)
        finally:
            with self._lock:
                self._prefetching.discard(video_id)

    def _pick_candidate(self, seed: str, strict: bool = False) -> tuple[str, str] | None:
        """Take the next unplayed, unqueued recommendation of the Mix of `seed`."""
        with self._lock:
            if seed not in self._seeds():
                return None
            candidates = self._mixes[seed]
            # The Mix starts with the seed itself, and a song still waiting in the queue
            # has not been played yet, so neither is in the seen set.
            queued_ids = {
                parse_yt_stream_uri(item["file"])[0]
                for item in self._queue.queue
                if is_yt_stream_uri(item["file"])
            }
            karaoke_only = not self._preferences.get_or_default("include_non_karaoke")
            listen_first = bool(self._wants_listen) and not karaoke_only
            fallback: tuple[str, str] | None = None
            for entry in list(candidates):
                video_id, title = entry
                if video_id == seed or video_id in queued_ids or video_id in self._seen_ids:
                    candidates.remove(entry)
                    continue
                tokens = _song_tokens(title)
                if any(_same_song(tokens, seen) for seen in self._seen_songs):
                    candidates.remove(entry)  # another version of a song already around
                    continue
                if karaoke_only and not is_karaoke_title(title):
                    # Not thrown away: allowing non-karaoke later brings it back.
                    candidates.remove(entry)
                    self._set_aside.setdefault(seed, []).append(entry)
                    continue
                if listen_first and is_karaoke_title(title):
                    # Kept for later (or for the fallback below), not thrown away.
                    fallback = fallback or entry
                    continue
                return self._take(entry, candidates)
            # `strict` is the swap to a song only to listen to: a karaoke one is no answer.
            if fallback is not None and not strict:
                return self._take(fallback, candidates)
        return None

    def _take(self, entry: tuple[str, str], candidates: list[tuple[str, str]]) -> tuple[str, str]:
        candidates.remove(entry)
        self._seen_ids.add(entry[0])
        self._remember_song(_song_tokens(entry[1]))
        self._wants_listen = max(0, self._wants_listen - 1)
        return entry

    def _search_karaoke_like(self, seed: str) -> None:
        """The Mix had no karaoke left: find the karaoke version of a song it recommended.

        The recommended song is a different one from `seed`; only its version changes.
        """
        with self._lock:
            aside = self._set_aside.get(seed)
            if not aside:
                return
            _video_id, title = aside.pop(0)
        query = clean_karaoke_title(title)
        try:
            found = rank_karaoke_results(self._search(f'{query} "karaoke"'), query)
        except Exception as exc:  # noqa: BLE001 - a suggestion is never worth an error
            logging.warning(f"YouTube suggestions: karaoke search for {query} failed: {exc}")
            return
        with self._lock:
            self._mixes[seed] = [(r.video_id, r.title) for r in found if r.video_id != seed]

    def _search_listen_like(self, seed: str) -> None:
        """The Mix is all karaoke: look for the original recordings of the seed instead."""
        with self._lock:
            title = self._titles.get(seed)
            if not title or seed in self._searched_listen:
                return
            self._searched_listen.add(seed)
        try:
            found = self._search(clean_karaoke_title(title))
        except Exception as exc:  # noqa: BLE001 - a suggestion is never worth an error
            logging.warning(f"YouTube suggestions: search for {seed} failed: {exc}")
            return
        with self._lock:
            heard = [(r.video_id, r.title) for r in found if not is_karaoke_title(r.title)]
            self._mixes[seed] = heard + self._mixes.get(seed, [])

    def _queue_next(self, seed: str) -> None:
        wants_listen = bool(self._wants_listen) and bool(
            self._preferences.get_or_default("include_non_karaoke")
        )
        picked = self._pick_candidate(seed, strict=wants_listen)
        if picked is None and wants_listen:
            self._search_listen_like(seed)
            picked = self._pick_candidate(seed, strict=True)
        if picked is None:
            picked = self._pick_candidate(seed)
        # Each search costs seconds, so a few songs of the Mix are tried per round.
        for _ in range(3):
            if picked is not None or self._preferences.get_or_default("include_non_karaoke"):
                break
            self._search_karaoke_like(seed)
            picked = self._pick_candidate(seed)
        if picked is None:
            return
        video_id, raw_title = picked
        # Same catalog clean-up the search results get, outside the lock: it is a network call.
        title = standardize_song_identity(raw_title)[0] or raw_title
        if self._epoch != self._refresh_epoch:
            return  # the queue was cleared while this was being looked up
        result = self._queue.enqueue(
            make_yt_stream_uri(video_id, title),
            SUGGESTION_SINGER,
            log_action=False,
            suggested=True,
            kind="karaoke" if is_karaoke_title(raw_title) else "listen",
        )
        if result[0]:
            logging.info(f"YouTube suggestion queued: {title}")
            self._run_async(self._prefetch, video_id)
