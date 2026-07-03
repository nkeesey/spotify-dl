import json
from pathlib import Path

import pytest

from spotify_dl import youtube as yt
from spotify_dl import verification
from spotify_dl.youtube import (
    MATCH_ACCEPT_SCORE,
    MATCH_MAX_DURATION_DELTA_SECONDS,
    MATCH_REVIEW_SCORE,
    MATCH_RESULTS_FILENAME,
    REVIEW_FILENAME,
    YoutubeCandidate,
    build_youtube_search_queries,
    best_candidate_match,
    dedupe_candidates,
    matching_options_from_kwargs,
    normalize_text,
    parse_duration_seconds,
    score_candidate,
    score_candidates,
    search_youtube_candidates,
    select_youtube_candidate,
    split_artists,
    spotify_track_terms,
    ytmusic_result_to_candidate,
)
from spotify_dl.verification import VerificationOptions, VerificationResult


def read_review_entries(output_dir):
    review_path = Path(output_dir) / REVIEW_FILENAME
    return [
        json.loads(line)
        for line in review_path.read_text(encoding="utf-8").splitlines()
    ]


def read_match_result_entries(output_dir):
    result_path = Path(output_dir) / MATCH_RESULTS_FILENAME
    return [
        json.loads(line)
        for line in result_path.read_text(encoding="utf-8").splitlines()
    ]


def test_append_review_entry_creates_output_directory(tmp_path):
    output_dir = tmp_path / "missing"

    yt.append_review_entry(output_dir, {"status": "no_candidates"})

    assert read_review_entries(output_dir) == [{"status": "no_candidates"}]


def test_ytmusic_song_result_to_candidate_preserves_metadata():
    result = {
        "videoId": "abc123",
        "title": "Song Title",
        "artists": [{"name": "Lead Artist"}, {"name": "Guest Artist"}],
        "album": {"name": "Album Title"},
        "duration_seconds": 245,
        "duration": "4:05",
        "explicit": True,
        "resultType": "song",
        "videoType": "MUSIC_VIDEO_TYPE_ATV",
    }

    candidate = ytmusic_result_to_candidate(result, "lead artist song title", "songs")

    assert candidate == YoutubeCandidate(
        video_id="abc123",
        title="Song Title",
        artists=["Lead Artist", "Guest Artist"],
        album="Album Title",
        duration_seconds=245,
        explicit=True,
        result_type="song",
        video_type="MUSIC_VIDEO_TYPE_ATV",
        source_query="lead artist song title",
        source_filter="songs",
        raw=result,
    )


def test_matching_options_from_kwargs_uses_strict_defaults():
    options = matching_options_from_kwargs({})

    assert options.match_threshold == MATCH_ACCEPT_SCORE
    assert options.duration_tolerance == MATCH_MAX_DURATION_DELTA_SECONDS
    assert options.allow_low_confidence is False
    assert options.write_match_report is True


def test_ytmusic_video_result_handles_missing_album_and_optional_artists():
    result = {
        "videoId": "video123",
        "title": "Artist - Song Title (Official Video)",
        "duration": "3:45",
        "resultType": "video",
        "videoType": "MUSIC_VIDEO_TYPE_OMV",
    }

    candidate = ytmusic_result_to_candidate(result, "artist song title", "videos")

    assert candidate.video_id == "video123"
    assert candidate.title == "Artist - Song Title (Official Video)"
    assert candidate.artists == []
    assert candidate.album is None
    assert candidate.duration_seconds == 225
    assert candidate.explicit is None
    assert candidate.result_type == "video"
    assert candidate.video_type == "MUSIC_VIDEO_TYPE_OMV"


def test_ytmusic_candidate_preserves_missing_video_id():
    candidate = ytmusic_result_to_candidate({"title": "No ID"}, "query", "songs")

    assert candidate.video_id is None
    assert candidate.title == "No ID"
    assert candidate.artists == []


def test_parse_duration_seconds_accepts_common_shapes():
    assert parse_duration_seconds(123) == 123
    assert parse_duration_seconds("3:45") == 225
    assert parse_duration_seconds("1:02:03") == 3723
    assert parse_duration_seconds("245") == 245


def test_parse_duration_seconds_rejects_bad_values():
    assert parse_duration_seconds(None) is None
    assert parse_duration_seconds("") is None
    assert parse_duration_seconds(True) is None
    assert parse_duration_seconds("3 minutes") is None
    assert parse_duration_seconds("1:2:3:4") is None


def test_normalize_text_handles_punctuation_case_accents_and_spaces():
    assert normalize_text("  Beyonce - DEJA VU (feat. JAY-Z)  ") == "beyonce deja vu feat jay z"
    assert normalize_text("AC/DC - It's a Long Way -- LIVE") == "ac dc it s a long way live"
    assert normalize_text(None) == ""


def test_split_artists_handles_ytmusic_dicts_and_text_separators():
    assert split_artists([{"name": "Beyonce"}, {"name": "JAY-Z"}]) == ["Beyonce", "JAY-Z"]
    assert split_artists("A, B & C feat. D ft E with F / G x H") == [
        "A",
        "B",
        "C",
        "D",
        "E",
        "F",
        "G",
        "H",
    ]
    assert split_artists(None) == []


def test_spotify_track_terms_uses_batch_one_metadata():
    song = {
        "name": "Deja Vu",
        "artist": "Beyonce, JAY-Z",
        "album": "B'Day",
        "duration_ms": 235600,
        "explicit": True,
    }

    terms = spotify_track_terms(song)

    assert terms["title"] == "deja vu"
    assert terms["artist"] == "beyonce jay z"
    assert terms["artists"] == ["beyonce", "jay z"]
    assert terms["album"] == "b day"
    assert terms["duration_seconds"] == 236
    assert terms["explicit"] is True
    assert terms["raw_title"] == "Deja Vu"
    assert terms["raw_artist"] == "Beyonce, JAY-Z"
    assert terms["raw_artists"] == ["Beyonce", "JAY-Z"]
    assert terms["raw_album"] == "B'Day"


def test_spotify_track_terms_handles_missing_metadata():
    terms = spotify_track_terms({})

    assert terms["title"] == ""
    assert terms["artist"] == ""
    assert terms["artists"] == []
    assert terms["album"] == ""
    assert terms["duration_seconds"] is None
    assert terms["explicit"] is False


def test_dedupe_candidates_keeps_stronger_songs_candidate():
    videos_candidate = ytmusic_result_to_candidate(
        {
            "videoId": "dupe",
            "title": "Song",
            "artists": [{"name": "Artist"}],
            "duration": "3:30",
            "resultType": "video",
        },
        "artist song",
        "videos",
    )
    songs_candidate = ytmusic_result_to_candidate(
        {
            "videoId": "dupe",
            "title": "Song",
            "artists": [{"name": "Artist"}],
            "album": {"name": "Album"},
            "duration_seconds": 210,
            "resultType": "song",
        },
        "ISRC123",
        "songs",
    )

    assert dedupe_candidates([videos_candidate, songs_candidate]) == [songs_candidate]


def test_dedupe_candidates_keeps_metadata_complete_duplicate():
    sparse = ytmusic_result_to_candidate({"videoId": "dupe", "title": "Song"}, "query 1", "songs")
    complete = ytmusic_result_to_candidate(
        {
            "videoId": "dupe",
            "title": "Song",
            "artists": [{"name": "Artist"}],
            "album": {"name": "Album"},
            "duration_seconds": 210,
        },
        "query 2",
        "songs",
    )

    assert dedupe_candidates([sparse, complete]) == [complete]


def test_dedupe_candidates_preserves_candidates_without_video_id():
    first = ytmusic_result_to_candidate({"title": "First"}, "query", "songs")
    second = ytmusic_result_to_candidate({"title": "Second"}, "query", "songs")

    assert dedupe_candidates([first, second]) == [first, second]


def spotify_song(**overrides):
    song = {
        "name": "Deja Vu",
        "artist": "Beyonce, JAY-Z",
        "album": "B'Day",
        "duration_ms": 235000,
        "explicit": False,
    }
    song.update(overrides)
    return song


def youtube_candidate(**overrides):
    result = {
        "videoId": "yt123",
        "title": "Deja Vu",
        "artists": [{"name": "Beyonce"}, {"name": "JAY-Z"}],
        "album": {"name": "B'Day"},
        "duration_seconds": 235,
        "explicit": False,
        "resultType": "song",
        "videoType": "MUSIC_VIDEO_TYPE_ATV",
    }
    source_filter = overrides.pop("source_filter", "songs")
    query = overrides.pop("query", "beyonce deja vu")
    result.update(overrides)
    return ytmusic_result_to_candidate(result, query, source_filter)


def youtube_result(**overrides):
    result = {
        "videoId": "yt123",
        "title": "Deja Vu",
        "artists": [{"name": "Beyonce"}, {"name": "JAY-Z"}],
        "album": {"name": "B'Day"},
        "duration_seconds": 235,
        "explicit": False,
        "resultType": "song",
        "videoType": "MUSIC_VIDEO_TYPE_ATV",
    }
    result.update(overrides)
    return result


class FakeYTMusic:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def search(self, query, filter=None):
        self.calls.append((query, filter))
        return self.responses.get((query, filter), [])


def test_score_candidate_accepts_exact_official_song():
    decision = score_candidate(spotify_song(), youtube_candidate())

    assert decision.accepted is True
    assert decision.review is False
    assert decision.score >= MATCH_ACCEPT_SCORE
    assert decision.hard_reject_reasons == []
    assert "exact title match +35" in decision.reasons
    assert "primary artist match +25" in decision.reasons
    assert "duration within 2s +15" in decision.reasons


def test_score_candidate_respects_custom_match_threshold():
    default_decision = score_candidate(spotify_song(), youtube_candidate())
    strict_decision = score_candidate(
        spotify_song(),
        youtube_candidate(),
        matching_options_from_kwargs({"match_threshold": 120}),
    )

    assert default_decision.accepted is True
    assert strict_decision.accepted is False
    assert strict_decision.review is True
    assert strict_decision.score == default_decision.score


def test_score_candidate_hard_rejects_missing_video_id():
    decision = score_candidate(spotify_song(), youtube_candidate(videoId=None))

    assert decision.accepted is False
    assert decision.review is False
    assert decision.score == 0
    assert "missing video id" in decision.hard_reject_reasons


def test_score_candidate_hard_rejects_wrong_artist_same_title():
    decision = score_candidate(
        spotify_song(),
        youtube_candidate(artists=[{"name": "Different Artist"}]),
    )

    assert decision.score == 0
    assert "artist mismatch" in decision.hard_reject_reasons


def test_score_candidate_rejects_unexpected_version_terms():
    cases = [
        ("Deja Vu - Live", "unexpected version term: live"),
        ("Deja Vu Remix", "unexpected version term: remix"),
        ("Deja Vu Cover", "unexpected version term: cover"),
        ("Deja Vu Sped Up", "unexpected version term: sped up"),
    ]

    for title, expected_reason in cases:
        decision = score_candidate(spotify_song(), youtube_candidate(title=title))
        assert decision.score == 0
        assert expected_reason in decision.hard_reject_reasons


def test_score_candidate_allows_matching_version_terms():
    decision = score_candidate(
        spotify_song(name="Deja Vu - Live", album="B'Day Live", duration_ms=260000),
        youtube_candidate(title="Deja Vu - Live", album={"name": "B'Day Live"}, duration_seconds=235),
    )

    assert decision.hard_reject_reasons == []
    assert decision.accepted is True


def test_score_candidate_allows_matching_strict_version_terms():
    decision = score_candidate(
        spotify_song(name="Deja Vu - Sped Up"),
        youtube_candidate(title="Deja Vu - Sped Up"),
    )

    assert decision.hard_reject_reasons == []
    assert decision.accepted is True


def test_version_terms_do_not_match_inside_other_words():
    decision = score_candidate(
        spotify_song(name="Stay Alive"),
        youtube_candidate(title="Stay Alive"),
    )

    assert decision.hard_reject_reasons == []


def test_score_candidate_hard_rejects_duration_mismatch_over_tolerance():
    decision = score_candidate(spotify_song(), youtube_candidate(duration_seconds=260))

    assert decision.score == 0
    assert "duration mismatch: 25s" in decision.hard_reject_reasons


def test_score_candidate_respects_custom_duration_tolerance():
    default_decision = score_candidate(spotify_song(), youtube_candidate(duration_seconds=260))
    tolerant_decision = score_candidate(
        spotify_song(),
        youtube_candidate(duration_seconds=260),
        matching_options_from_kwargs({"duration_tolerance": 30}),
    )

    assert "duration mismatch: 25s" in default_decision.hard_reject_reasons
    assert tolerant_decision.hard_reject_reasons == []
    assert "duration within 30s +5" in tolerant_decision.reasons


def test_score_candidate_hard_rejects_too_short_and_too_long_candidates():
    short = score_candidate(spotify_song(duration_ms=180000), youtube_candidate(duration_seconds=45))
    long = score_candidate(spotify_song(duration_ms=180000), youtube_candidate(duration_seconds=900))
    long_unknown_spotify_duration = score_candidate(
        spotify_song(duration_ms=None), youtube_candidate(duration_seconds=900)
    )

    assert "duration mismatch: 135s" in short.hard_reject_reasons
    assert "candidate duration under 60s" in short.hard_reject_reasons
    assert "duration mismatch: 720s" in long.hard_reject_reasons
    assert "candidate duration over 720s" in long.hard_reject_reasons
    assert "candidate duration over 720s" in long_unknown_spotify_duration.hard_reject_reasons


def test_score_candidate_duration_bonuses_scale_by_closeness():
    within_two = score_candidate(spotify_song(), youtube_candidate(duration_seconds=237))
    within_five = score_candidate(spotify_song(), youtube_candidate(duration_seconds=240))
    within_ten = score_candidate(spotify_song(), youtube_candidate(duration_seconds=245))

    assert "duration within 2s +15" in within_two.reasons
    assert "duration within 5s +10" in within_five.reasons
    assert "duration within 10s +5" in within_ten.reasons


def test_explicit_mismatch_scores_below_clean_exact_candidate():
    clean = score_candidate(spotify_song(explicit=False), youtube_candidate(explicit=False))
    explicit = score_candidate(spotify_song(explicit=False), youtube_candidate(explicit=True))

    assert "explicit mismatch -10" in explicit.reasons
    assert clean.score > explicit.score


def test_youtube_music_song_candidate_scores_above_generic_video_candidate():
    songs_candidate = youtube_candidate(resultType="song", source_filter="songs")
    videos_candidate = youtube_candidate(resultType="video", source_filter="videos")

    decisions = score_candidates(spotify_song(), [videos_candidate, songs_candidate])

    assert decisions[0].candidate is songs_candidate
    assert decisions[0].score > decisions[1].score
    assert "generic videos source -8" in decisions[1].reasons


def test_ambiguous_candidate_enters_review_band():
    candidate = youtube_candidate(
        album=None,
        duration_seconds=None,
        videoType=None,
        explicit=None,
    )

    decision = score_candidate(spotify_song(), candidate)

    assert decision.accepted is False
    assert decision.review is True
    assert MATCH_REVIEW_SCORE <= decision.score < MATCH_ACCEPT_SCORE


def test_low_score_candidate_is_not_reviewed():
    candidate = youtube_candidate(
        title="Deja Vu Official Audio",
        artists=[],
        album=None,
        duration_seconds=None,
        videoType=None,
        explicit=None,
        resultType="video",
        source_filter="videos",
    )

    decision = score_candidate(spotify_song(), candidate)

    assert decision.accepted is False
    assert decision.review is False
    assert decision.score < MATCH_REVIEW_SCORE


def test_best_candidate_match_returns_best_accepted_candidate():
    weak = youtube_candidate(
        album=None,
        duration_seconds=None,
        videoType=None,
        explicit=None,
    )
    strong = youtube_candidate(videoId="strong")

    decision = best_candidate_match(spotify_song(), [weak, strong])

    assert decision is not None
    assert decision.candidate is strong
    assert decision.accepted is True


def test_best_candidate_match_returns_none_without_accepted_candidate():
    hard_rejected = youtube_candidate(videoId=None)
    low_score = youtube_candidate(
        videoId="low",
        title="Deja Vu Official Audio",
        artists=[],
        album=None,
        duration_seconds=None,
        videoType=None,
        resultType="video",
        source_filter="videos",
    )

    assert best_candidate_match(spotify_song(), [hard_rejected, low_score]) is None


def test_build_youtube_search_queries_uses_isrc_first():
    queries = build_youtube_search_queries(spotify_song(isrc="USSM19902989"))

    assert [(query.query, query.source_filter) for query in queries] == [
        ("USSM19902989", "songs"),
        ("Beyonce, JAY-Z - Deja Vu", "songs"),
        ("Beyonce, JAY-Z Deja Vu B'Day", "songs"),
    ]


def test_build_youtube_search_queries_skips_missing_isrc():
    queries = build_youtube_search_queries(spotify_song(isrc=None))

    assert [(query.query, query.source_filter) for query in queries] == [
        ("Beyonce, JAY-Z - Deja Vu", "songs"),
        ("Beyonce, JAY-Z Deja Vu B'Day", "songs"),
    ]


def test_search_youtube_candidates_runs_song_queries_in_order_and_dedupes():
    song = spotify_song(isrc="USSM19902989")
    fake_ym = FakeYTMusic(
        {
            ("USSM19902989", "songs"): [youtube_result(videoId="dupe")],
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [youtube_result(videoId="dupe")],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [youtube_result(videoId="album")],
        }
    )

    candidates = search_youtube_candidates(song, fake_ym)

    assert fake_ym.calls == [
        ("USSM19902989", "songs"),
        ("Beyonce, JAY-Z - Deja Vu", "songs"),
        ("Beyonce, JAY-Z Deja Vu B'Day", "songs"),
    ]
    assert [candidate.video_id for candidate in candidates] == ["dupe", "album"]
    assert candidates[0].source_query == "USSM19902989"


def test_search_youtube_candidates_does_not_call_videos_when_song_is_accepted():
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [youtube_result()],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [
                youtube_result(videoId="video", resultType="video")
            ],
        }
    )

    selection = select_youtube_candidate(spotify_song(), fake_ym)

    assert selection.accepted is not None
    assert selection.accepted.candidate.video_id == "yt123"
    assert ("Beyonce, JAY-Z - Deja Vu", "videos") not in fake_ym.calls


def test_search_youtube_candidates_calls_videos_when_songs_are_empty():
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [
                youtube_result(videoId="video", resultType="song")
            ],
        }
    )

    candidates = search_youtube_candidates(spotify_song(), fake_ym)

    assert fake_ym.calls == [
        ("Beyonce, JAY-Z - Deja Vu", "songs"),
        ("Beyonce, JAY-Z Deja Vu B'Day", "songs"),
        ("Beyonce, JAY-Z - Deja Vu", "videos"),
    ]
    assert candidates[-1].video_id == "video"
    assert candidates[-1].source_filter == "videos"


def test_search_youtube_candidates_calls_videos_when_song_scores_below_acceptance():
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [
                youtube_result(album=None, duration_seconds=None, videoType=None, explicit=None)
            ],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [
                youtube_result(videoId="video", resultType="song")
            ],
        }
    )

    selection = select_youtube_candidate(spotify_song(), fake_ym)

    assert ("Beyonce, JAY-Z - Deja Vu", "videos") in fake_ym.calls
    assert selection.accepted is not None
    assert selection.accepted.candidate.video_id == "video"


def test_select_youtube_candidate_returns_none_for_low_confidence_and_hard_rejects():
    low_confidence_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [
                youtube_result(album=None, duration_seconds=None, videoType=None, explicit=None)
            ],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [],
        }
    )
    hard_rejected_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [
                youtube_result(artists=[{"name": "Different Artist"}])
            ],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [],
        }
    )

    low_confidence = select_youtube_candidate(spotify_song(), low_confidence_ym)
    hard_rejected = select_youtube_candidate(spotify_song(), hard_rejected_ym)

    assert low_confidence.accepted is None
    assert low_confidence.decisions[0].review is True
    assert hard_rejected.accepted is None
    assert hard_rejected.decisions[0].hard_reject_reasons == ["artist mismatch"]


def test_select_youtube_candidate_can_accept_low_confidence_when_enabled():
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [
                youtube_result(album=None, duration_seconds=None, videoType=None, explicit=None)
            ],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [],
        }
    )

    default_selection = select_youtube_candidate(spotify_song(), fake_ym)
    opt_in_selection = select_youtube_candidate(
        spotify_song(),
        FakeYTMusic(fake_ym.responses),
        matching_options_from_kwargs({"allow_low_confidence": True}),
    )

    assert default_selection.accepted is None
    assert opt_in_selection.accepted is not None
    assert opt_in_selection.accepted.review is True


class FakeYoutubeDL:
    instances = []

    def __init__(self, opts):
        self.opts = opts
        self.downloaded = []
        self.extracted = []
        FakeYoutubeDL.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def download(self, urls):
        self.downloaded.append(urls)

    def extract_info(self, url, download):
        self.extracted.append((url, download))
        return {"id": url.rsplit("=", 1)[-1]}


class FakeCreatingYoutubeDL(FakeYoutubeDL):
    def download(self, urls):
        super().download(urls)
        output = Path(self.opts["outtmpl"].replace("%(ext)s", "mp3"))
        output.write_text("audio", encoding="utf-8")


def download_kwargs(tmp_path, song, reference_file):
    return {
        "reference_file": str(reference_file),
        "track_db": [{**song, "save_path": tmp_path}],
        "use_sponsorblock": "no",
        "file_name_f": yt.default_filename,
        "no_overwrites": False,
        "skip_mp3": True,
        "remove_trailing_tracks": False,
        "proxy": "",
        "cookies_from_browser": None,
    }


def write_reference_file(tmp_path, song):
    reference_file = tmp_path / "download_list.log"
    reference_file.write_text(
        f"{song['name']};{song['artist']};{song.get('track_url')};"
        f"{song.get('num', 1)};{song['album']};{song.get('tempo')};0\n",
        encoding="utf-8",
    )
    return reference_file


def acoustid_response(score=0.97, title="Deja Vu", artist="Beyonce"):
    return {
        "status": "ok",
        "results": [
            {
                "score": score,
                "recordings": [
                    {"title": title, "artists": [{"name": artist}]}
                ],
            }
        ],
    }


def test_acoustid_verification_accepts_matching_recording():
    result = verification.evaluate_acoustid_response(
        spotify_song(), acoustid_response()
    )

    assert result.verified is True
    assert result.provider == "acoustid"
    assert result.score == 0.97
    assert "recording title match" in result.reasons
    assert result.error is None


def test_acoustid_verification_rejects_wrong_artist_or_title():
    wrong_artist = verification.evaluate_acoustid_response(
        spotify_song(), acoustid_response(artist="Different Artist")
    )
    wrong_title = verification.evaluate_acoustid_response(
        spotify_song(), acoustid_response(title="Different Song")
    )

    assert wrong_artist.verified is False
    assert "recording artist mismatch" in wrong_artist.reasons
    assert wrong_title.verified is False
    assert "recording title mismatch" in wrong_title.reasons


def test_acoustid_verification_rejects_low_score_and_empty_results():
    low_score = verification.evaluate_acoustid_response(
        spotify_song(), acoustid_response(score=0.5)
    )
    empty = verification.evaluate_acoustid_response(
        spotify_song(), {"status": "ok", "results": []}
    )

    assert low_score.verified is False
    assert "acoustid score below 0.8" in low_score.reasons
    assert empty.verified is False
    assert empty.error == "acoustid returned no results"


def test_verify_audio_file_parses_fpcalc_json_and_acoustid_response(monkeypatch, tmp_path):
    audio_file = tmp_path / "song.mp3"
    audio_file.write_text("audio", encoding="utf-8")
    options = VerificationOptions(True, "api-key", "fpcalc")

    class FakeCompleted:
        returncode = 0
        stdout = '{"duration": 235.2, "fingerprint": "abc"}'
        stderr = ""

    monkeypatch.setattr(verification, "resolve_fpcalc", lambda _path: "/usr/bin/fpcalc")
    monkeypatch.setattr(verification.subprocess, "run", lambda *_args, **_kwargs: FakeCompleted())
    monkeypatch.setattr(
        verification,
        "lookup_acoustid",
        lambda fingerprint, duration, api_key: acoustid_response(),
    )

    result = verification.verify_audio_file(spotify_song(), audio_file, options)

    assert result.verified is True
    assert result.provider == "acoustid"


def test_verify_audio_file_reports_missing_dependencies_only_when_enabled(tmp_path):
    audio_file = tmp_path / "song.mp3"
    audio_file.write_text("audio", encoding="utf-8")

    disabled = verification.verify_audio_file(
        spotify_song(), audio_file, VerificationOptions(False, None, "missing-fpcalc")
    )
    missing_key = verification.verify_audio_file(
        spotify_song(), audio_file, VerificationOptions(True, None, "missing-fpcalc")
    )
    missing_fpcalc = verification.verify_audio_file(
        spotify_song(), audio_file, VerificationOptions(True, "api-key", "missing-fpcalc")
    )

    assert disabled.error == "verification disabled"
    assert missing_key.error == "missing acoustid api key"
    assert missing_fpcalc.error == "fpcalc not found"


def test_verify_audio_file_handles_acoustid_lookup_errors(monkeypatch, tmp_path):
    audio_file = tmp_path / "song.mp3"
    audio_file.write_text("audio", encoding="utf-8")
    options = VerificationOptions(True, "api-key", "fpcalc")

    class FakeCompleted:
        returncode = 0
        stdout = '{"duration": 235, "fingerprint": "abc"}'
        stderr = ""

    monkeypatch.setattr(verification, "resolve_fpcalc", lambda _path: "/usr/bin/fpcalc")
    monkeypatch.setattr(verification.subprocess, "run", lambda *_args, **_kwargs: FakeCompleted())
    monkeypatch.setattr(
        verification,
        "lookup_acoustid",
        lambda *_args: (_ for _ in ()).throw(TimeoutError("slow")),
    )

    result = verification.verify_audio_file(spotify_song(), audio_file, options)

    assert result.verified is False
    assert result.error.startswith("acoustid lookup failed:")


def test_find_and_download_songs_uses_selected_video_id(monkeypatch, tmp_path):
    FakeYoutubeDL.instances = []
    song = spotify_song(
        spotify_id="spotify-track-id",
        isrc="USSM19902989",
        track_url=None,
        num=1,
        tempo=None,
    )
    reference_file = write_reference_file(tmp_path, song)
    fake_ym = FakeYTMusic(
        {
            ("USSM19902989", "songs"): [youtube_result(videoId="accepted")],
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
        }
    )
    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeYoutubeDL)

    yt.find_and_download_songs(download_kwargs(tmp_path, song, reference_file))

    assert FakeYoutubeDL.instances[0].downloaded == [
        ["https://music.youtube.com/watch?v=accepted"]
    ]
    assert not (tmp_path / REVIEW_FILENAME).exists()
    results = read_match_result_entries(tmp_path)
    assert len(results) == 1
    assert results[0]["timestamp"].endswith("Z")
    assert results[0]["spotify_id"] == "spotify-track-id"
    assert results[0]["filename"] == "Beyonce, JAY-Z - Deja Vu.mp3"
    assert results[0]["youtube_id"] == "accepted"
    assert results[0]["match_score"] >= MATCH_ACCEPT_SCORE
    assert "exact title match +35" in results[0]["match_reasons"]
    assert results[0]["isrc"] == "USSM19902989"
    assert results[0]["duration_ms"] == 235000
    assert results[0]["verified"] is False
    assert results[0]["verified_at"] is None
    assert results[0]["verification_provider"] is None


def test_find_and_download_songs_verifies_accepted_match(monkeypatch, tmp_path):
    FakeYoutubeDL.instances = []
    song = spotify_song(
        spotify_id="spotify-track-id",
        isrc="USSM19902989",
        track_url=None,
        num=1,
        tempo=None,
    )
    reference_file = write_reference_file(tmp_path, song)
    fake_ym = FakeYTMusic(
        {
            ("USSM19902989", "songs"): [youtube_result(videoId="accepted")],
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
        }
    )
    kwargs = download_kwargs(tmp_path, song, reference_file)
    kwargs.update(
        {
            "skip_mp3": False,
            "verify_audio": True,
            "acoustid_api_key": "api-key",
        }
    )
    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeCreatingYoutubeDL)
    monkeypatch.setattr(yt, "set_tags", lambda *_args: None)
    monkeypatch.setattr(
        yt,
        "verify_audio_file",
        lambda *_args: VerificationResult(
            True,
            "acoustid",
            0.97,
            ["recording title match", "recording artist match"],
            None,
            {},
        ),
    )

    yt.find_and_download_songs(kwargs)

    assert FakeYoutubeDL.instances[0].downloaded == [
        ["https://music.youtube.com/watch?v=accepted"]
    ]
    assert (tmp_path / "Beyonce, JAY-Z - Deja Vu.mp3").exists()
    results = read_match_result_entries(tmp_path)
    assert results[0]["youtube_id"] == "accepted"
    assert results[0]["verified"] is True
    assert results[0]["verified_at"].endswith("Z")
    assert results[0]["verification_provider"] == "acoustid"
    assert results[0]["verification_score"] == 0.97
    assert "recording title match" in results[0]["verification_reasons"]
    assert not list(tmp_path.glob("*.spotify_dl_verify_*"))


def test_find_and_download_songs_retries_after_verification_failure(monkeypatch, tmp_path):
    FakeYoutubeDL.instances = []
    song = spotify_song(track_url=None, num=1, tempo=None)
    reference_file = write_reference_file(tmp_path, song)
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [
                youtube_result(videoId="bad"),
                youtube_result(videoId="good"),
            ],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
        }
    )
    kwargs = download_kwargs(tmp_path, song, reference_file)
    kwargs.update(
        {
            "skip_mp3": False,
            "verify_audio": True,
            "acoustid_api_key": "api-key",
        }
    )

    def fake_verify(_song, file_path, _options):
        if "bad" in str(file_path):
            return VerificationResult(
                False,
                "acoustid",
                0.97,
                ["recording artist mismatch"],
                "no matching acoustid recording",
                {},
            )
        return VerificationResult(
            True,
            "acoustid",
            0.98,
            ["recording title match"],
            None,
            {},
        )

    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeCreatingYoutubeDL)
    monkeypatch.setattr(yt, "set_tags", lambda *_args: None)
    monkeypatch.setattr(yt, "verify_audio_file", fake_verify)

    yt.find_and_download_songs(kwargs)

    assert [instance.downloaded[0][0].rsplit("=", 1)[-1] for instance in FakeYoutubeDL.instances] == [
        "bad",
        "good",
    ]
    results = read_match_result_entries(tmp_path)
    assert results[0]["youtube_id"] == "good"
    assert results[0]["verified"] is True
    assert not (tmp_path / "Beyonce, JAY-Z - Deja Vu.spotify_dl_verify_0_bad.mp3").exists()


def test_find_and_download_songs_reviews_all_verification_failures(monkeypatch, tmp_path, capsys):
    FakeYoutubeDL.instances = []
    song = spotify_song(track_url=None, num=1, tempo=None)
    reference_file = write_reference_file(tmp_path, song)
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [
                youtube_result(videoId="bad"),
                youtube_result(videoId="worse"),
            ],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
        }
    )
    kwargs = download_kwargs(tmp_path, song, reference_file)
    kwargs.update(
        {
            "skip_mp3": False,
            "verify_audio": True,
            "acoustid_api_key": "api-key",
        }
    )
    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeCreatingYoutubeDL)
    monkeypatch.setattr(yt, "set_tags", lambda *_args: None)
    monkeypatch.setattr(
        yt,
        "verify_audio_file",
        lambda *_args: VerificationResult(
            False,
            "acoustid",
            0.4,
            ["acoustid score below 0.8"],
            "no matching acoustid recording",
            {},
        ),
    )

    yt.find_and_download_songs(kwargs)

    output = capsys.readouterr().out
    assert "Failed to download Deja Vu, make sure yt_dlp is up to date" in output
    assert not (tmp_path / "Beyonce, JAY-Z - Deja Vu.mp3").exists()
    assert not (tmp_path / MATCH_RESULTS_FILENAME).exists()
    entries = read_review_entries(tmp_path)
    assert entries[0]["status"] == "verification_failed"
    assert [failure["youtube_id"] for failure in entries[0]["verification_failures"]] == [
        "bad",
        "worse",
    ]


def test_download_songs_rejects_verify_audio_with_skip_mp3(tmp_path):
    with pytest.raises(ValueError, match="--verify-audio requires MP3 conversion"):
        yt.download_songs(
            songs={"urls": []},
            output_dir=str(tmp_path),
            skip_mp3=True,
            verify_audio=True,
            multi_core=0,
        )


def test_find_and_download_songs_skips_rejected_match(monkeypatch, tmp_path, capsys):
    FakeYoutubeDL.instances = []
    song = spotify_song(track_url=None, num=1, tempo=None)
    reference_file = write_reference_file(tmp_path, song)
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [
                youtube_result(artists=[{"name": "Different Artist"}])
            ],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [],
        }
    )
    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeYoutubeDL)

    yt.find_and_download_songs(download_kwargs(tmp_path, song, reference_file))

    output = capsys.readouterr().out
    assert "Failed to download Deja Vu, make sure yt_dlp is up to date" in output
    assert FakeYoutubeDL.instances == []
    entries = read_review_entries(tmp_path)
    assert len(entries) == 1
    entry = entries[0]
    assert entry["status"] == "hard_rejected"
    assert entry["timestamp"].endswith("Z")
    assert entry["spotify"] == {
        "spotify_id": None,
        "name": "Deja Vu",
        "artist": "Beyonce, JAY-Z",
        "album": "B'Day",
        "duration_ms": 235000,
        "isrc": None,
        "explicit": False,
        "track_url": None,
    }
    assert entry["queries"] == [
        {"query": "Beyonce, JAY-Z - Deja Vu", "source_filter": "songs"}
    ]
    assert entry["top_candidates"][0]["hard_reject_reasons"] == ["artist mismatch"]
    assert entry["top_candidates"][0]["candidate"]["video_id"] == "yt123"
    assert not (tmp_path / MATCH_RESULTS_FILENAME).exists()


def test_find_and_download_songs_writes_low_confidence_review(monkeypatch, tmp_path, capsys):
    FakeYoutubeDL.instances = []
    song = spotify_song(track_url=None, num=1, tempo=None)
    reference_file = write_reference_file(tmp_path, song)
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [
                youtube_result(album=None, duration_seconds=None, videoType=None, explicit=None)
            ],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [],
        }
    )
    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeYoutubeDL)

    yt.find_and_download_songs(download_kwargs(tmp_path, song, reference_file))

    output = capsys.readouterr().out
    assert "Failed to download Deja Vu, make sure yt_dlp is up to date" in output
    assert FakeYoutubeDL.instances == []
    entries = read_review_entries(tmp_path)
    assert entries[0]["status"] == "low_confidence"
    assert entries[0]["top_candidates"][0]["review"] is True
    assert entries[0]["top_candidates"][0]["reasons"]


def test_find_and_download_songs_writes_no_candidates_review(monkeypatch, tmp_path, capsys):
    FakeYoutubeDL.instances = []
    song = spotify_song(track_url=None, num=1, tempo=None)
    reference_file = write_reference_file(tmp_path, song)
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [],
        }
    )
    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeYoutubeDL)

    yt.find_and_download_songs(download_kwargs(tmp_path, song, reference_file))

    output = capsys.readouterr().out
    assert "Failed to download Deja Vu, make sure yt_dlp is up to date" in output
    entries = read_review_entries(tmp_path)
    assert entries[0]["status"] == "no_candidates"
    assert entries[0]["queries"] == []
    assert entries[0]["top_candidates"] == []


def test_find_and_download_songs_can_suppress_match_report(monkeypatch, tmp_path, capsys):
    FakeYoutubeDL.instances = []
    song = spotify_song(track_url=None, num=1, tempo=None)
    reference_file = write_reference_file(tmp_path, song)
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [
                youtube_result(artists=[{"name": "Different Artist"}])
            ],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [],
        }
    )
    kwargs = download_kwargs(tmp_path, song, reference_file)
    kwargs["write_match_report"] = False
    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeYoutubeDL)

    yt.find_and_download_songs(kwargs)

    output = capsys.readouterr().out
    assert "Failed to download Deja Vu, make sure yt_dlp is up to date" in output
    assert not (tmp_path / REVIEW_FILENAME).exists()


def test_dump_json_uses_selector_and_skips_without_accepted_match(monkeypatch, tmp_path, capsys):
    FakeYoutubeDL.instances = []
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [],
        }
    )
    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.chdir(tmp_path)

    yt.dump_json([spotify_song()])

    output = capsys.readouterr().out
    assert "Failed to download Deja Vu, make sure yt_dlp is up to date" in output
    assert FakeYoutubeDL.instances[0].extracted == []
    entries = read_review_entries(tmp_path)
    assert entries[0]["status"] == "no_candidates"


def test_dump_json_passes_matching_options_to_selection(monkeypatch, tmp_path, capsys):
    FakeYoutubeDL.instances = []
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [
                youtube_result(album=None, duration_seconds=None, videoType=None, explicit=None)
            ],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
            ("Beyonce, JAY-Z - Deja Vu", "videos"): [],
        }
    )
    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.chdir(tmp_path)

    yt.dump_json([spotify_song()], allow_low_confidence=True)

    output = capsys.readouterr().out
    assert '"id": "yt123"' in output
    assert FakeYoutubeDL.instances[0].extracted == [
        ("https://music.youtube.com/watch?v=yt123", False)
    ]
    assert not (tmp_path / REVIEW_FILENAME).exists()


def test_dump_json_uses_selected_video_id(monkeypatch, tmp_path, capsys):
    FakeYoutubeDL.instances = []
    fake_ym = FakeYTMusic(
        {
            ("Beyonce, JAY-Z - Deja Vu", "songs"): [youtube_result(videoId="accepted")],
            ("Beyonce, JAY-Z Deja Vu B'Day", "songs"): [],
        }
    )
    monkeypatch.setattr(yt.ytmusicapi, "YTMusic", lambda: fake_ym)
    monkeypatch.setattr(yt.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.chdir(tmp_path)

    yt.dump_json([spotify_song()])

    output = capsys.readouterr().out
    assert '"id": "accepted"' in output
    assert FakeYoutubeDL.instances[0].extracted == [
        ("https://music.youtube.com/watch?v=accepted", False)
    ]
    assert not (tmp_path / REVIEW_FILENAME).exists()
