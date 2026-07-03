from spotipy.oauth2 import SpotifyClientCredentials
from spotipy.exceptions import SpotifyException
from spotify_dl.spotify import fetch_tracks
import spotipy
import base64
import pytest


def spotify_auth():
    # test client ids, b64 for just to deter.
    client = spotipy.Spotify(
        auth_manager=SpotifyClientCredentials(
            client_id=base64.b64decode("NjliZDE4ZjNiNDY3NGMyNTkwNTllMzE5YTQ1ZGQwMzY=").decode("ascii"),
            client_secret=base64.b64decode("NTczY2UwYmM2OWUzNDdkNzg3NjgwZDBlMzJmOTQ3MGM=").decode("ascii"),
        )
    )
    return client


IDENTITY_KEYS = {"duration_ms", "isrc", "explicit"}


def assert_song_matches(actual, expected):
    for key, value in expected.items():
        assert actual.get(key) == value
    assert IDENTITY_KEYS.issubset(actual.keys())
    assert actual["explicit"] in (True, False)


def assert_songs_match(actual, expected):
    assert len(actual) == len(expected)
    for actual_song, expected_song in zip(actual, expected):
        assert_song_matches(actual_song, expected_song)


def fetch_tracks_or_skip(sp, item_type, item_id):
    try:
        return fetch_tracks(sp, item_type, item_id)
    except SpotifyException as exc:
        pytest.skip(f"Spotify API unavailable for live fixture: {exc}")


def test_spotify_playlist_fetch_one():
    sp = spotify_auth()
    url = "https://open.spotify.com/playlist/1EqaIF6DswCUE0I6gAzQQv?si=9BzJyGNRSGOZ-nsL66WmmA"
    item_type = "playlist"
    songs = fetch_tracks_or_skip(sp, item_type, url)
    assert_song_matches(songs[0], {
        "album": "Hell Freezes Over (Remaster 2018)",
        "artist": "Eagles",
        "cover": "https://i.scdn.co/image/ab67616d0000b27396d28597a5ae44ab66552183",
        "genre": "classic rock",
        "name": "Hotel California - Live On MTV, 1994",
        "num": 6,
        "num_tracks": 15,
        "year": "1994",
        "track_url": None,
        "playlist_num": 1,
        "spotify_id": "2GpBrAoCwt48fxjgjlzMd4",
        'tempo': None,
    })


def test_spotify_playlist_fetch_more():
    sp = spotify_auth()
    url = "https://open.spotify.com/playlist/3cEYpjA9oz9GiPac4AsH4n"
    item_type = "playlist"
    songs = fetch_tracks_or_skip(sp, item_type, url)
    assert_songs_match(songs, [
        {
            "album": "Progressive Psy Trance Picks Vol.8",
            "artist": "Odiseo",
            "cover": "https://i.scdn.co/image/ab67616d0000b273ce6d0eef0c1ce77e5f95bbbc",
            "genre": "psytrance",
            "name": "Api",
            "num": 10,
            "track_url": None,
            "num_tracks": 20,
            "year": "2012",
            "playlist_num": 1,
            "spotify_id": "4rzfv0JLZfVhOhbSQ8o5jZ",
            'tempo': None,
        },
        {
            "album": "Wellness & Dreaming Source",
            "artist": "Vlasta Marek",
            "cover": "https://i.scdn.co/image/ab67616d0000b273aa2ff29970d9a63a49dfaeb2",
            "genre": "",
            "name": "Is",
            "num": 21,
            "num_tracks": 25,
            "year": "2015",
            "playlist_num": 2,
            "track_url": None,
            "spotify_id": "5o3jMYOSbaVz3tkgwhELSV",
            'tempo': None,
        },
        {
            "album": "This Is Happening",
            "artist": "LCD Soundsystem",
            "cover": "https://i.scdn.co/image/ab67616d0000b273ee0d0dce888c6c8a70db6e8b",
            "genre": "alternative dance",
            "name": "All I Want",
            "num": 4,
            "num_tracks": 9,
            "track_url": None,
            "year": "2010",
            "playlist_num": 3,
            "spotify_id": "4Cy0NHJ8Gh0xMdwyM9RkQm",
            'tempo': None,
        },
        {
            "album": "Glenn Horiuchi Trio / Gelenn Horiuchi Quartet: Mercy / Jump Start "
            "/ Endpoints / Curl Out / Earthworks / Mind Probe / Null Set / "
            "Another Space (A)",
            "artist": "Glenn Horiuchi, Glenn Horiuchi Trio",
            "cover": "https://i.scdn.co/image/ab67616d0000b2738b7447ac3daa1da18811cf7b",
            "genre": "free jazz",
            "name": "Endpoints",
            "num": 2,
            "num_tracks": 8,
            "year": "2011",
            "track_url": None,
            "playlist_num": 4,
            "spotify_id": "6hvFrZNocdt2FcKGCSY5NI",
            'tempo': None,
        },
        {
            "album": "All The Best (Spanish Version)",
            "artist": "Zucchero",
            "cover": "https://i.scdn.co/image/ab67616d0000b27304e57d181ff062f8339d6c71",
            "name": "You Are So Beautiful",
            "num": 18,
            "track_url": None,
            "genre": "italo dance",
            "num_tracks": 18,
            "year": "2007",
            "playlist_num": 5,
            "spotify_id": "2E2znCPaS8anQe21GLxcvJ",
            'tempo': None,
        },
    ])


def test_spotify_track_fetch_one():
    sp = spotify_auth()
    url = "https://open.spotify.com/track/2GpBrAoCwt48fxjgjlzMd4?si=xzZIHC5hSGuSEAXXkxgKiw"
    item_type = "track"
    songs = fetch_tracks_or_skip(sp, item_type, url)
    assert_song_matches(songs[0], {
        "album": "Hell Freezes Over (Remaster 2018)",
        "artist": "Eagles",
        "cover": "https://i.scdn.co/image/ab67616d0000b27396d28597a5ae44ab66552183",
        "genre": "classic rock",
        "name": "Hotel California - Live On MTV, 1994",
        "num": 6,
        "num_tracks": 15,
        "year": "1994",
        "track_url": None,
        "playlist_num": 1,
        "spotify_id": "2GpBrAoCwt48fxjgjlzMd4",
        'tempo': None,
    })


def test_spotify_album_fetch_one():
    sp = spotify_auth()
    url = "https://open.spotify.com/album/1IVEQdX6Y37za9PMB0afPX?si=Hz8CMaYpTx2O0PeuDglKaA"
    item_type = "album"
    songs = fetch_tracks_or_skip(sp, item_type, url)
    assert_song_matches(songs[0], {
        "album": "Simple Song",
        "artist": "The Shins, James Mercer",
        "cover": "https://i.scdn.co/image/ab67616d0000b2737f6f8d24f3bba324727d6021",
        "genre": "indie",
        "name": "Simple Song",
        "num": 1,
        "track_url": None,
        "num_tracks": 1,
        "year": "2012",
        "playlist_num": 1,
        "spotify_id": "5EoKQDGE2zxrTfRFZF52u5",
        'tempo': None,
    })


def test_spotify_album_fetch_more():
    sp = spotify_auth()
    url = "https://open.spotify.com/album/2RKEso6nin3nhRyAd36Omv?si=KEBaFQxYR9-nRJLarH2QNQ"
    item_type = "album"
    songs = fetch_tracks_or_skip(sp, item_type, url)
    assert_songs_match(songs, [
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "Procession - Remastered 2011",
            "num": 1,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 1,
            "spotify_id": "69Yw7H4bRIwfIxL0ZCZy8y",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "Father To Son - Remastered 2011",
            "num": 2,
            "num_tracks": 16,
            "track_url": None,
            "year": "1974",
            "playlist_num": 2,
            "spotify_id": "5GGSjXZeTgX9sKYBtl8K6U",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "White Queen (As It Began) - Remastered 2011",
            "num": 3,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 3,
            "spotify_id": "0Ssh20fuVhmasLRJ97MLnp",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "Some Day One Day - Remastered 2011",
            "num": 4,
            "num_tracks": 16,
            "track_url": None,
            "year": "1974",
            "playlist_num": 4,
            "spotify_id": "2LasW39KJDE4VH9hTVNpE2",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "The Loser In The End - Remastered 2011",
            "num": 5,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 5,
            "spotify_id": "6jXrIu3hWbmJziw34IHIwM",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "Ogre Battle - Remastered 2011",
            "num": 6,
            "num_tracks": 16,
            "year": "1974",
            "track_url": None,
            "playlist_num": 6,
            "spotify_id": "5dHmGuUeRgp5f93G69tox5",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "The Fairy Feller's Master-Stroke - Remastered 2011",
            "num": 7,
            "num_tracks": 16,
            "track_url": None,
            "year": "1974",
            "playlist_num": 7,
            "spotify_id": "2KPj0oB7cUuHQ3FuardOII",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "Nevermore - Remastered 2011",
            "num": 8,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 8,
            "spotify_id": "34CcBjL9WqEAtnl2i6Hbxa",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "The March Of The Black Queen - Remastered 2011",
            "num": 9,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 9,
            "spotify_id": "1x9ak6LGIazLhfuaSIEkhG",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "Funny How Love Is - Remastered 2011",
            "num": 10,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 10,
            "spotify_id": "4CITL18Tos0PscW1amCK4j",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "Seven Seas Of Rhye - Remastered 2011",
            "num": 11,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 11,
            "spotify_id": "1e9Tt3nKBwRbuaU79kN3dn",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "See What A Fool I've Been - Live BBC Session, London / July 1973 / " "2011 Remix",
            "num": 1,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 12,
            "spotify_id": "0uHqoDT7J2TYBsJx6m4Tvi",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "White Queen (As It Began) - Live At Hammersmith Odeon, London / " "December 1975",
            "num": 2,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 13,
            "spotify_id": "3MIueGYoNiyBNfi5ukDgAK",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "Seven Seas Of Rhye - Instrumental Mix 2011",
            "num": 3,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 14,
            "spotify_id": "34WAOFWdJ83a3YYrDAZTjm",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "Nevermore - Live BBC Session, London / April 1974",
            "num": 4,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 15,
            "spotify_id": "2AFIPUlApcUwGEgOSDwoBz",
            'tempo': None,
        },
        {
            "album": "Queen II (Deluxe Remastered Version)",
            "artist": "Queen",
            "cover": "https://i.scdn.co/image/ab67616d0000b273dcf482c792ef848d7a994fd5",
            "genre": "classic rock",
            "name": "See What A Fool I’ve Been - B-Side Version / Remastered 2011",
            "num": 5,
            "track_url": None,
            "num_tracks": 16,
            "year": "1974",
            "playlist_num": 16,
            "spotify_id": "4G4Sf18XkFvNTV5vAxiQyd",
            'tempo': None,
        },
    ])
    assert (len(songs)) == 16


def test_spotify_playlist_fetch_local_file():
    sp = spotify_auth()
    url = "https://open.spotify.com/playlist/1TWZ36xJ8qkvSeAQQUvU5b?si=ad56b6bb085b4ab9"
    item_type = "playlist"
    songs = fetch_tracks_or_skip(sp, item_type, url)
    assert_songs_match(songs, [
        {
            "album": "Yoshi's Island",
            "artist": "Koji Kondo",
            "cover": None,
            "genre": "",
            "name": "Flower Garden",
            "num": 0,
            "track_url": None,
            "num_tracks": None,
            "year": "",
            "playlist_num": 1,
            "spotify_id": None,
            "tempo": None, 
        }
    ])


def fake_album():
    return {
        "name": "Fake Album",
        "release_date": "2024-01-01",
        "total_tracks": 1,
        "images": [{"url": "http://img/album.jpg"}],
    }


def fake_track(**overrides):
    track = {
        "id": "spotify-track-id",
        "name": "Fake Song",
        "artists": [{"name": "Fake Artist"}],
        "album": fake_album(),
        "track_number": 1,
        "duration_ms": 123456,
        "external_ids": {"isrc": "USFAKE123456"},
        "explicit": True,
    }
    track.update(overrides)
    return track


class FakePlaylistSpotify:
    def playlist_items(self, playlist_id, fields, additional_types, offset):
        self.playlist_args = {
            "playlist_id": playlist_id,
            "fields": fields,
            "additional_types": additional_types,
            "offset": offset,
        }
        return {"total": 1, "items": [{"track": fake_track()}]}


def test_playlist_fetch_includes_identity_metadata():
    sp = FakePlaylistSpotify()

    songs = fetch_tracks(sp, "playlist", "playlist-id")

    assert songs[0]["duration_ms"] == 123456
    assert songs[0]["isrc"] == "USFAKE123456"
    assert songs[0]["explicit"] is True
    assert "items.track.duration_ms" in sp.playlist_args["fields"]
    assert "items.track.external_ids" in sp.playlist_args["fields"]
    assert "items.track.explicit" in sp.playlist_args["fields"]


class FakeTrackSpotify:
    def track(self, track_id):
        self.track_id = track_id
        return fake_track()


def test_track_fetch_includes_identity_metadata():
    sp = FakeTrackSpotify()

    songs = fetch_tracks(sp, "track", "spotify-track-id")

    assert songs[0]["duration_ms"] == 123456
    assert songs[0]["isrc"] == "USFAKE123456"
    assert songs[0]["explicit"] is True


class FakeTrackMissingExternalIdsSpotify:
    def track(self, track_id):
        return fake_track(external_ids=None, explicit=None)


def test_missing_external_ids_returns_no_isrc_and_boolean_explicit():
    sp = FakeTrackMissingExternalIdsSpotify()

    songs = fetch_tracks(sp, "track", "spotify-track-id")

    assert songs[0]["duration_ms"] == 123456
    assert songs[0]["isrc"] is None
    assert songs[0]["explicit"] is False


class FakeAlbumSpotify:
    def __init__(self):
        self.tracks_calls = []

    def album(self, album_id):
        return fake_album()

    def album_tracks(self, album_id, offset):
        return {
            "total": 1,
            "items": [
                {
                    "id": "album-track-id",
                    "name": "Album Song",
                    "artists": [{"name": "Album Artist"}],
                    "track_number": 1,
                }
            ],
        }

    def tracks(self, tracks):
        self.tracks_calls.append(tracks)
        return {
            "tracks": [
                fake_track(
                    id="album-track-id",
                    name="Album Song",
                    artists=[{"name": "Album Artist"}],
                    duration_ms=234567,
                    external_ids={"isrc": "USALBUM12345"},
                    explicit=False,
                )
            ]
        }


def test_album_fetch_hydrates_identity_metadata_by_page():
    sp = FakeAlbumSpotify()

    songs = fetch_tracks(sp, "album", "album-id")

    assert sp.tracks_calls == [["album-track-id"]]
    assert songs[0]["duration_ms"] == 234567
    assert songs[0]["isrc"] == "USALBUM12345"
    assert songs[0]["explicit"] is False


class FakeAlbumLocalTrackSpotify:
    def album(self, album_id):
        return fake_album()

    def album_tracks(self, album_id, offset):
        return {
            "total": 1,
            "items": [
                {
                    "id": None,
                    "name": "Local Album Song",
                    "artists": [{"name": "Local Artist"}],
                    "track_number": 0,
                }
            ],
        }

    def tracks(self, tracks):
        raise AssertionError("tracks() should not be called for missing Spotify IDs")


def test_album_fetch_skips_hydration_for_missing_spotify_id():
    sp = FakeAlbumLocalTrackSpotify()

    songs = fetch_tracks(sp, "album", "album-id")

    assert songs[0]["spotify_id"] is None
    assert songs[0]["duration_ms"] is None
    assert songs[0]["isrc"] is None
    assert songs[0]["explicit"] is False
