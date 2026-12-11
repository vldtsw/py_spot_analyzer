"""Statistics from the Spotify "Extended streaming history" export.

The real files differ from Spotify's "Read Me First" PDF: `ts` is ISO UTC with a `Z`
(`2019-08-28T16:56:17Z`), the IP field is `ip_addr`, and there are audiobook fields.
"""

import calendar
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any

import msgspec

EXPORT_DIR: Path = Path("data")
FILE_PATTERN: str = "Streaming_History_*.json"
TOP_N: int = 10
MS_PER_MINUTE: int = 60_000
SKIP_MS: int = 30_000  # a play shorter than this counts as a skip
UNKNOWN_COUNTRY: str = "ZZ"  # the export's code for an unknown country


class Record(msgspec.Struct, frozen=True, gc=False):
    """The fields the app reads from one export row; msgspec skips the others.

    Frozen, so equal rows hash equal: that is how exact duplicates are dropped.
    """

    ts: str  # UTC, "2019-08-28T16:56:17Z"
    ms_played: int
    spotify_track_uri: str | None = None
    master_metadata_album_artist_name: str | None = None
    master_metadata_track_name: str | None = None
    master_metadata_album_album_name: str | None = None
    platform: str | None = None
    conn_country: str | None = None
    shuffle: bool | None = None
    offline: bool | None = None
    reason_start: str | None = None
    reason_end: str | None = None


RECORDS = msgspec.json.Decoder(list[Record])


class NoExportError(Exception):
    def __init__(self, root: Path):
        super().__init__(
            f"No export loaded. Put the Extended streaming history into {root}/ and press r."
        )


class Play(msgspec.Struct, frozen=True, gc=False):  # a Struct is built much faster than a dataclass
    played_at: datetime  # when the play ended, in local time (naive when no tz is given)
    ms_played: int
    track_uri: str
    artist: str
    track: str
    album: str = "Unknown album"
    device: str = "Other"  # platform family, see `device_family`
    country: str = UNKNOWN_COUNTRY
    shuffle: bool = False
    offline: bool = False


@dataclass(frozen=True)
class Wrapped:
    year: int | None  # None = all time
    total_minutes: int
    top_artists: list[tuple[str, int]]  # (artist, minutes)
    top_tracks: list[tuple[str, str, int]]  # (track, artist, minutes)
    top_albums: list[tuple[str, str, int]] = field(default_factory=list)  # (album, artist, minutes)
    plays: int = 0
    skips: int = 0  # plays shorter than SKIP_MS
    shuffle_minutes: int = 0
    offline_minutes: int = 0
    devices: list[tuple[str, int]] = field(default_factory=list)  # (device family, minutes), most first
    countries: list[tuple[str, int]] = field(default_factory=list)  # (country code, minutes), most first

    def share(self, minutes: int) -> float:
        return minutes / self.total_minutes if self.total_minutes else 0.0

    @property
    def skip_share(self) -> float:
        return self.skips / self.plays if self.plays else 0.0


def device_family(platform: str | None) -> str:
    """Group the export's raw platform text ("Android OS 11 API 30 (Google, Pixel 4a)") by OS."""
    text = (platform or "").lower()
    if text.startswith("web_player"):
        return "Web player"
    if text.startswith("partner") or "cast" in text or "sonos" in text:
        return "Speakers and TV"
    if text.startswith("android"):
        return "Android"
    if text.startswith("ios") or "iphone" in text or "ipad" in text:
        return "iOS"
    if text.startswith("windows"):
        return "Windows"
    if text.startswith(("os x", "macos", "mac os")):
        return "macOS"
    if "linux" in text:
        return "Linux"
    return "Other"


def find_history_files(root: Path) -> list[Path]:
    """All streaming history files under `root`, also in the unzipped subfolder."""
    return sorted(root.rglob(FILE_PATTERN))


def parse_plays(records: Iterable[Record], tz: tzinfo | None = None) -> list[Play]:
    """Music plays only (no podcast episodes or audiobooks), without duplicate rows.

    `tz=None` gives naive datetimes in the system's local time.
    """
    seen: set[Record] = set()
    plays: list[Play] = []
    # Local names: this loop runs once per row (about 400,000 times for a big export).
    add_seen, add_play = seen.add, plays.append
    parse_ts, fromtimestamp = datetime.fromisoformat, datetime.fromtimestamp
    devices: dict[str | None, str] = {}  # a few dozen distinct platform texts
    for record in records:
        uri = record.spotify_track_uri
        if not uri or record in seen:
            continue
        add_seen(record)
        add_play(
            Play(
                played_at=fromtimestamp(parse_ts(record.ts).timestamp(), tz),
                ms_played=record.ms_played,
                track_uri=uri,
                artist=record.master_metadata_album_artist_name or "Unknown artist",
                track=record.master_metadata_track_name or "Unknown track",
                album=record.master_metadata_album_album_name or "Unknown album",
                device=devices.get(record.platform) or devices.setdefault(
                    record.platform, device_family(record.platform)
                ),
                country=record.conn_country or UNKNOWN_COUNTRY,
                shuffle=bool(record.shuffle),
                offline=bool(record.offline),
            )
        )
    return plays


def read_records(path: Path) -> list[Record]:
    return RECORDS.decode(path.read_bytes())


def load_plays(root: Path = EXPORT_DIR, tz: tzinfo | None = None) -> list[Play]:
    files = find_history_files(root)
    if not files:
        raise NoExportError(root)
    return parse_plays((record for path in files for record in read_records(path)), tz)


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


@dataclass(frozen=True)
class Tops:
    total_minutes: int
    top_artists: list[tuple[str, int]]  # (artist, minutes)
    top_tracks: list[tuple[str, str, int]]  # (track, artist, minutes)
    last_play: datetime | None  # the newest play counted


def tops(plays: Iterable[Play], top_n: int = TOP_N) -> Tops:
    """Total minutes and the top artists and tracks by time played."""
    total = 0
    artist_ms: dict[str, int] = defaultdict(int)
    track_ms: dict[str, int] = defaultdict(int)
    track_name: dict[str, tuple[datetime, str, str]] = {}
    last_play: datetime | None = None
    for play in plays:
        total += play.ms_played
        artist_ms[play.artist] += play.ms_played
        track_ms[play.track_uri] += play.ms_played
        # A track URI can have more than one spelling; use the newest one.
        current = track_name.get(play.track_uri)
        if current is None or play.played_at > current[0]:
            track_name[play.track_uri] = (play.played_at, play.track, play.artist)
        if last_play is None or play.played_at > last_play:
            last_play = play.played_at

    top_artists = sorted(artist_ms.items(), key=lambda item: item[1], reverse=True)[:top_n]
    top_tracks = sorted(track_ms.items(), key=lambda item: item[1], reverse=True)[:top_n]
    return Tops(
        total_minutes=to_minutes(total),
        top_artists=[(artist, to_minutes(ms)) for artist, ms in top_artists],
        top_tracks=[
            (track_name[uri][1], track_name[uri][2], to_minutes(ms)) for uri, ms in top_tracks
        ],
        last_play=last_play,
    )


def wrapped_by_year(plays: Iterable[Play], top_n: int = TOP_N) -> dict[int, Wrapped]:
    """`wrapped` for every year, with one pass to split the plays by year."""
    by_year: dict[int, list[Play]] = defaultdict(list)
    for play in plays:
        by_year[play.played_at.year].append(play)
    return {year: wrapped(year_plays, year, top_n) for year, year_plays in by_year.items()}


def wrapped(plays: Iterable[Play], year: int | None, top_n: int = TOP_N) -> Wrapped:
    """What and how the user listened in one year (None = all time): tops, skips, devices."""
    selected = [play for play in plays if year is None or play.played_at.year == year]
    result = tops(selected, top_n)
    album_ms: dict[tuple[str, str], int] = defaultdict(int)
    device_ms: dict[str, int] = defaultdict(int)
    country_ms: dict[str, int] = defaultdict(int)
    skips = shuffle_ms = offline_ms = 0
    for play in selected:
        ms = play.ms_played
        album_ms[(play.album, play.artist)] += ms
        device_ms[play.device] += ms
        country_ms[play.country] += ms
        skips += ms < SKIP_MS
        shuffle_ms += ms if play.shuffle else 0
        offline_ms += ms if play.offline else 0
    albums = sorted(album_ms.items(), key=lambda item: item[1], reverse=True)[:top_n]
    return Wrapped(
        year=year,
        total_minutes=result.total_minutes,
        top_artists=result.top_artists,
        top_tracks=result.top_tracks,
        top_albums=[(album, artist, to_minutes(ms)) for (album, artist), ms in albums],
        plays=len(selected),
        skips=skips,
        shuffle_minutes=to_minutes(shuffle_ms),
        offline_minutes=to_minutes(offline_ms),
        devices=_by_minutes(device_ms),
        countries=_by_minutes(country_ms),
    )


def _by_minutes(ms_by_name: dict[str, int]) -> list[tuple[str, int]]:
    """(name, minutes), most first; names under half a minute are left out."""
    ranked = sorted(ms_by_name.items(), key=lambda item: item[1], reverse=True)
    return [(name, to_minutes(ms)) for name, ms in ranked if to_minutes(ms) > 0]


@dataclass(frozen=True)
class Listening:
    """When the user listens, in one year or (year None) over the whole export."""

    year: int | None
    total_minutes: int
    columns: list[tuple[str, int]]  # (label, minutes): the 12 months of the year, or every year
    first_day: date | None  # the first day of `daily`
    daily: list[int]  # minutes per day, from first_day to the last day with a play
    heatmap: list[list[int]]  # minutes, [weekday 0 = Monday][hour 0..23], local time
    active_days: int  # days with at least one play

    @property
    def busiest_hour(self) -> int | None:
        hours = [sum(day[hour] for day in self.heatmap) for hour in range(24)]
        return hours.index(max(hours)) if any(hours) else None

    @property
    def busiest_weekday(self) -> int | None:
        days = [sum(day) for day in self.heatmap]
        return days.index(max(days)) if any(days) else None


def listening(plays: Iterable[Play], year: int | None) -> Listening:
    """Minutes per month (or per year), per day and per weekday x hour, in one pass."""
    total = 0
    by_column: dict[int, int] = defaultdict(int)
    by_day: dict[date, int] = defaultdict(int)
    heat = [[0] * 24 for _ in range(7)]
    for play in plays:
        played_at = play.played_at
        if year is not None and played_at.year != year:
            continue
        ms = play.ms_played
        total += ms
        by_column[played_at.month if year is not None else played_at.year] += ms
        by_day[played_at.date()] += ms
        heat[played_at.weekday()][played_at.hour] += ms

    if year is not None:
        columns = [(calendar.month_abbr[month], to_minutes(by_column[month])) for month in range(1, 13)]
        first_day = date(year, 1, 1) if by_day else None
    else:
        columns = [(str(y), to_minutes(ms)) for y, ms in sorted(by_column.items())]
        first_day = min(by_day) if by_day else None
    daily: list[int] = []
    if first_day is not None:
        last_day = max(by_day)
        daily = [
            to_minutes(by_day.get(first_day + timedelta(days=offset), 0))
            for offset in range((last_day - first_day).days + 1)
        ]
    return Listening(
        year=year,
        total_minutes=to_minutes(total),
        columns=columns,
        first_day=first_day,
        daily=daily,
        heatmap=[[to_minutes(ms) for ms in day] for day in heat],
        active_days=sum(1 for ms in by_day.values() if ms > 0),
    )


@dataclass(frozen=True)
class Discovery:
    """New artists and streaks in one year or (year None) over the whole export.

    An artist is discovered on its first play of SKIP_MS or longer.
    """

    year: int | None
    new_artists: int
    columns: list[tuple[str, int]]  # new artists per month of the year, or per year
    top_new: list[tuple[str, date, int]]  # (artist, first heard, minutes in the period), most minutes first
    daily_streak: int  # the most days in a row with a music play
    daily_streak_start: date | None
    artist_streak: int  # the most plays in a row of one artist (plays under SKIP_MS are left out)
    artist_streak_artist: str | None
    artist_streak_start: date | None


@dataclass
class _Run:
    """The longest run found so far."""

    length: int = 0
    start: Any = None
    name: str | None = None

    def offer(self, length: int, start: Any, name: str | None = None) -> None:
        if length > self.length:
            self.length, self.start, self.name = length, start, name


def _longest_day_run(days: Iterable[date]) -> _Run:
    best = _Run()
    run_start, previous, length = None, None, 0
    for day in sorted(days):
        if previous is not None and day - previous == timedelta(days=1):
            length += 1
        else:
            run_start, length = day, 1
        best.offer(length, run_start)
        previous = day
    return best


def discovery_by_period(plays: Iterable[Play], top_n: int = TOP_N) -> dict[int | None, Discovery]:
    """`Discovery` for every year and for all time (key None), in one pass over the sorted plays."""
    first_heard: dict[str, datetime] = {}
    new_by_year: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))  # year -> month -> count
    new_ms: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))  # year -> new artist -> ms
    all_ms: dict[str, int] = defaultdict(int)
    days: dict[int, set[date]] = defaultdict(set)
    artist_runs: dict[int | None, _Run] = defaultdict(_Run)
    run_artist, run_length, run_start = None, 0, None

    def end_run() -> None:
        if run_artist is not None:
            artist_runs[run_start.year].offer(run_length, run_start, run_artist)
            artist_runs[None].offer(run_length, run_start, run_artist)

    for play in sorted(plays, key=lambda play: play.played_at):
        played_at, artist = play.played_at, play.artist
        if play.ms_played > 0:
            days[played_at.year].add(played_at.date())
        all_ms[artist] += play.ms_played
        if play.ms_played < SKIP_MS:
            continue
        if artist not in first_heard:
            first_heard[artist] = played_at
            new_by_year[played_at.year][played_at.month] += 1
        if first_heard[artist].year == played_at.year:
            new_ms[played_at.year][artist] += play.ms_played
        if artist == run_artist:
            run_length += 1
        else:
            end_run()
            run_artist, run_length, run_start = artist, 1, played_at.date()
    end_run()

    def top(ms_by_artist: dict[str, int]) -> list[tuple[str, date, int]]:
        ranked = sorted(ms_by_artist.items(), key=lambda item: item[1], reverse=True)[:top_n]
        return [(artist, first_heard[artist].date(), to_minutes(ms)) for artist, ms in ranked]

    def result(year: int | None, columns, top_new, day_run: _Run) -> Discovery:
        artist_run = artist_runs[year]
        return Discovery(
            year=year,
            new_artists=sum(count for _, count in columns),
            columns=columns,
            top_new=top_new,
            daily_streak=day_run.length,
            daily_streak_start=day_run.start,
            artist_streak=artist_run.length,
            artist_streak_artist=artist_run.name,
            artist_streak_start=artist_run.start,
        )

    results: dict[int | None, Discovery] = {}
    for year in sorted(days):
        months = new_by_year[year]
        columns = [(calendar.month_abbr[month], months[month]) for month in range(1, 13)]
        results[year] = result(year, columns, top(new_ms[year]), _longest_day_run(days[year]))
    heard = {artist: ms for artist, ms in all_ms.items() if artist in first_heard}
    columns = [(str(year), sum(new_by_year[year].values())) for year in sorted(days)]
    all_days = (day for year_days in days.values() for day in year_days)
    results[None] = result(None, columns, top(heard), _longest_day_run(all_days))
    return results
