import json

from spotify_dl.constants import MANIFEST_FILENAME
from spotify_dl import sync
from spotify_dl import youtube as yt


def track(**overrides):
    data = {
        "name": "Deja Vu",
        "artist": "Beyonce, JAY-Z",
    }
    data.update(overrides)
    return data


def test_cache_manifest_entry_includes_match_metadata():
    entry = sync.cache_manifest_entry(
        track(isrc="TRACKISRC", duration_ms=235000),
        "Beyonce, JAY-Z - Deja Vu.mp3",
        {
            "youtube_id": "yt123",
            "match_score": 95,
            "match_reasons": ["exact title match +35"],
            "isrc": "RESULTISRC",
            "duration_ms": 236000,
            "verified": False,
            "verified_at": None,
            "verification_provider": None,
            "verification_score": 0.97,
            "verification_reasons": ["recording title match"],
        },
    )

    assert entry["youtube_id"] == "yt123"
    assert entry["match_score"] == 95
    assert entry["match_reasons"] == ["exact title match +35"]
    assert entry["isrc"] == "RESULTISRC"
    assert entry["duration_ms"] == 236000
    assert entry["verified"] is False
    assert entry["verified_at"] is None
    assert entry["verification_provider"] is None
    assert entry["verification_score"] == 0.97
    assert entry["verification_reasons"] == ["recording title match"]


def test_cache_manifest_entry_without_match_metadata_keeps_spotify_fields():
    entry = sync.cache_manifest_entry(
        track(isrc="TRACKISRC", duration_ms=235000),
        "Beyonce, JAY-Z - Deja Vu.mp3",
    )

    assert entry["name"] == "Deja Vu"
    assert entry["artist"] == "Beyonce, JAY-Z"
    assert entry["filename"] == "Beyonce, JAY-Z - Deja Vu.mp3"
    assert entry["isrc"] == "TRACKISRC"
    assert entry["duration_ms"] == 235000
    assert "youtube_id" not in entry
    assert entry["verified"] is False
    assert entry["verified_at"] is None
    assert entry["verification_provider"] is None


def test_load_match_results_keeps_latest_result_for_spotify_id(tmp_path):
    yt.append_match_result(tmp_path, {"spotify_id": "sid", "youtube_id": "old"})
    yt.append_match_result(tmp_path, {"spotify_id": "sid", "youtube_id": "new"})
    yt.append_match_result(tmp_path, {"spotify_id": None, "youtube_id": "ignored"})

    assert yt.load_match_results(tmp_path) == {"sid": {"spotify_id": "sid", "youtube_id": "new"}}


def test_load_manifest_accepts_old_manifest_without_match_metadata(tmp_path):
    manifest = {
        "version": 1,
        "cache": {
            "sid": {
                "name": "Deja Vu",
                "artist": "Beyonce, JAY-Z",
                "filename": "Beyonce, JAY-Z - Deja Vu.mp3",
                "downloaded_at": "2026-01-01T00:00:00",
            }
        },
        "playlists": {},
    }
    (tmp_path / MANIFEST_FILENAME).write_text(json.dumps(manifest), encoding="utf-8")

    assert sync.load_manifest(tmp_path) == manifest


def test_cache_reuse_does_not_erase_existing_match_metadata(monkeypatch, tmp_path):
    cache_dir = tmp_path / ".cache"
    cache_dir.mkdir()
    cached_file = cache_dir / "Beyonce, JAY-Z - Deja Vu.mp3"
    cached_file.write_text("cached", encoding="utf-8")
    existing_manifest = {
        "version": 1,
        "cache": {
            "sid": {
                "name": "Deja Vu",
                "artist": "Beyonce, JAY-Z",
                "filename": "Beyonce, JAY-Z - Deja Vu.mp3",
                "downloaded_at": "2026-01-01T00:00:00",
                "youtube_id": "yt-existing",
                "match_score": 95,
                "match_reasons": ["exact title match +35"],
            }
        },
        "playlists": {},
    }
    (tmp_path / MANIFEST_FILENAME).write_text(
        json.dumps(existing_manifest), encoding="utf-8"
    )
    monkeypatch.setattr(
        sync,
        "load_config",
        lambda _path: {"output_dir": str(tmp_path), "playlists": ["playlist-url"]},
    )
    monkeypatch.setattr(sync, "get_tokens", lambda: ("client", "secret"))
    monkeypatch.setattr(sync.spotipy, "Spotify", lambda *args, **kwargs: object())
    monkeypatch.setattr(sync, "parse_spotify_url", lambda _url: ("playlist", "playlistid"))
    monkeypatch.setattr(sync, "get_item_name", lambda *_args: "Playlist")
    monkeypatch.setattr(
        sync,
        "fetch_tracks",
        lambda *_args: [
            track(spotify_id="sid", isrc="TRACKISRC", duration_ms=235000)
        ],
    )
    monkeypatch.setattr(
        sync,
        "download_to_cache_batch",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("download should not be called for cached tracks")
        ),
    )

    sync.run_sync("ignored-config-path")

    manifest = sync.load_manifest(tmp_path)
    assert manifest["cache"]["sid"]["youtube_id"] == "yt-existing"
    assert manifest["cache"]["sid"]["match_score"] == 95
    assert manifest["cache"]["sid"]["match_reasons"] == ["exact title match +35"]


def test_download_to_cache_batch_passes_matching_config(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(sync, "download_songs", lambda **kwargs: calls.append(kwargs))

    result = sync.download_to_cache_batch(
        [("spotify-track-id", track())],
        tmp_path,
        {
            "match_threshold": 90,
            "duration_tolerance": 20,
            "allow_low_confidence": True,
            "write_match_report": False,
            "verify_audio": True,
            "acoustid_api_key": "api-key",
            "fpcalc_path": "/usr/local/bin/fpcalc",
        },
    )

    assert result == {}
    assert calls[0]["match_threshold"] == 90
    assert calls[0]["duration_tolerance"] == 20
    assert calls[0]["allow_low_confidence"] is True
    assert calls[0]["write_match_report"] is False
    assert calls[0]["verify_audio"] is True
    assert calls[0]["acoustid_api_key"] == "api-key"
    assert calls[0]["fpcalc_path"] == "/usr/local/bin/fpcalc"


def test_download_to_cache_batch_uses_strict_matching_defaults(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(sync, "download_songs", lambda **kwargs: calls.append(kwargs))

    result = sync.download_to_cache_batch([("spotify-track-id", track())], tmp_path, {})

    assert result == {}
    assert calls[0]["match_threshold"] == 80
    assert calls[0]["duration_tolerance"] == 10
    assert calls[0]["allow_low_confidence"] is False
    assert calls[0]["write_match_report"] is True
    assert calls[0]["verify_audio"] is False
    assert calls[0]["acoustid_api_key"] is None
    assert calls[0]["fpcalc_path"] is None
