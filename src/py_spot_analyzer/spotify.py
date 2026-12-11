import os
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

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
)


# Key -> (Spotify time_range, label). Spotify documents long_term as "about 1 year".
TIME_RANGES: dict[str, tuple[str, str]] = {
    "s": ("short_term", "4 weeks"),
    "m": ("medium_term", "6 months"),
    "l": ("long_term", "1 year"),
}
TOP_LIMIT: int = 50  # the API maximum for top items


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
class Genres:
    counts: list[tuple[str, int]]  # (genre, number of artists with it), most first
    artists: int
    without_genre: int  # Spotify marks artist genres as deprecated; many are empty


def count_genres(artists: Iterable[dict]) -> Genres:
    """Count how many of the given artists have each genre."""
    counter: Counter[str] = Counter()
    total = without = 0
    for artist in artists:
        total += 1
        genres = set(artist.get("genres") or [])
        if not genres:
            without += 1
        counter.update(genres)
    counts = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    return Genres(counts=counts, artists=total, without_genre=without)


@dataclass(frozen=True)
class Track:
    name: str
    artists: str  # "Artist One, Artist Two"


def parse_track(track: dict) -> Track:
    return Track(name=track["name"], artists=", ".join(a["name"] for a in track["artists"]))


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
        self._top_artist_pages: dict[str, dict] = {}  # time_range -> page; Top artists and Genres share it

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

    def _top_artists_page(self, time_range: str) -> dict:
        if time_range not in self._top_artist_pages:
            self._top_artist_pages[time_range] = self.sp.current_user_top_artists(
                limit=TOP_LIMIT, time_range=time_range
            )
        return self._top_artist_pages[time_range]

    def top_artists(self, time_range: str) -> list[str]:
        return [artist["name"] for artist in self._top_artists_page(time_range)["items"]]

    def top_genres(self, time_range: str) -> Genres:
        return count_genres(self._top_artists_page(time_range)["items"])

    def top_tracks(self, time_range: str) -> list[Track]:
        page = self.sp.current_user_top_tracks(limit=TOP_LIMIT, time_range=time_range)
        return [parse_track(track) for track in page["items"]]
