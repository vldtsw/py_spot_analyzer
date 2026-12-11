"""Demo mode: a fake account and a fake data export, so the app runs without a login or real data.

Everything is generated from a fixed seed: the same names and numbers on every run.
The artist, album and track names are random word pairs, not real ones.
"""

import random
from datetime import date, datetime, timedelta

from py_spot_analyzer.export import Play, device_family

SEED: int = 1101
FIRST_DAY: date = date(2022, 3, 14)
LAST_DAY: date = date(2025, 11, 30)
ARTIST_COUNT: int = 90

FIRST_WORDS = (
    "Amber Basalt Cedar Cinder Cobalt Copper Coral Crimson Dusk Ember Fable Fennel Gossamer Granite "
    "Harbor Hollow Indigo Ivory Juniper Lantern Lilac Lumen Marble Meadow Mica Moss Neon Nimbus Onyx "
    "Opal Paper Pewter Quartz Rust Saffron Silt Slate Sorrel Static Tidal Umber Velvet Willow Zephyr"
).split()
SECOND_WORDS = (
    "Antlers Arcade Atlas Bloom Choir Circuit Comet Current Drift Echoes Ferns Fields Foxes Garden "
    "Harvest Kites Lanterns Lynx Meridian Mirrors Motel Orchard Parade Pilots Radio Rivers Satellites "
    "Signal Static Swallows Tapes Tides Towers Valley Voyage Wolves"
).split()
GENRES = (
    "ambient,dream pop,downtempo,electronica,folk,house,indie rock,jazz,lo-fi,minimal techno,"
    "post-rock,shoegaze,synthwave,techno,trip hop"
).split(",")
DEVICES = (("Android OS 14 API 34 (Demo, Phone)", 70), ("Linux [x86-64 0]", 20),
           ("Windows 10 (10.0.19045; x64)", 6), ("web_player linux;firefox;desktop", 4))


def _name(rng: random.Random, used: set[str]) -> str:
    while True:
        name = f"{rng.choice(FIRST_WORDS)} {rng.choice(SECOND_WORDS)}"
        if name not in used:
            used.add(name)
            return name


class _Catalog:
    """Invented artists with genres, albums and tracks; later artists appear later (for Discovery)."""

    def __init__(self, rng: random.Random):
        used: set[str] = set()
        days = (LAST_DAY - FIRST_DAY).days
        self.artists: list[dict] = []
        for index in range(ARTIST_COUNT):
            albums = [_name(rng, used) for _ in range(rng.randint(1, 3))]
            tracks = [(_name(rng, used), rng.choice(albums), rng.randint(150, 330)) for _ in range(rng.randint(4, 12))]
            debut = 0 if index < 25 else rng.randint(0, days - 30)
            self.artists.append(
                {
                    "name": _name(rng, used),
                    "genres": rng.sample(GENRES, rng.randint(0, 3)),
                    "tracks": tracks,
                    "debut": FIRST_DAY + timedelta(days=debut),
                    "weight": 1 / (index + 3) ** 0.9 + rng.random() * 0.02,
                }
            )


def demo_plays(seed: int = SEED) -> list[Play]:
    """About 50,000 plays from FIRST_DAY to LAST_DAY, in naive local time like the real export."""
    rng = random.Random(seed)
    catalog = _Catalog(rng)
    devices, device_weights = zip(*DEVICES, strict=True)
    plays: list[Play] = []
    day = FIRST_DAY
    while day <= LAST_DAY:
        known = [artist for artist in catalog.artists if artist["debut"] <= day]
        weights = [artist["weight"] * (3 if (day - artist["debut"]).days < 60 else 1) for artist in known]
        country = "PL" if day.month == 8 and day.day < 12 else "UA"
        busy = 1.4 if day.weekday() >= 5 else 1.0
        if rng.random() < 0.04:  # a few quiet days without music
            day += timedelta(days=1)
            continue
        session, left = None, 0  # sometimes a whole album of one artist in a row
        for _ in range(int(rng.gauss(34, 10) * busy * (1.25 if day.month in (11, 12, 1) else 1))):
            hour = int(rng.gauss(19 if day.weekday() < 5 else 15, 4)) % 24
            if 1 <= hour < 7 and rng.random() < 0.8:
                hour += 12
            if left == 0 and rng.random() < 0.04:
                session, left = rng.choices(known, weights)[0], rng.randint(6, 30)
            artist = session if left > 0 else rng.choices(known, weights)[0]
            left = max(0, left - 1)
            track, album, seconds = rng.choice(artist["tracks"])
            skipped = rng.random() < 0.28
            ms = rng.randint(2_000, 29_000) if skipped else int(seconds * 1000 * rng.uniform(0.85, 1))
            plays.append(
                Play(
                    played_at=datetime(day.year, day.month, day.day, hour, rng.randint(0, 59), rng.randint(0, 59)),
                    ms_played=ms,
                    track_uri=f"spotify:track:demo-{artist['name']}-{track}".replace(" ", "-"),
                    artist=artist["name"],
                    track=track,
                    album=album,
                    device=device_family(rng.choices(devices, device_weights)[0]),
                    country=country,
                    shuffle=rng.random() < 0.6,
                    offline=rng.random() < 0.05,
                )
            )
        day += timedelta(days=1)
    return plays


class DemoSpotify:
    """Stands in for spotipy.Spotify with the same invented artists as the demo export."""

    RANGES = {"short_term": 8, "medium_term": 3, "long_term": 0}  # skip the top artists for shorter periods

    def __init__(self, seed: int = SEED):
        self.catalog = _Catalog(random.Random(seed))

    def current_user(self) -> dict:
        return {"id": "demo", "display_name": "Demo listener"}

    def current_user_saved_tracks(self, limit: int = 20) -> dict:
        return {"items": [], "total": 1284}

    def current_user_saved_albums(self, limit: int = 20) -> dict:
        return {"items": [], "total": 57}

    def current_user_followed_artists(self, limit: int = 20) -> dict:
        return {"artists": {"items": [], "total": 63}}

    def current_user_playlists(self, limit: int = 50) -> dict:
        own = [{"name": f"Mix {n}", "owner": {"id": "demo"}} for n in range(14)]
        followed = [{"name": f"Radio {n}", "owner": {"id": "spotify"}} for n in range(9)]
        return {"items": own + followed, "total": len(own) + len(followed), "next": None}

    def next(self, page: dict) -> dict | None:
        return None

    def _artists(self, time_range: str, limit: int) -> list[dict]:
        start = self.RANGES.get(time_range, 0)
        return self.catalog.artists[start:start + limit]

    def current_user_top_artists(self, limit: int = 20, offset: int = 0, time_range: str = "medium_term") -> dict:
        return {"items": [{"name": a["name"], "genres": a["genres"]} for a in self._artists(time_range, limit)]}

    def current_user_top_tracks(self, limit: int = 20, offset: int = 0, time_range: str = "medium_term") -> dict:
        tracks = [
            {"name": track, "artists": [{"name": artist["name"]}]}
            for artist in self._artists(time_range, limit)
            for track, _, _ in artist["tracks"][:2]
        ]
        return {"items": tracks[:limit]}
