from spotify_dl import sync


def track(**overrides):
    data = {
        "name": "Deja Vu",
        "artist": "Beyonce, JAY-Z",
    }
    data.update(overrides)
    return data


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
        },
    )

    assert result == {}
    assert calls[0]["match_threshold"] == 90
    assert calls[0]["duration_tolerance"] == 20
    assert calls[0]["allow_low_confidence"] is True
    assert calls[0]["write_match_report"] is False


def test_download_to_cache_batch_uses_strict_matching_defaults(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(sync, "download_songs", lambda **kwargs: calls.append(kwargs))

    result = sync.download_to_cache_batch([("spotify-track-id", track())], tmp_path, {})

    assert result == {}
    assert calls[0]["match_threshold"] == 80
    assert calls[0]["duration_tolerance"] == 10
    assert calls[0]["allow_low_confidence"] is False
    assert calls[0]["write_match_report"] is True
