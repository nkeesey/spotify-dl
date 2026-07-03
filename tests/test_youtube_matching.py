from spotify_dl.youtube import (
    MATCH_ACCEPT_SCORE,
    MATCH_REVIEW_SCORE,
    YoutubeCandidate,
    best_candidate_match,
    dedupe_candidates,
    normalize_text,
    parse_duration_seconds,
    score_candidate,
    score_candidates,
    split_artists,
    spotify_track_terms,
    ytmusic_result_to_candidate,
)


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


def test_score_candidate_accepts_exact_official_song():
    decision = score_candidate(spotify_song(), youtube_candidate())

    assert decision.accepted is True
    assert decision.review is False
    assert decision.score >= MATCH_ACCEPT_SCORE
    assert decision.hard_reject_reasons == []
    assert "exact title match +35" in decision.reasons
    assert "primary artist match +25" in decision.reasons
    assert "duration within 2s +15" in decision.reasons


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
