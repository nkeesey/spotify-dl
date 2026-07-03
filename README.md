# spotify-dl (Personal Fork)

Downloads songs from Spotify playlists, albums, or tracks by fetching metadata and downloading from YouTube.

> **Fork of [SathyaBhat/spotify-dl](https://github.com/SathyaBhat/spotify-dl)** with added playlist sync functionality for offline DJ libraries.

## What This Fork Adds

- **Playlist Sync Mode**: Keep local folders in sync with Spotify playlists
- **Folder Organization**: Group playlists into folders via `folders.json` mapping
- **Playlist Lookup by Name**: Reference playlists by name instead of URLs
- **Cron-friendly**: Designed for automated daily syncs
- **SoundCloud support**: Pass SoundCloud track or set URLs to `-l` alongside Spotify URLs
- **Strict YouTube matching**: Uses Spotify duration, ISRC, explicit flag, artist, title, and album metadata to avoid silent wrong-song downloads
- **Review files and manifest diagnostics**: Skipped matches are inspectable, and sync cache entries record accepted YouTube match details

## Prerequisites

- Python 3.8+
- ffmpeg (`brew install ffmpeg` on macOS, `apt install ffmpeg` on Ubuntu)
- Spotify API credentials from [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard)
- Optional for audio verification: Chromaprint `fpcalc` and an AcoustID API key

## Quick Start

### Installation

```bash
pip install spotify_dl
```

Or clone this repo and install in editable mode:
```bash
git clone https://github.com/c2keesey/spotify-dl.git
cd spotify-dl
pip install -e .
```

### Set up Spotify credentials

```bash
export SPOTIPY_CLIENT_ID='your-client-id'
export SPOTIPY_CLIENT_SECRET='your-client-secret'
```

### Basic usage

```bash
# Download a playlist
spotify_dl -l https://open.spotify.com/playlist/xxxxx -o ./music

# Custom folder name (instead of the auto-derived playlist/album/track name)
spotify_dl -l playlist_url -o ./music -n "My Mix"

# Parallel download (4 cores)
spotify_dl -mc 4 -l playlist_url

# With SponsorBlock (skip intros/outros)
spotify_dl -s y -l playlist_url

# High-trust mode: verify downloaded MP3 audio with AcoustID before saving
spotify_dl -l playlist_url --verify-audio --acoustid-api-key YOUR_KEY
```

## YouTube Matching and Review Files

Spotify-dl now uses stricter YouTube matching before downloading. It searches with stronger Spotify metadata, scores YouTube Music candidates, rejects obvious covers/remixes/live versions/wrong artists, and skips uncertain matches instead of silently saving a likely wrong song.

Skipped matches are written to `.spotify_dl_review.jsonl` in the relevant output folder. Each line includes the Spotify track, the queries used, the top candidates, scores, and reasons such as `no_candidates`, `low_confidence`, `hard_rejected`, or `verification_failed`.

Accepted sync downloads also write `.spotify_dl_match_results.jsonl`, and sync copies accepted match diagnostics into `.spotify_dl_manifest.json` so cache entries can answer which YouTube video was used and why it was accepted.

### Matching controls

| Flag | Sync config key | Description |
|------|-----------------|-------------|
| `--match-threshold INT` | `match_threshold` | Minimum score required to download. Default: `80` |
| `--duration-tolerance SECONDS` | `duration_tolerance` | Allowed Spotify/YouTube duration delta. Default: `10` |
| `--allow-low-confidence` | `allow_low_confidence` | Allow review-band candidates when no stronger match exists |
| `--no-match-report` | `write_match_report: false` | Disable `.spotify_dl_review.jsonl` output for skipped matches |

Use these carefully. Lower thresholds and low-confidence downloads may recover more tracks, but they also increase the chance of a wrong song.

### Optional audio verification

`--verify-audio` adds a slower high-trust check after a YouTube candidate is downloaded. It fingerprints the final MP3 with Chromaprint `fpcalc`, checks AcoustID, and only keeps the file if the returned recording metadata matches the Spotify track.

```bash
export ACOUSTID_API_KEY="your-key"
spotify_dl -l playlist_url --verify-audio

# If fpcalc is not on PATH
spotify_dl -l playlist_url --verify-audio --fpcalc-path /path/to/fpcalc
```

Verification requires MP3 conversion, so it cannot be used with `--skip_mp3`. It is disabled by default and is not required for normal installs.

## Playlist Sync Mode

The main feature of this fork. Keep local directories in sync with your Spotify playlists - great for maintaining an offline library for DJ software.

### How it works

1. Downloads each song once to a shared cache
2. Copies songs to individual playlist folders (self-contained, USB-drive ready)
3. Tracks what's been downloaded to enable incremental syncs
4. Detects additions and removals from playlists

### Config file

Create `sync_config.json`:

```json
{
  "output_dir": "~/Music/spotify-sync",
  "spotify_user_id": "YOUR_SPOTIFY_USER_ID",
  "folders_file": "folders.json",
  "match_threshold": 80,
  "duration_tolerance": 10,
  "allow_low_confidence": false,
  "write_match_report": true,
  "verify_audio": false
}
```

| Field | Description |
|-------|-------------|
| `output_dir` | Where to store downloaded music |
| `spotify_user_id` | Your Spotify user ID (for playlist lookup by name) |
| `folders_file` | Optional. Path to folder organization file |
| `match_threshold` | Optional. Minimum YouTube match score |
| `duration_tolerance` | Optional. Allowed duration delta in seconds |
| `allow_low_confidence` | Optional. Download review-band matches |
| `write_match_report` | Optional. Write skipped-match review JSONL |
| `verify_audio` | Optional. Verify MP3 audio with AcoustID |
| `acoustid_api_key` | Optional. AcoustID key for verification |
| `fpcalc_path` | Optional. Path to Chromaprint `fpcalc` |

### Running sync

```bash
# Full sync
spotify_dl --sync --config sync_config.json

# Dry run (preview what would happen)
spotify_dl --sync --config sync_config.json --dry-run

# Limit for testing
spotify_dl --sync --config sync_config.json --limit-playlists 2 --limit 5
```

### CLI flags

| Flag | Description |
|------|-------------|
| `--sync` | Enable sync mode |
| `--config PATH` | Path to sync config file |
| `--dry-run` | Preview changes without downloading |
| `--limit N` | Max songs per playlist (for testing) |
| `--limit-playlists N` | Max playlists to process (for testing) |

## Folder Organization

Organize playlists into folders using a `folders.json` file in the project root (see `folders.json.example`):

```json
{
  "House": [
    "Deep House Vibes",
    "Tech House Essentials"
  ],
  "Bass": [
    "Dubstep Bangers",
    "DnB Favorites"
  ]
}
```

This creates a folder structure like:
```
output_dir/
  House/
    Deep House Vibes/
      song1.mp3
      song2.mp3
    Tech House Essentials/
      ...
  Bass/
    ...
```

Playlists are matched by name from your Spotify library.

## Automated Sync (Cron)

Example cron job for daily sync at 3am:

```bash
# crontab -e
0 3 * * * /path/to/sync_cron.sh >> /var/log/spotify_sync.log 2>&1
```

See `sync_cron.sh` for an example script.

## Known Limitations

- **Japanese brackets in playlist names**: Spotify's API doesn't return playlists with certain Unicode characters like `「」` in their names. Workaround: rename the playlist to use standard characters.

## Credits

This is a fork of [SathyaBhat/spotify-dl](https://github.com/SathyaBhat/spotify-dl). See the [original contributors](https://github.com/SathyaBhat/spotify-dl/graphs/contributors).

## License

MIT
