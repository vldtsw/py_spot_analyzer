"""The console UI (urwid): `build_app` wires the tabs into the app frame."""

from py_spot_analyzer.spotify import SpotifyClient
from py_spot_analyzer.ui.app import App
from py_spot_analyzer.ui.tabs import (
    ExportHistory,
    GenresTab,
    ListeningTimeTab,
    OverviewTab,
    TopArtistsTab,
    TopTracksTab,
    WrappedTab,
)

__all__ = ["App", "ExportHistory", "build_app"]


def build_app(client: SpotifyClient, history: ExportHistory | None = None) -> App:
    history = history or ExportHistory()
    return App(
        [
            OverviewTab(client),
            TopArtistsTab(client, history),
            TopTracksTab(client, history),
            GenresTab(client),
            ListeningTimeTab(history),
            WrappedTab(history),
        ],
        history,
    )
