"""Statistics from the Spotify "Extended streaming history" export.

The real files differ from Spotify's "Read Me First" PDF: `ts` is ISO UTC with a `Z`
(`2019-08-28T16:56:17Z`), the IP field is `ip_addr`, and there are audiobook fields.
"""

import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, tzinfo
from pathlib import Path

EXPORT_DIR: Path = Path("data")
FILE_PATTERN: str = "Streaming_History_*.json"
TOP_N: int = 10
MS_PER_MINUTE: int = 60_000


class NoExportError(Exception):
    def __init__(self, root: Path):
        super().__init__(
            f"No export loaded. Put the Extended streaming history into {root}/ and press r."
        )


@dataclass(frozen=True, slots=True)
class Play:
    played_at: datetime  # when the play ended, in local time
    ms_played: int
    track_uri: str
    artist: str
    track: str


@dataclass(frozen=True)
class Wrapped:
    year: int
    total_minutes: int
    top_artists: list[tuple[str, int]]  # (artist, minutes)
    top_tracks: list[tuple[str, str, int]]  # (track, artist, minutes)


def find_history_files(root: Path) -> list[Path]:
    """All streaming history files under `root`, also in the unzipped subfolder."""
    return sorted(root.rglob(FILE_PATTERN))


def parse_plays(records: Iterable[dict], tz: tzinfo | None = None) -> list[Play]:
    """Music plays only (no podcast episodes or audiobooks), without duplicate rows.

    `tz=None` converts the UTC timestamps to the system's local time.
    """
    seen: set[tuple] = set()
    plays: list[Play] = []
    for record in records:
        uri = record.get("spotify_track_uri")
        if not uri:
            continue
        key = (
            record["ts"],
            uri,
            record["ms_played"],
            record.get("reason_start"),
            record.get("reason_end"),
        )
        if key in seen:
            continue
        seen.add(key)
        plays.append(
            Play(
                played_at=datetime.fromisoformat(record["ts"]).astimezone(tz),
                ms_played=record["ms_played"],
                track_uri=uri,
                artist=record["master_metadata_album_artist_name"] or "Unknown artist",
                track=record["master_metadata_track_name"] or "Unknown track",
            )
        )
    return plays


def load_plays(root: Path = EXPORT_DIR, tz: tzinfo | None = None) -> list[Play]:
    files = find_history_files(root)
    if not files:
        raise NoExportError(root)

    def records() -> Iterable[dict]:
        for path in files:
            yield from json.loads(path.read_text(encoding="utf-8"))

    return parse_plays(records(), tz)


def to_minutes(ms: int) -> int:
    return round(ms / MS_PER_MINUTE)


def minutes_per_year(plays: Iterable[Play]) -> list[tuple[int, int]]:
    """(year, minutes) for every year with plays, newest year first."""
    ms_by_year: dict[int, int] = defaultdict(int)
    for play in plays:
        ms_by_year[play.played_at.year] += play.ms_played
    return [(year, to_minutes(ms)) for year, ms in sorted(ms_by_year.items(), reverse=True)]


def years(plays: Iterable[Play]) -> list[int]:
    """Years with plays, newest first."""
    return sorted({play.played_at.year for play in plays}, reverse=True)


def wrapped(plays: Iterable[Play], year: int, top_n: int = TOP_N) -> Wrapped:
    """Total minutes and the top artists and tracks by time played in one year."""
    total = 0
    artist_ms: dict[str, int] = defaultdict(int)
    track_ms: dict[str, int] = defaultdict(int)
    track_name: dict[str, tuple[datetime, str, str]] = {}
    for play in plays:
        if play.played_at.year != year:
            continue
        total += play.ms_played
        artist_ms[play.artist] += play.ms_played
        track_ms[play.track_uri] += play.ms_played
        # A track URI can have more than one spelling; use the newest one.
        current = track_name.get(play.track_uri)
        if current is None or play.played_at > current[0]:
            track_name[play.track_uri] = (play.played_at, play.track, play.artist)

    top_artists = sorted(artist_ms.items(), key=lambda item: item[1], reverse=True)[:top_n]
    top_tracks = sorted(track_ms.items(), key=lambda item: item[1], reverse=True)[:top_n]
    return Wrapped(
        year=year,
        total_minutes=to_minutes(total),
        top_artists=[(artist, to_minutes(ms)) for artist, ms in top_artists],
        top_tracks=[
            (track_name[uri][1], track_name[uri][2], to_minutes(ms)) for uri, ms in top_tracks
        ],
    )
