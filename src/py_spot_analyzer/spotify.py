import os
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
    "user-read-recently-played",  # recently played
)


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
