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
        self._playlist_pages = iter(fixture["playlists_pages"])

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


@pytest.fixture
def overview_sp() -> FakeSpotify:
    return FakeSpotify(load_fixture("overview.json"))
