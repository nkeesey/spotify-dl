import json
import os
import re
import shutil
import subprocess
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass


ACOUSTID_LOOKUP_URL = "https://api.acoustid.org/v2/lookup"
DEFAULT_ACOUSTID_MIN_SCORE = 0.8


@dataclass(frozen=True)
class VerificationOptions:
    verify_audio: bool
    acoustid_api_key: str | None
    fpcalc_path: str
    acoustid_min_score: float = DEFAULT_ACOUSTID_MIN_SCORE


@dataclass(frozen=True)
class VerificationResult:
    verified: bool
    provider: str | None
    score: float | None
    reasons: list[str]
    error: str | None
    raw: dict | None


def coerce_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in {"1", "true", "t", "yes", "y", "on"}
    return bool(value)


def verification_options_from_kwargs(kwargs):
    api_key = kwargs.get("acoustid_api_key") or os.environ.get("ACOUSTID_API_KEY")
    fpcalc_path = kwargs.get("fpcalc_path") or os.environ.get("FPCALC") or "fpcalc"
    return VerificationOptions(
        verify_audio=coerce_bool(kwargs.get("verify_audio"), False),
        acoustid_api_key=api_key,
        fpcalc_path=fpcalc_path,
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


ARTIST_SPLIT_RE = re.compile(
    r"\s*(?:,|&|/|\bx\b|\bfeat\.?|\bft\.?|\bfeaturing\b|\bwith\b)\s*",
    re.IGNORECASE,
)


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
    return [artist.strip() for artist in ARTIST_SPLIT_RE.split(str(value)) if artist.strip()]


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


def title_matches(spotify_title, candidate_title):
    spotify_title = normalize_text(spotify_title)
    candidate_title = normalize_text(candidate_title)
    if not spotify_title or not candidate_title:
        return False
    if spotify_title == candidate_title:
        return True
    spotify_tokens = set(spotify_title.split())
    candidate_tokens = set(candidate_title.split())
    return spotify_tokens.issubset(candidate_tokens) or candidate_tokens.issubset(spotify_tokens)


def recording_artists(recording):
    return split_artists(recording.get("artists"))


def evaluate_acoustid_response(song, data, min_score=DEFAULT_ACOUSTID_MIN_SCORE):
    if data.get("status") != "ok":
        return VerificationResult(
            verified=False,
            provider="acoustid",
            score=None,
            reasons=[],
            error=f"acoustid status: {data.get('status', 'unknown')}",
            raw=data,
        )

    results = data.get("results") or []
    if not results:
        return VerificationResult(
            verified=False,
            provider="acoustid",
            score=None,
            reasons=[],
            error="acoustid returned no results",
            raw=data,
        )

    spotify_artists = split_artists(song.get("artist"))
    best_score = None
    best_reasons = []
    for result in results:
        score = result.get("score")
        if isinstance(score, (int, float)):
            best_score = score if best_score is None else max(best_score, score)
        if not isinstance(score, (int, float)) or score < min_score:
            continue

        recordings = result.get("recordings") or []
        for recording in recordings:
            title_ok = title_matches(song.get("name"), recording.get("title"))
            artist_ok = artists_overlap(spotify_artists, recording_artists(recording))
            if title_ok and artist_ok:
                return VerificationResult(
                    verified=True,
                    provider="acoustid",
                    score=float(score),
                    reasons=[
                        f"acoustid score {score}",
                        "recording title match",
                        "recording artist match",
                    ],
                    error=None,
                    raw=data,
                )
            candidate_reasons = []
            if not title_ok:
                candidate_reasons.append("recording title mismatch")
            if not artist_ok:
                candidate_reasons.append("recording artist mismatch")
            best_reasons = candidate_reasons or best_reasons

    if best_score is not None and best_score < min_score:
        best_reasons.append(f"acoustid score below {min_score}")
    return VerificationResult(
        verified=False,
        provider="acoustid",
        score=float(best_score) if best_score is not None else None,
        reasons=best_reasons,
        error="no matching acoustid recording",
        raw=data,
    )


def resolve_fpcalc(fpcalc_path):
    if os.sep in fpcalc_path:
        return fpcalc_path if os.path.exists(fpcalc_path) else None
    return shutil.which(fpcalc_path)


def fingerprint_audio_file(file_path, options):
    fpcalc = resolve_fpcalc(options.fpcalc_path)
    if fpcalc is None:
        return None, "fpcalc not found"

    try:
        result = subprocess.run(
            [fpcalc, "-json", str(file_path)],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except FileNotFoundError:
        return None, "fpcalc not found"
    except subprocess.TimeoutExpired:
        return None, "fpcalc timed out"

    if result.returncode != 0:
        return None, f"fpcalc failed: {result.stderr.strip()[:200]}"

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return None, "fpcalc returned invalid json"

    if not payload.get("fingerprint") or payload.get("duration") is None:
        return None, "fpcalc returned incomplete fingerprint"
    return payload, None


def lookup_acoustid(fingerprint, duration, api_key):
    body = urllib.parse.urlencode(
        {
            "client": api_key,
            "duration": int(round(float(duration))),
            "fingerprint": fingerprint,
            "meta": "recordings",
            "format": "json",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        ACOUSTID_LOOKUP_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # nosec
        return json.loads(response.read().decode("utf-8"))


def verify_audio_file(song, file_path, options):
    if not options.verify_audio:
        return VerificationResult(
            verified=False,
            provider=None,
            score=None,
            reasons=[],
            error="verification disabled",
            raw=None,
        )
    if not options.acoustid_api_key:
        return VerificationResult(
            verified=False,
            provider="acoustid",
            score=None,
            reasons=[],
            error="missing acoustid api key",
            raw=None,
        )

    fingerprint, error = fingerprint_audio_file(file_path, options)
    if error:
        return VerificationResult(
            verified=False,
            provider="acoustid",
            score=None,
            reasons=[],
            error=error,
            raw=None,
        )

    try:
        data = lookup_acoustid(
            fingerprint["fingerprint"],
            fingerprint["duration"],
            options.acoustid_api_key,
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        return VerificationResult(
            verified=False,
            provider="acoustid",
            score=None,
            reasons=[],
            error=f"acoustid lookup failed: {exc}",
            raw=None,
        )

    return evaluate_acoustid_response(song, data, options.acoustid_min_score)
