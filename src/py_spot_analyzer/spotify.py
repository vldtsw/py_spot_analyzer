import os
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, tzinfo

import spotipy
from dotenv import load_dotenv
from spotipy import SpotifyOAuth

# All scopes v1.0 needs, requested at once so the user logs in only once.
SCOPES: tuple[str, ...] = (
    "user-library-read",  # saved tracks, saved albums
    "user-follow-read",  # followed artists
    "playlist-read-private",  # private playlists in /me/playlists
    "playlist-read-collaborative",  # collaborative playlists in /me/playlists
    "user-top-read",  # top artists / tracks
    "user-read-recently-played",  # recently played
)


# Key -> (Spotify time_range, label). Spotify documents long_term as "about 1 year".
TIME_RANGES: dict[str, tuple[str, str]] = {
    "s": ("short_term", "4 weeks"),
    "m": ("medium_term", "6 months"),
    "l": ("long_term", "1 year"),
}
TOP_LIMIT: int = 50  # the API maximum for top items and recently played


@dataclass(frozen=True)
class Overview:
    account_name: str
    liked_tracks: int
    saved_albums: int
    followed_artists: int
    own_playlists: int
    followed_playlists: int


def count_playlists(playlists: Iterable[dict], user_id: str) -> tuple[int, int]:
    """Split playlists into (owned by the user, followed from other owners)."""
    own = followed = 0
    for playlist in playlists:
        if playlist["owner"]["id"] == user_id:
            own += 1
        else:
            followed += 1
    return own, followed


@dataclass(frozen=True)
class Track:
    name: str
    artists: str  # "Artist One, Artist Two"


@dataclass(frozen=True)
class RecentPlay:
    played_at: datetime  # local time
    track: Track


def parse_track(track: dict) -> Track:
    return Track(name=track["name"], artists=", ".join(a["name"] for a in track["artists"]))


def parse_recent(items: Iterable[dict], tz: tzinfo | None = None) -> list[RecentPlay]:
    """Recently played items, newest first; `played_at` (UTC) converted to `tz` (default: local)."""
    plays = [
        RecentPlay(
            played_at=datetime.fromisoformat(item["played_at"]).astimezone(tz),
            track=parse_track(item["track"]),
        )
        for item in items
    ]
    return sorted(plays, key=lambda play: play.played_at, reverse=True)


class SpotifyClient:
    def __init__(self, sp: spotipy.Spotify | None = None):
        if sp is None:
            load_dotenv()
            sp = spotipy.Spotify(
                auth_manager=SpotifyOAuth(
                    client_id=os.getenv("SPOTIPY_CLIENT_ID"),
                    client_secret=os.getenv("SPOTIPY_CLIENT_SECRET"),
                    redirect_uri=os.getenv("SPOTIPY_REDIRECT_URI"),
                    scope=" ".join(SCOPES),
                )
            )
        self.sp: spotipy.Spotify = sp

    def login(self) -> None:
        """Get a valid token now; opens the browser login if the cached one is missing or has other scopes."""
        self.sp.current_user()

    def _all_items(self, page: dict) -> Iterable[dict]:
        """Yield the items of a paged response and of all its next pages."""
        while page:
            yield from page["items"]
            page = self.sp.next(page) if page.get("next") else None

    def get_overview(self) -> Overview:
        user: dict = self.sp.current_user()
        own, followed = count_playlists(
            self._all_items(self.sp.current_user_playlists(limit=50)), user["id"]
        )
        return Overview(
            account_name=user["display_name"] or user["id"],
            liked_tracks=self.sp.current_user_saved_tracks(limit=1)["total"],
            saved_albums=self.sp.current_user_saved_albums(limit=1)["total"],
            followed_artists=self.sp.current_user_followed_artists(limit=1)["artists"]["total"],
            own_playlists=own,
            followed_playlists=followed,
        )

    def top_artists(self, time_range: str) -> list[str]:
        page = self.sp.current_user_top_artists(limit=TOP_LIMIT, time_range=time_range)
        return [artist["name"] for artist in page["items"]]

    def top_tracks(self, time_range: str) -> list[Track]:
        page = self.sp.current_user_top_tracks(limit=TOP_LIMIT, time_range=time_range)
        return [parse_track(track) for track in page["items"]]

    def recently_played(self) -> list[RecentPlay]:
        return parse_recent(self.sp.current_user_recently_played(limit=TOP_LIMIT)["items"])
