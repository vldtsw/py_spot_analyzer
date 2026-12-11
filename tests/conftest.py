import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


class FakeSpotify:
    """Stands in for spotipy.Spotify; returns fake responses from tests/fixtures."""

    def __init__(self, fixture: dict):
        self.fixture = fixture
        self._playlist_pages = iter(fixture.get("playlists_pages", []))
        self.calls: list[tuple[str, dict]] = []

    def current_user(self) -> dict:
        return self.fixture["current_user"]

    def current_user_saved_tracks(self, limit: int = 20) -> dict:
        return self.fixture["saved_tracks"]

    def current_user_saved_albums(self, limit: int = 20) -> dict:
        return self.fixture["saved_albums"]

    def current_user_followed_artists(self, limit: int = 20) -> dict:
        return self.fixture["followed_artists"]

    def current_user_playlists(self, limit: int = 50) -> dict:
        return next(self._playlist_pages)

    def next(self, page: dict) -> dict:
        return next(self._playlist_pages)

    def current_user_top_artists(self, limit: int = 20, offset: int = 0, time_range: str = "medium_term") -> dict:
        self.calls.append(("top_artists", {"limit": limit, "time_range": time_range}))
        return self.fixture["top_artists"][time_range]

    def current_user_top_tracks(self, limit: int = 20, offset: int = 0, time_range: str = "medium_term") -> dict:
        self.calls.append(("top_tracks", {"limit": limit, "time_range": time_range}))
        return self.fixture["top_tracks"][time_range]

    def current_user_recently_played(self, limit: int = 50, after=None, before=None) -> dict:
        self.calls.append(("recently_played", {"limit": limit}))
        return self.fixture["recently_played"]


@pytest.fixture
def overview_sp() -> FakeSpotify:
    return FakeSpotify(load_fixture("overview.json"))


@pytest.fixture
def top_sp() -> FakeSpotify:
    return FakeSpotify(load_fixture("top_and_recent.json"))
