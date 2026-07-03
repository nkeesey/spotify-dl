import urllib.request
from os import path
import os
import shutil
import multiprocessing
import subprocess
import glob as globlib
from dataclasses import dataclass
from datetime import datetime, timezone
import re
import unicodedata

import json
import mutagen
import csv
import yt_dlp
import ytmusicapi
from mutagen.easyid3 import EasyID3
from mutagen.id3 import APIC, ID3
from mutagen.mp3 import MP3
from spotify_dl.scaffold import log
from spotify_dl.utils import sanitize
from spotify_dl.constants import DOWNLOAD_LIST
from spotify_dl.verification import (
    verification_options_from_kwargs,
    verify_audio_file,
)


@dataclass(frozen=True)
class YoutubeSearchQuery:
    query: str
    source_filter: str


@dataclass(frozen=True)
class YoutubeCandidate:
    video_id: str | None
    title: str
    artists: list[str]
    album: str | None
    duration_seconds: int | None
    explicit: bool | None
    result_type: str | None
    video_type: str | None
    source_query: str
    source_filter: str | None
    raw: dict


@dataclass(frozen=True)
class MatchDecision:
    score: int
    accepted: bool
    review: bool
    reasons: list[str]
    hard_reject_reasons: list[str]
    candidate: YoutubeCandidate


@dataclass(frozen=True)
class CandidateSelection:
    accepted: MatchDecision | None
    decisions: list[MatchDecision]


@dataclass(frozen=True)
class MatchingOptions:
    match_threshold: int
    duration_tolerance: int
    allow_low_confidence: bool
    write_match_report: bool


MATCH_ACCEPT_SCORE = 80
MATCH_REVIEW_SCORE = 65
MATCH_MAX_DURATION_DELTA_SECONDS = 10
REVIEW_FILENAME = ".spotify_dl_review.jsonl"
MATCH_RESULTS_FILENAME = ".spotify_dl_match_results.jsonl"

STRICT_VERSION_TERMS = {"cover", "karaoke", "tribute", "sped up", "slowed", "nightcore"}
VERSION_TERMS = STRICT_VERSION_TERMS | {
    "live",
    "remix",
    "extended",
    "radio edit",
    "remaster",
    "instrumental",
}


ARTIST_SPLIT_RE = re.compile(
    r"\s*(?:,|&|/|\bx\b|\bfeat\.?|\bft\.?|\bfeaturing\b|\bwith\b)\s*",
    re.IGNORECASE,
)


def normalize_text(value):
    if value is None:
        return ""
    ascii_text = (
        unicodedata.normalize("NFKD", str(value))
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    normalized = re.sub(r"[^A-Za-z0-9]+", " ", ascii_text.lower())
    return " ".join(normalized.split())


def split_artists(value):
    if value is None:
        return []

    if isinstance(value, dict):
        value = value.get("name")

    if isinstance(value, (list, tuple)):
        artists = []
        for item in value:
            artists.extend(split_artists(item))
        return artists

    artists = []
    for artist in ARTIST_SPLIT_RE.split(str(value)):
        artist = artist.strip()
        if artist:
            artists.append(artist)
    return artists


def parse_duration_seconds(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value

    parts = str(value).strip().split(":")
    if not all(part.isdigit() for part in parts):
        return None
    if len(parts) == 1:
        return int(parts[0])
    if len(parts) not in (2, 3):
        return None

    total = 0
    for part in parts:
        total = (total * 60) + int(part)
    return total


def spotify_track_terms(song):
    duration_ms = song.get("duration_ms")
    try:
        duration_seconds = round(duration_ms / 1000) if duration_ms is not None else None
    except TypeError:
        duration_seconds = None

    raw_artists = split_artists(song.get("artist"))
    return {
        "title": normalize_text(song.get("name")),
        "artist": normalize_text(song.get("artist")),
        "artists": [normalize_text(artist) for artist in raw_artists],
        "album": normalize_text(song.get("album")),
        "duration_seconds": duration_seconds,
        "explicit": bool(song.get("explicit", False)),
        "raw_title": song.get("name"),
        "raw_artist": song.get("artist"),
        "raw_artists": raw_artists,
        "raw_album": song.get("album"),
    }


def ytmusic_result_to_candidate(result, query, source_filter=None):
    album = result.get("album")
    if isinstance(album, dict):
        album = album.get("name")

    duration_seconds = (
        result.get("duration_seconds")
        if result.get("duration_seconds") is not None
        else parse_duration_seconds(result.get("duration"))
    )

    explicit = result.get("explicit")
    if explicit is not None:
        explicit = bool(explicit)

    return YoutubeCandidate(
        video_id=result.get("videoId"),
        title=result.get("title") or "",
        artists=split_artists(result.get("artists")),
        album=album,
        duration_seconds=duration_seconds,
        explicit=explicit,
        result_type=result.get("resultType"),
        video_type=result.get("videoType"),
        source_query=query,
        source_filter=source_filter,
        raw=result,
    )


def candidate_source_priority(candidate):
    source_priority = {"songs": 2, "videos": 1}.get(candidate.source_filter, 0)
    completeness = sum(
        [
            bool(candidate.title),
            bool(candidate.artists),
            candidate.duration_seconds is not None,
            bool(candidate.album),
        ]
    )
    return source_priority, completeness


def dedupe_candidates(candidates):
    deduped = {}
    for candidate in candidates:
        if not candidate.video_id:
            deduped[id(candidate)] = candidate
            continue
        current = deduped.get(candidate.video_id)
        if current is None or candidate_source_priority(candidate) > candidate_source_priority(current):
            deduped[candidate.video_id] = candidate
    return list(deduped.values())


def contains_version_terms(text):
    normalized = normalize_text(text)
    padded = f" {normalized} "
    return {
        term
        for term in VERSION_TERMS
        if f" {normalize_text(term)} " in padded
    }


def candidate_has_unexpected_version_terms(song_terms, candidate_terms):
    return candidate_terms - song_terms


def artist_token_set(artist):
    return {
        token
        for token in normalize_text(artist).split()
        if token not in {"the", "and", "a", "an"}
    }


def artists_overlap(spotify_artists, candidate_artists):
    for spotify_artist in spotify_artists:
        spotify_tokens = artist_token_set(spotify_artist)
        if not spotify_tokens:
            continue
        for candidate_artist in candidate_artists:
            candidate_tokens = artist_token_set(candidate_artist)
            if normalize_text(spotify_artist) == normalize_text(candidate_artist):
                return True
            if spotify_tokens and candidate_tokens and spotify_tokens.intersection(candidate_tokens):
                return True
    return False


def title_tokens_match(spotify_title, candidate_title):
    spotify_tokens = set(spotify_title.split())
    candidate_tokens = set(candidate_title.split())
    if not spotify_tokens or not candidate_tokens:
        return False
    return spotify_tokens.issubset(candidate_tokens) or candidate_tokens.issubset(spotify_tokens)


def coerce_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in {"1", "true", "t", "yes", "y", "on"}
    return bool(value)


def matching_options_from_kwargs(kwargs):
    return MatchingOptions(
        match_threshold=int(kwargs.get("match_threshold", MATCH_ACCEPT_SCORE)),
        duration_tolerance=int(
            kwargs.get("duration_tolerance", MATCH_MAX_DURATION_DELTA_SECONDS)
        ),
        allow_low_confidence=coerce_bool(kwargs.get("allow_low_confidence"), False),
        write_match_report=coerce_bool(kwargs.get("write_match_report"), True),
    )


def score_candidate(song, candidate, options=None):
    options = options or matching_options_from_kwargs({})
    song_terms = spotify_track_terms(song)
    candidate_title = normalize_text(candidate.title)
    candidate_album = normalize_text(candidate.album)
    candidate_artists = [normalize_text(artist) for artist in candidate.artists]
    reasons = []
    hard_reject_reasons = []
    score = 0

    if not candidate.video_id:
        hard_reject_reasons.append("missing video id")

    if song_terms["artists"] and candidate_artists and not artists_overlap(song_terms["artists"], candidate_artists):
        hard_reject_reasons.append("artist mismatch")

    song_version_terms = contains_version_terms(f"{song_terms['title']} {song_terms['album']}")
    candidate_version_terms = contains_version_terms(f"{candidate_title} {candidate_album}")
    unexpected_version_terms = candidate_has_unexpected_version_terms(
        song_version_terms, candidate_version_terms
    )
    for term in sorted(unexpected_version_terms):
        hard_reject_reasons.append(f"unexpected version term: {term}")

    spotify_duration = song_terms["duration_seconds"]
    candidate_duration = candidate.duration_seconds
    duration_delta = None
    compatible_version_terms = bool(song_version_terms.intersection(candidate_version_terms))
    if spotify_duration is not None and candidate_duration is not None:
        duration_delta = abs(spotify_duration - candidate_duration)
        if (
            duration_delta > options.duration_tolerance
            and not compatible_version_terms
        ):
            hard_reject_reasons.append(
                f"duration mismatch: {duration_delta}s"
            )
        if spotify_duration >= 120 and candidate_duration < 60:
            hard_reject_reasons.append("candidate duration under 60s")
        if candidate_duration > 720 and duration_delta > options.duration_tolerance:
            hard_reject_reasons.append("candidate duration over 720s")
    elif candidate_duration is not None and candidate_duration > 720:
        hard_reject_reasons.append("candidate duration over 720s")

    if hard_reject_reasons:
        return MatchDecision(
            score=0,
            accepted=False,
            review=False,
            reasons=reasons,
            hard_reject_reasons=hard_reject_reasons,
            candidate=candidate,
        )

    if song_terms["title"] and candidate_title == song_terms["title"]:
        score += 35
        reasons.append("exact title match +35")
    elif title_tokens_match(song_terms["title"], candidate_title):
        score += 25
        reasons.append("title token containment +25")

    if song_terms["artists"] and candidate_artists:
        if artists_overlap(song_terms["artists"][:1], candidate_artists[:1]):
            score += 25
            reasons.append("primary artist match +25")
        if (
            artists_overlap(song_terms["artists"][1:], candidate_artists)
            or artists_overlap(song_terms["artists"], candidate_artists[1:])
        ):
            score += 10
            reasons.append("artist overlap +10")
    elif not candidate_artists:
        score -= 10
        reasons.append("missing artists -10")

    if song_terms["album"] and candidate_album and song_terms["album"] == candidate_album:
        score += 8
        reasons.append("album match +8")

    if duration_delta is not None:
        if duration_delta <= 2:
            score += 15
            reasons.append("duration within 2s +15")
        elif duration_delta <= 5:
            score += 10
            reasons.append("duration within 5s +10")
        elif duration_delta <= options.duration_tolerance:
            score += 5
            reasons.append(f"duration within {options.duration_tolerance}s +5")
    elif spotify_duration is not None:
        score -= 5
        reasons.append("missing candidate duration -5")

    if candidate.result_type == "song":
        score += 12
        reasons.append("YouTube Music song result +12")

    if candidate.video_type:
        score += 5
        reasons.append("video type present +5")

    if candidate.explicit is not None and candidate.explicit != song_terms["explicit"]:
        score -= 10
        reasons.append("explicit mismatch -10")

    if candidate.source_filter == "videos":
        score -= 8
        reasons.append("generic videos source -8")

    accepted = score >= options.match_threshold
    review = MATCH_REVIEW_SCORE <= score < options.match_threshold
    return MatchDecision(
        score=score,
        accepted=accepted,
        review=review,
        reasons=reasons,
        hard_reject_reasons=[],
        candidate=candidate,
    )


def score_candidates(song, candidates, options=None):
    options = options or matching_options_from_kwargs({})
    decisions = [score_candidate(song, candidate, options) for candidate in candidates]
    return sorted(
        decisions,
        key=lambda decision: (
            not decision.hard_reject_reasons,
            decision.score,
        ),
        reverse=True,
    )


def best_candidate_match(song, candidates, options=None):
    options = options or matching_options_from_kwargs({})
    for decision in score_candidates(song, candidates, options):
        if decision.accepted:
            return decision
    return None


def clean_youtube_query(value):
    return str(value or "").replace(":", "").replace('"', "").strip()


def build_youtube_search_queries(song):
    queries = []

    isrc = clean_youtube_query(song.get("isrc"))
    if isrc:
        queries.append(YoutubeSearchQuery(isrc, "songs"))

    artist = clean_youtube_query(song.get("artist"))
    title = clean_youtube_query(song.get("name"))
    album = clean_youtube_query(song.get("album"))

    if artist and title:
        queries.append(YoutubeSearchQuery(f"{artist} - {title}", "songs"))
    elif title:
        queries.append(YoutubeSearchQuery(title, "songs"))

    if artist and title and album:
        queries.append(YoutubeSearchQuery(f"{artist} {title} {album}", "songs"))

    deduped = []
    seen = set()
    for query in queries:
        key = (query.query, query.source_filter)
        if key not in seen:
            deduped.append(query)
            seen.add(key)
    return deduped


def video_fallback_query(song):
    queries = build_youtube_search_queries(song)
    isrc = clean_youtube_query(song.get("isrc"))
    for query in queries:
        if query.query != isrc:
            return YoutubeSearchQuery(query.query, "videos")
    if queries:
        return YoutubeSearchQuery(queries[-1].query, "videos")
    return None


def search_youtube_candidates(song, ym, options=None):
    options = options or matching_options_from_kwargs({})
    candidates = []
    for query in build_youtube_search_queries(song):
        log.debug("Searching YouTube Music for %s with filter=%s", query.query, query.source_filter)
        search_results = ym.search(query.query, filter=query.source_filter) or []
        candidates.extend(
            ytmusic_result_to_candidate(result, query.query, query.source_filter)
            for result in search_results
        )

    candidates = dedupe_candidates(candidates)
    if best_candidate_match(song, candidates, options) is not None:
        return candidates

    fallback = video_fallback_query(song)
    if fallback is None:
        return candidates

    log.warning(
        "No accepted YouTube Music song match for %s - %s, retrying videos.",
        song.get("artist"),
        song.get("name"),
    )
    search_results = ym.search(fallback.query, filter=fallback.source_filter) or []
    candidates.extend(
        ytmusic_result_to_candidate(result, fallback.query, fallback.source_filter)
        for result in search_results
    )
    return dedupe_candidates(candidates)


def select_youtube_candidate(song, ym, options=None):
    options = options or matching_options_from_kwargs({})
    candidates = search_youtube_candidates(song, ym, options)
    decisions = score_candidates(song, candidates, options)
    accepted = next((decision for decision in decisions if decision.accepted), None)
    if accepted is None and options.allow_low_confidence:
        accepted = next((decision for decision in decisions if decision.review), None)
    if accepted is not None:
        log.info(
            "Selected YouTube candidate for %s - %s: %s score=%s reasons=%s",
            song.get("artist"),
            song.get("name"),
            accepted.candidate.video_id,
            accepted.score,
            "; ".join(accepted.reasons),
        )
    return CandidateSelection(accepted=accepted, decisions=decisions)


def describe_match_decision(decision):
    candidate = decision.candidate
    artists = ", ".join(candidate.artists) if candidate.artists else "unknown artist"
    reasons = decision.hard_reject_reasons or decision.reasons or ["no scoring reasons"]
    return (
        f"{artists} - {candidate.title} "
        f"({candidate.video_id or 'no video id'}) "
        f"score={decision.score}; {'; '.join(reasons)}"
    )


def log_unaccepted_match(song, selection):
    if selection.decisions:
        log.warning(
            "Skipping %s - %s: no accepted YouTube match. Top candidate: %s",
            song.get("artist"),
            song.get("name"),
            describe_match_decision(selection.decisions[0]),
        )
    else:
        log.error(
            "Skipping %s - %s: no YouTube Music candidates found.",
            song.get("artist"),
            song.get("name"),
        )


def match_failure_status(selection):
    if not selection.decisions:
        return "no_candidates"
    if all(decision.hard_reject_reasons for decision in selection.decisions):
        return "hard_rejected"
    return "low_confidence"


def decision_review_dict(decision):
    candidate = decision.candidate
    return {
        "score": decision.score,
        "accepted": decision.accepted,
        "review": decision.review,
        "reasons": decision.reasons,
        "hard_reject_reasons": decision.hard_reject_reasons,
        "candidate": {
            "video_id": candidate.video_id,
            "title": candidate.title,
            "artists": candidate.artists,
            "album": candidate.album,
            "duration_seconds": candidate.duration_seconds,
            "explicit": candidate.explicit,
            "result_type": candidate.result_type,
            "video_type": candidate.video_type,
            "source_query": candidate.source_query,
            "source_filter": candidate.source_filter,
        },
    }


def review_queries(decisions):
    queries = []
    seen = set()
    for decision in decisions:
        candidate = decision.candidate
        key = (candidate.source_query, candidate.source_filter)
        if key in seen:
            continue
        seen.add(key)
        queries.append(
            {
                "query": candidate.source_query,
                "source_filter": candidate.source_filter,
            }
        )
    return queries


def review_entry_for_selection(song, selection, status, verification_failures=None):
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "status": status,
        "spotify": {
            "spotify_id": song.get("spotify_id"),
            "name": song.get("name"),
            "artist": song.get("artist"),
            "album": song.get("album"),
            "duration_ms": song.get("duration_ms"),
            "isrc": song.get("isrc"),
            "explicit": song.get("explicit", False),
            "track_url": song.get("track_url"),
        },
        "queries": review_queries(selection.decisions),
        "top_candidates": [
            decision_review_dict(decision)
            for decision in selection.decisions[:5]
        ],
    }
    if verification_failures:
        entry["verification_failures"] = verification_failures
    return entry


def append_review_entry(output_dir, entry):
    os.makedirs(output_dir, exist_ok=True)
    review_path = path.join(output_dir, REVIEW_FILENAME)
    with open(review_path, "a", encoding="utf-8") as review_file:
        review_file.write(json.dumps(entry, sort_keys=True) + "\n")


def write_match_review(output_dir, song, selection, status=None, verification_failures=None):
    status = status or match_failure_status(selection)
    entry = review_entry_for_selection(song, selection, status, verification_failures)
    append_review_entry(output_dir, entry)
    return entry


def match_result_entry(song, decision, filename, verification_result=None):
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "spotify_id": song.get("spotify_id"),
        "filename": filename,
        "youtube_id": decision.candidate.video_id,
        "match_score": decision.score,
        "match_reasons": decision.reasons,
        "isrc": song.get("isrc"),
        "duration_ms": song.get("duration_ms"),
        "verified": False,
        "verified_at": None,
        "verification_provider": None,
    }
    if verification_result and verification_result.verified:
        entry.update(
            {
                "verified": True,
                "verified_at": datetime.now(timezone.utc)
                .isoformat()
                .replace("+00:00", "Z"),
                "verification_provider": verification_result.provider,
                "verification_score": verification_result.score,
                "verification_reasons": verification_result.reasons,
            }
        )
    return entry


def append_match_result(output_dir, entry):
    os.makedirs(output_dir, exist_ok=True)
    result_path = path.join(output_dir, MATCH_RESULTS_FILENAME)
    with open(result_path, "a", encoding="utf-8") as result_file:
        result_file.write(json.dumps(entry, sort_keys=True) + "\n")


def load_match_results(output_dir):
    result_path = path.join(output_dir, MATCH_RESULTS_FILENAME)
    if not path.exists(result_path):
        return {}

    results = {}
    with open(result_path, "r", encoding="utf-8") as result_file:
        for line in result_file:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            spotify_id = entry.get("spotify_id")
            if spotify_id:
                results[spotify_id] = entry
    return results


def convert_webm_to_mp3(webm_path, mp3_path):
    """
    Convert a WebM file to MP3 using ffmpeg.
    Returns True if successful, False otherwise.
    """
    try:
        result = subprocess.run(
            [
                "ffmpeg", "-i", webm_path,
                "-vn", "-ab", "192k", "-ar", "44100",
                "-y", mp3_path
            ],
            capture_output=True,
            text=True,
            timeout=120
        )
        if result.returncode == 0 and path.exists(mp3_path):
            log.info("Converted orphan WebM to MP3: %s", path.basename(mp3_path))
            return True
        else:
            log.warning("FFmpeg conversion failed for %s: %s", webm_path, result.stderr[:200])
            return False
    except subprocess.TimeoutExpired:
        log.warning("FFmpeg conversion timed out for %s", webm_path)
        return False
    except Exception as e:
        log.warning("Failed to convert %s: %s", webm_path, e)
        return False


def recover_orphan_webm(file_path):
    """
    Check for orphan WebM file and convert to MP3 if found.
    Returns True if MP3 now exists (either converted or already existed).
    """
    mp3_path = f"{file_path}.mp3"

    # MP3 already exists
    if path.exists(mp3_path):
        return True

    # Look for any WebM file with this base path
    webm_pattern = f"{file_path}.*"
    webm_files = [f for f in globlib.glob(webm_pattern)
                  if f.endswith(('.webm', '.m4a', '.opus', '.ogg'))]

    if webm_files:
        webm_path = webm_files[0]
        log.info("Found orphan audio file: %s", path.basename(webm_path))
        if convert_webm_to_mp3(webm_path, mp3_path):
            # Clean up the source file after successful conversion
            try:
                os.remove(webm_path)
                log.info("Cleaned up: %s", path.basename(webm_path))
            except OSError:
                pass
            return True

    return False


def cleanup_webm_after_download(file_path):
    """
    Clean up WebM/audio source files after successful MP3 conversion.
    """
    mp3_path = f"{file_path}.mp3"
    if not path.exists(mp3_path):
        return

    # Find and remove any leftover source files
    webm_pattern = f"{file_path}.*"
    for f in globlib.glob(webm_pattern):
        if f.endswith(('.webm', '.m4a', '.opus', '.ogg')):
            try:
                os.remove(f)
                log.debug("Cleaned up source file: %s", path.basename(f))
            except OSError:
                pass


def cleanup_download_artifacts(file_path):
    for file_name in globlib.glob(f"{file_path}.*"):
        try:
            os.remove(file_name)
        except OSError:
            pass


def downloadable_match_decisions(selection, options):
    decisions = []
    seen = set()
    for decision in [selection.accepted] + selection.decisions:
        if decision is None or not decision.candidate.video_id:
            continue
        if decision.hard_reject_reasons:
            continue
        if not decision.accepted and not (options.allow_low_confidence and decision.review):
            continue
        video_id = decision.candidate.video_id
        if video_id in seen:
            continue
        seen.add(video_id)
        decisions.append(decision)
    return decisions


def youtube_dl_options(kwargs, outtmpl, sponsorblock_postprocessor, name, artist, album):
    ydl_opts = {
        "proxy": kwargs.get("proxy"),
        "default_search": "ytsearch",
        "format": "bestaudio/best",
        "outtmpl": outtmpl,
        "postprocessors": sponsorblock_postprocessor.copy(),
        "noplaylist": True,
        "no_color": False,
        "postprocessor_args": [
            "-metadata",
            "title=" + name,
            "-metadata",
            "artist=" + artist,
            "-metadata",
            "album=" + album,
        ],
    }
    if kwargs.get("cookies_from_browser"):
        ydl_opts["cookiesfrombrowser"] = (kwargs["cookies_from_browser"],)
    if not kwargs["skip_mp3"]:
        ydl_opts["postprocessors"].append(
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        )
    return ydl_opts


def download_match_decision(
    decision,
    file_path,
    kwargs,
    sponsorblock_postprocessor,
    name,
    artist,
    album,
):
    video_id = decision.candidate.video_id
    outtmpl = f"{file_path}.%(ext)s"
    ydl_opts = youtube_dl_options(
        kwargs, outtmpl, sponsorblock_postprocessor, name, artist, album
    )
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            ydl.download([f"https://music.youtube.com/watch?v={video_id}"])
        except Exception as e:  # skipcq: PYL-W0703
            log.debug(e)
            return False
    return True


def verification_failure_dict(decision, result):
    return {
        "youtube_id": decision.candidate.video_id,
        "score": decision.score,
        "verification_score": result.score,
        "verification_reasons": result.reasons,
        "verification_error": result.error,
    }


def default_filename(**kwargs):
    """name without number"""
    return sanitize(
        f"{kwargs['artist']} - {kwargs['name']}", "#"
    )  # youtube-dl automatically replaces with #


def playlist_num_filename(**kwargs):
    """name with track number"""
    return f"{kwargs['track_num']} - {default_filename(**kwargs)}"


def dump_json(songs, **kwargs):
    """
    Outputs the JSON response of ydl.extract_info to stdout
    :param songs: the songs for which the JSON should be output
    """
    options = matching_options_from_kwargs(kwargs)
    for song in songs:
        ydl_opts = {"quiet": True}

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            try:
                with ytmusicapi.YTMusic() as ym:
                    selection = select_youtube_candidate(song, ym, options)
                    if selection.accepted is None:
                        log_unaccepted_match(song, selection)
                        if options.write_match_report:
                            write_match_review(os.getcwd(), song, selection)
                        print(
                            f"Failed to download {song.get('name')}, make sure yt_dlp is up to date"
                        )
                        continue

                    video_id = selection.accepted.candidate.video_id
                    ytJson = ydl.extract_info(f"https://music.youtube.com/watch?v={video_id}", False)
                print(json.dumps([ytJson]))  # insert into array so that the format stays the same
            except Exception as e:  # skipcq: PYL-W0703
                log.debug(e)
                print(
                    f"Failed to download {song.get('name')}, make sure yt_dlp is up to date"
                )
                continue


def write_tracks(tracks_file, song_dict):
    """
    Writes the information of all tracks in the playlist[s] to a text file in csv kind of format
    This includins the name, artist, and spotify URL. Each is delimited by a comma.
    :param tracks_file: name of file towhich the songs are to be written
    :param song_dict: the songs to be written to tracks_file
    """
    track_db = []

    with open(tracks_file, "w+", encoding="utf-8", newline="") as file_out:
        i = 0
        writer = csv.writer(file_out, delimiter=";")
        for url_dict in song_dict["urls"]:
            for track in url_dict["songs"]:
                track_url = track["track_url"]  # here
                track_name = track["name"]
                track_artist = track["artist"]
                track_num = track["num"]
                track_album = track["album"]
                track_tempo = track["tempo"]
                track["save_path"] = url_dict["save_path"]
                track_db.append(track)
                track_index = i
                i += 1
                csv_row = [
                    track_name,
                    track_artist,
                    track_url,
                    str(track_num),
                    track_album,
                    str(track_tempo),
                    str(track_index),
                ]
                try:
                    writer.writerow(csv_row)
                except UnicodeEncodeError:
                    print(
                        "Track named {track_name} failed due to an encoding error. This is \
                        most likely due to this song having a non-English name."
                    )
    return track_db


def set_tags(temp, filename, kwargs):
    """
     sets song tags after they are downloaded
    :param temp: contains index used to obtain more info about song being editted
    :param filename: location of song whose tags are to be editted
    :param kwargs: a dictionary of extra arguments to be used in tag editing
    """
    song = kwargs["track_db"][int(temp[-1])]
    try:
        song_file = MP3(filename, ID3=EasyID3)
    except mutagen.MutagenError as e:
        log.debug(e)
        print(
            f"Failed to download: {filename}, please ensure YouTubeDL is up-to-date. "
        )

        return
    song_file["date"] = song.get("year")
    if kwargs["keep_playlist_order"]:
        song_file["tracknumber"] = str(song.get("playlist_num"))
    else:
        song_file["tracknumber"] = (
            str(song.get("num")) + "/" + str(song.get("num_tracks"))
        )

    song_file["genre"] = song.get("genre")
    if song.get("tempo") is not None:
        song_file["bpm"] = str(song.get("tempo"))
    song_file.save()
    song_file = MP3(filename, ID3=ID3)
    cover = song.get("cover")
    if cover is not None:
        if cover.lower().startswith("http"):
            req = urllib.request.Request(cover)
        else:
            raise ValueError from None
        with urllib.request.urlopen(req) as resp:  # nosec
            song_file.tags["APIC"] = APIC(
                encoding=3,
                mime="image/jpeg",
                type=3,
                desc="Cover",
                data=resp.read(),
            )
    song_file.save()


def find_and_download_songs(kwargs):
    """
    function handles actual download of the songs
    the ytmusicapi lib is used to search for songs and get best url via YT Music
    :param kwargs: dictionary of key value arguments to be used in download
    """
    sponsorblock_postprocessor = []
    options = matching_options_from_kwargs(kwargs)
    verification_options = verification_options_from_kwargs(kwargs)
    reference_file = kwargs["reference_file"]
    files = {}
    with open(reference_file, "r", encoding="utf-8") as file:
        for line in file:
            temp = line.split(";")
            name, artist, album, i = (
                temp[0],
                temp[1],
                temp[4],
                int(temp[-1].replace("\n", "")),
            )

            query = f"{artist} - {name}".replace(":", "").replace('"', "")
            print(f"Initiating download for {query}.")

            file_name = kwargs["file_name_f"](
                name=name, artist=artist, track_num=kwargs["track_db"][i].get("playlist_num")
            )

            if kwargs["use_sponsorblock"][0].lower() == "y":
                sponsorblock_postprocessor = [
                    {
                        "key": "SponsorBlock",
                        "categories": ["skip_non_music_sections"],
                    },
                    {
                        "key": "ModifyChapters",
                        "remove_sponsor_segments": ["music_offtopic"],
                        "force_keyframes": True,
                    },
                ]
            save_path = kwargs["track_db"][i]["save_path"]
            file_path = path.join(save_path, file_name)

            mp3file_path = f"{file_path}.mp3"

            if save_path not in files:
                path_files = set()
                files[save_path] = path_files
            else:
                path_files = files[save_path]

            path_files.add(f"{file_name}.mp3")

            if (
                kwargs["no_overwrites"]
                and not kwargs["skip_mp3"]
                and path.exists(mp3file_path)
            ):
                print(f"File {mp3file_path} already exists, we do not overwrite it ")
                continue

            # Try to recover from orphan WebM before downloading
            if not kwargs["skip_mp3"] and recover_orphan_webm(file_path):
                print(f"Recovered {file_name}.mp3 from orphan WebM")
                set_tags(temp, mp3file_path, kwargs)
                continue

            with ytmusicapi.YTMusic() as ym:
                song = kwargs["track_db"][i]
                selection = select_youtube_candidate(song, ym, options)
                download_decisions = downloadable_match_decisions(selection, options)
                if not download_decisions:
                    log_unaccepted_match(song, selection)
                    if options.write_match_report:
                        write_match_review(save_path, song, selection)
                    print(f"Failed to download {name}, make sure yt_dlp is up to date")
                    continue

            if verification_options.verify_audio:
                verified_downloaded = False
                verification_failures = []
                for decision_index, decision in enumerate(download_decisions):
                    staging_path = (
                        f"{file_path}.spotify_dl_verify_{decision_index}_"
                        f"{decision.candidate.video_id}"
                    )
                    cleanup_download_artifacts(staging_path)
                    if not download_match_decision(
                        decision,
                        staging_path,
                        kwargs,
                        sponsorblock_postprocessor,
                        name,
                        artist,
                        album,
                    ):
                        print(f"Failed to download {name}, make sure yt_dlp is up to date")
                        cleanup_download_artifacts(staging_path)
                        continue

                    staging_mp3_path = f"{staging_path}.mp3"
                    if not path.exists(staging_mp3_path):
                        if recover_orphan_webm(staging_path):
                            print(f"Recovered {file_name}.mp3 via manual conversion")
                        else:
                            log.warning("Download may have failed for: %s", name)
                            cleanup_download_artifacts(staging_path)
                            continue

                    verification_result = verify_audio_file(
                        song, staging_mp3_path, verification_options
                    )
                    if verification_result.verified:
                        cleanup_webm_after_download(staging_path)
                        os.replace(staging_mp3_path, mp3file_path)
                        cleanup_download_artifacts(staging_path)
                        set_tags(temp, mp3file_path, kwargs)
                        append_match_result(
                            save_path,
                            match_result_entry(
                                song,
                                decision,
                                f"{file_name}.mp3",
                                verification_result,
                            ),
                        )
                        verified_downloaded = True
                        break

                    log.warning(
                        "Verification failed for %s - %s (%s): %s",
                        artist,
                        name,
                        decision.candidate.video_id,
                        verification_result.error or "; ".join(verification_result.reasons),
                    )
                    verification_failures.append(
                        verification_failure_dict(decision, verification_result)
                    )
                    cleanup_download_artifacts(staging_path)

                if not verified_downloaded:
                    if options.write_match_report:
                        write_match_review(
                            save_path,
                            song,
                            selection,
                            status="verification_failed",
                            verification_failures=verification_failures,
                        )
                    print(f"Failed to download {name}, make sure yt_dlp is up to date")
                    continue

                continue

            if not download_match_decision(
                selection.accepted,
                file_path,
                kwargs,
                sponsorblock_postprocessor,
                name,
                artist,
                album,
            ):
                print(f"Failed to download {name}, make sure yt_dlp is up to date")
                continue

            if not kwargs["skip_mp3"]:
                # If MP3 doesn't exist but WebM does, try manual conversion
                if not path.exists(mp3file_path):
                    if recover_orphan_webm(file_path):
                        print(f"Recovered {file_name}.mp3 via manual conversion")
                    else:
                        log.warning("Download may have failed for: %s", name)
                        continue

                # Clean up any leftover source files
                cleanup_webm_after_download(file_path)
                set_tags(temp, mp3file_path, kwargs)
            song = kwargs["track_db"][i]
            append_match_result(
                save_path,
                match_result_entry(song, selection.accepted, f"{file_name}.mp3"),
            )
        if kwargs["remove_trailing_tracks"] == "y":
            for save_path in files:
                for f in os.listdir(save_path):
                    if f not in files[save_path]:
                        print(f"File {f} is not in the playlist anymore, we delete it")
                        os.remove(path.join(save_path, f))


def multicore_find_and_download_songs(kwargs):
    """
    function handles divinding songs to be downloaded among the specified number of CPU's
    extra songs are shared among the CPU's
    each cpu then handles its own batch through the multihandler fn
    """
    reference_file = kwargs["reference_file"]
    lines = []
    with open(reference_file, "r", encoding="utf-8") as file:
        for line in file:
            lines.append(line)
    cpu_count = kwargs["multi_core"]
    number_of_songs = len(lines)
    songs_per_cpu = number_of_songs // cpu_count
    extra_songs = number_of_songs % cpu_count

    cpu_count_list = []
    for cpu in range(cpu_count):
        songs = songs_per_cpu
        if cpu < extra_songs:
            songs = songs + 1
        cpu_count_list.append(songs)

    index = 0
    file_segments = []
    for cpu in cpu_count_list:
        right = cpu + index
        segment = lines[index:right]
        index = index + cpu
        file_segments.append(segment)

    processes = []
    segment_index = 0
    for segment in file_segments:
        p = multiprocessing.Process(
            target=multicore_handler, args=(segment_index, segment, kwargs.copy())
        )
        processes.append(p)
        segment_index += 1

    for p in processes:
        p.start()
    for p in processes:
        p.join()


def multicore_handler(segment_index, segment, kwargs):
    """
    function to handle each unique processor spawned download job
    :param segment_index: to be used for naming the reference file to be used for processor's download batch
    :param segment: list of songs to be downloaded using spawning processor
    """
    reference_filename = f"{segment_index}.txt"
    with open(reference_filename, "w+", encoding="utf-8") as file_out:
        for line in segment:
            file_out.write(line)

    kwargs["reference_file"] = reference_filename
    find_and_download_songs(kwargs)

    if os.path.exists(reference_filename):
        os.remove(reference_filename)


def download_songs(**kwargs):
    """
    Downloads songs from the YouTube URL passed to either current directory or download_directory, as it is passed.  [made small typo change]
    :param kwargs: keyword arguments to be passed on between functions when downloading
    """
    verification_options = verification_options_from_kwargs(kwargs)
    if verification_options.verify_audio:
        if kwargs["skip_mp3"]:
            raise ValueError("--verify-audio requires MP3 conversion; disable --skip_mp3")
        if kwargs["multi_core"] > 1:
            log.warning(
                "Audio verification is enabled; forcing single-core downloads to respect AcoustID limits."
            )
            kwargs["multi_core"] = 0
    for url in kwargs["songs"]["urls"]:
        log.debug("Downloading to %s", url["save_path"])
    # machine-readable marker consumed by the web UI progress parser (web.py)
    print(f"Total songs: {sum(len(url['songs']) for url in kwargs['songs']['urls'])}")
    reference_file = DOWNLOAD_LIST
    track_db = write_tracks(reference_file, kwargs["songs"])
    if not shutil._samefile(reference_file, kwargs["output_dir"] + "/" + reference_file):
        shutil.copy(reference_file, kwargs["output_dir"] + "/" + reference_file)
        os.remove(reference_file)
    reference_file = str(kwargs["output_dir"]) + "/" + reference_file
    kwargs["reference_file"] = reference_file
    kwargs["track_db"] = track_db
    if kwargs["multi_core"] > 1:
        multicore_find_and_download_songs(kwargs)
    else:
        find_and_download_songs(kwargs)
    os.remove(reference_file)
