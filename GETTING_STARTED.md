# Getting started

### Pre-requisites

You need Python 3.8+. To download songs as MP3, you will need ffmpeg.

- macOS: `brew install ffmpeg`
- Linux: `sudo apt install ffmpeg` (Debian/Ubuntu) or use your distro's package manager
- Windows: Download from [ffmpeg.org](https://ffmpeg.org/download.html) and add to PATH

1.  Install using pip

        pip3 install spotify_dl

1.  Login to [Spotify developer console](https://developer.spotify.com/dashboard) and click on "Create an App". Fill in details for name and description

1.  Make a note of Client ID and Client Secret. These values need to be then set `SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET` environment variables respectively.

    You can set environment variables as mentioned below:

    Linux:

            export SPOTIPY_CLIENT_ID=your-spotify-client-id
            export SPOTIPY_CLIENT_SECRET=your-spotify-client-secret

    Windows Powershell:
    
            $env:SPOTIPY_CLIENT_ID=your-spotify-client-id
            $env:SPOTIPY_CLIENT_SECRET=your-spotify-client-secret

    Windows CMD:
    
            set SPOTIPY_CLIENT_ID=your-spotify-client-id
            set SPOTIPY_CLIENT_SECRET=your-spotify-client-secret

    See [this question](http://superuser.com/a/284351/4377) for more info,

1.  Run the script using `spotify_dl`. spotify_dl accepts different parameters, for more details run `spotify_dl -h`.

    For most users `spotify_dl -l spotify_playlist_link -o download_directory` should do where

    - `spotify_playlist_link` is a link to Spotify's playlist. You can get it from the 3-dot menu.

    ![image](images/spotify-playlist.png)

    spotify_dl also supports downloading multiple playlist, you can pass them like below:

    `spotify_dl -l spotify_playlist1 spotify_playlist2 -o download_directory`

    - `download_directory` is the location where the songs must be downloaded to. If you give a `.` then it will download to the current directory.

1.  To retrieve download songs as MP3, you will need ffmpeg installed (see Pre-requisites above). If you prefer to skip MP3 conversion, pass `-m` or `--skip_mp3` as a parameter when running the script

1.  If you prefer to skip MP3 conversion, pass `-m` or `--skip_mp3` as a parameter when running the script

1.  If you wish to download via proxy, pass `-p` flag with the URL of the proxy

    For HTTP:

         spotify_dl -p "http://username:password@hostname:port" or "http://hostname:port"

    For SOCKS5

         spotify_dl -p "socks5://username:password@hostname:port" or "socks5://hostname:port"

1.  Spotify-dl can make use of SponsorBlock and skip non-music sections when downloading from YouTube. This is disabled by default and can be enabled using:

        spotify_dl -l spotify_playlist_link -s y

### Why did a track skip?

spotify_dl now uses strict YouTube matching by default. It compares Spotify metadata such as title, artists, album, duration, explicit flag, and ISRC against YouTube Music results. If the best result looks like the wrong artist, cover, remix, live version, bad duration, or an otherwise low-confidence match, the track is skipped instead of silently saving the wrong song.

Skipped matches are written to `.spotify_dl_review.jsonl` in the output folder for that playlist, album, or sync cache. The web UI also shows a short skipped-track reason in the job details panel.

To loosen matching for a one-off run:

```bash
spotify_dl -l spotify_playlist_link --match-threshold 70
spotify_dl -l spotify_playlist_link --duration-tolerance 20
spotify_dl -l spotify_playlist_link --allow-low-confidence
```

To disable skipped-match report files:

```bash
spotify_dl -l spotify_playlist_link --no-match-report
```

For sync mode, use the matching config keys:

```json
{
  "match_threshold": 80,
  "duration_tolerance": 10,
  "allow_low_confidence": false,
  "write_match_report": true
}
```

### Optional audio verification

For a slower high-trust mode, `--verify-audio` fingerprints the downloaded MP3 with Chromaprint `fpcalc`, checks AcoustID, and only keeps the file if the returned recording metadata matches the Spotify track.

```bash
export ACOUSTID_API_KEY=your-acoustid-api-key
spotify_dl -l spotify_playlist_link --verify-audio

# If fpcalc is not on PATH
spotify_dl -l spotify_playlist_link --verify-audio --fpcalc-path /path/to/fpcalc

# Or pass the key explicitly
spotify_dl -l spotify_playlist_link --verify-audio --acoustid-api-key your-acoustid-api-key
```

Audio verification requires MP3 conversion, so do not combine it with `--skip_mp3`. `fpcalc` and AcoustID are optional and are not needed for normal downloads.

### Use Docker

Build the Docker image from the Dockerfile, run the following command in the spotify_dl root directory: `docker build -t spotify_dl .`

Run the Docker image with your client ID and secret:

```bash
docker run -d --rm \
		   -e SPOTIPY_CLIENT_ID=client_id \
		   -e SPOTIPY_CLIENT_SECRET=client_secret \
		   -v "download_directory":/download \
		   spotify_dl \
		   spotify_dl -l "spotify_playlist_link" -o /download
```

Replace `download_directory` with the path to the directory you want songs in. Set `"download_directory"` to `"$(pwd)"` to download to the current directory on Linux.

You can also run the bulk downloading script, make sure to configure it first: `bash bulk_docker_download.sh`

### How do I set defaults?

You can set defaults per user by creating a file at `~/.spotify_dl_settings`. Create a key with value for every argument you want a default for. Example:

```json
{
  "output": "/home/foo/spotify-dl-output",
  "verbose": "true",
  "skip_mp3": "t"
}
```
