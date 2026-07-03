from spotify_dl.youtube import (
    YoutubeCandidate,
    dedupe_candidates,
    normalize_text,
    parse_duration_seconds,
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
