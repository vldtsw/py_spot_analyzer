"""The screens of the app. Each `Tab` loads its data (may block, may raise) and builds a widget."""

import threading
from collections.abc import Callable
from datetime import datetime
from typing import Any

import urwid

from py_spot_analyzer.export import (
    Play,
    Tops,
    Wrapped,
    load_plays,
    minutes_per_year,
    tops,
    wrapped,
    wrapped_by_year,
    years,
)
from py_spot_analyzer.spotify import TIME_RANGES, TOP_LIMIT, Genres, Overview, SpotifyClient, Track
from py_spot_analyzer.ui.widgets import (
    Card,
    bar_row,
    card_grid,
    chip_bar,
    numbered_rows,
    ranked_rows,
    scrolling,
    stat_card,
)


def minutes_text(minutes: int) -> str:
    return f"{minutes:,} min ({minutes // 60:,} h)"


def track_text(track: Track) -> str:
    return f"{track.name} — {track.artists}"


class Tab:
    """One screen. `load` may block and may raise; the app caches its result."""

    title: str = ""

    def __init__(self) -> None:
        # Set by the App: picks a period as if the user chose it (used by clickable chips).
        self.pick_period: Callable[[str], None] = lambda choice: None

    def load(self) -> Any:
        raise NotImplementedError

    def view(self, data: Any) -> urwid.Widget:
        raise NotImplementedError

    def keypress(self, key: str) -> bool:
        """Handle a tab-specific key. Return True when the data must be loaded again."""
        return False

    def warm(self) -> None:
        """Load the data of the other periods into the tab's cache. Runs in a worker thread."""

    def hints(self) -> list[tuple[str, str]]:
        """(key, action) pairs for the footer."""
        return []

    def status(self) -> str:
        """The current period, for the header."""
        return ""

    def period_choices(self) -> list[tuple[str, str]]:
        """(id, label) of the periods the tab can show; empty when it has none."""
        return []

    def period_id(self) -> str:
        return ""

    def select_period(self, choice: str) -> bool:
        """Switch to a period. Return True when the data must be loaded again."""
        return False

    def period_bar(self) -> urwid.Widget:
        return chip_bar(self.period_choices(), self.period_id(), self.pick_period)


class ExportHistory:
    """The plays from the data export, read once and shared by the export tabs."""

    def __init__(self, loader=load_plays):
        self.loader = loader
        self._plays: list[Play] | None = None
        self._span: tuple[datetime, datetime] | None = None
        self._lock = threading.Lock()

    def preload(self) -> None:
        """Start reading the export in the background, so the export tabs open at once."""
        threading.Thread(target=self._try_load, daemon=True).start()

    def _try_load(self) -> None:
        try:
            self.plays()
        except Exception:  # noqa: BLE001 - the tab that asks for the plays shows the error
            pass

    def plays(self) -> list[Play]:
        with self._lock:  # a tab that opens during the preload waits for it
            if self._plays is None:
                plays = self.loader()
                if plays:
                    self._span = (
                        min(play.played_at for play in plays),
                        max(play.played_at for play in plays),
                    )
                self._plays = plays
            return self._plays

    def span(self) -> tuple[datetime, datetime] | None:
        """First and last play, once the export is loaded; never blocks."""
        return self._span


ALL_TIME: str = "a"  # the period key for "All time", read from the data export


class TopTab(Tab):
    """Top items for a period: `s`/`m`/`l` = 4 weeks / 6 months / 1 year from the Web API.

    A tab with a `history` also has `a` = All time, ranked by time played in the data export.
    """

    def __init__(self, client: SpotifyClient, history: ExportHistory | None = None):
        super().__init__()
        self.client = client
        self.history = history
        self.period = "m"
        self.cache: dict[str, Any] = {}  # period -> data; the data does not change while the app runs

    def periods(self) -> dict[str, str]:
        labels = {key: label for key, (_, label) in TIME_RANGES.items()}
        if self.history is not None:
            labels[ALL_TIME] = "All time"
        return labels

    def period_choices(self) -> list[tuple[str, str]]:
        return list(self.periods().items())

    def period_id(self) -> str:
        return self.period

    def select_period(self, choice: str) -> bool:
        if choice in self.periods() and choice != self.period:
            self.period = choice
            return True
        return False

    def keypress(self, key: str) -> bool:
        return self.select_period(key)

    def hints(self) -> list[tuple[str, str]]:
        return [("/".join(self.periods()), "period"), ("p", "pick")]

    def status(self) -> str:
        return self.periods()[self.period]

    def load(self) -> Any:
        return self.load_period(self.period)

    def load_period(self, period: str) -> Any:
        if period not in self.cache:
            if period == ALL_TIME:
                self.cache[period] = tops(self.history.plays(), TOP_LIMIT)
            else:
                self.cache[period] = self.load_api(TIME_RANGES[period][0])
        return self.cache[period]

    def warm(self) -> None:
        for period in self.periods():
            try:
                self.load_period(period)
            except Exception:  # noqa: BLE001 - the error shows when the user opens that period
                pass

    def load_api(self, time_range: str) -> Any:
        raise NotImplementedError

    def names(self, data: Any) -> list[str]:
        raise NotImplementedError

    def all_time_items(self, data: Tops) -> list[tuple[str, int]]:
        raise NotImplementedError

    def rows(self, data: Any) -> list[urwid.Widget]:
        """The lines under the period bar; empty when there is no data."""
        if self.period != ALL_TIME:
            return numbered_rows(self.names(data))
        items = self.all_time_items(data)
        if not items:
            return []
        note = f"From your data export, by time played, until {data.last_play:%d.%m.%Y}."
        return [urwid.Text(("dim", note)), urwid.Divider(), *ranked_rows(items)]

    def view(self, data: Any) -> urwid.Widget:
        rows = self.rows(data) or [urwid.Text(("dim", "No data for this period."))]
        return scrolling([self.period_bar(), urwid.Divider(), *rows])


class TopArtistsTab(TopTab):
    title = "Top artists"

    def load_api(self, time_range: str) -> list[str]:
        return self.client.top_artists(time_range)

    def names(self, data: list[str]) -> list[str]:
        return data

    def all_time_items(self, data: Tops) -> list[tuple[str, int]]:
        return data.top_artists


class TopTracksTab(TopTab):
    title = "Top tracks"

    def load_api(self, time_range: str) -> list[Track]:
        return self.client.top_tracks(time_range)

    def names(self, data: list[Track]) -> list[str]:
        return [track_text(track) for track in data]

    def all_time_items(self, data: Tops) -> list[tuple[str, int]]:
        return [(f"{track} — {artist}", minutes) for track, artist, minutes in data.top_tracks]


class GenresTab(TopTab):
    """Genres of the top 50 artists: how many of those artists have each genre."""

    title = "Genres"

    def load_api(self, time_range: str) -> Genres:
        return self.client.top_genres(time_range)

    def rows(self, data: Genres) -> list[urwid.Widget]:
        if not data.counts:
            return []
        note = f"From your top {data.artists} artists; {data.without_genre} of them have no genre."
        return [urwid.Text(("dim", note)), urwid.Divider(), *ranked_rows(data.counts, unit="artists")]


class OverviewTab(Tab):
    title = "Overview"

    def __init__(self, client: SpotifyClient):
        super().__init__()
        self.client = client

    def load(self) -> Overview:
        return self.client.get_overview()

    def view(self, data: Overview) -> urwid.Widget:
        cards = [
            stat_card(f"{data.liked_tracks:,}", "Liked tracks"),
            stat_card(f"{data.saved_albums:,}", "Saved albums"),
            stat_card(f"{data.followed_artists:,}", "Followed artists"),
            stat_card(f"{data.own_playlists:,}", "Own playlists"),
            stat_card(f"{data.followed_playlists:,}", "Followed playlists"),
        ]
        return scrolling(
            [
                urwid.Text([("dim", "Account  "), ("title", data.account_name)]),
                urwid.Divider(),
                card_grid(cards),
            ]
        )


class ListeningTimeTab(Tab):
    title = "Listening time"

    def __init__(self, history: ExportHistory):
        super().__init__()
        self.history = history

    def load(self) -> list[tuple[int, int]]:
        return minutes_per_year(self.history.plays())

    def status(self) -> str:
        return "All time"

    def view(self, data: list[tuple[int, int]]) -> urwid.Widget:
        total = sum(minutes for _, minutes in data)
        most = max((minutes for _, minutes in data), default=0)
        cards = [
            stat_card(f"{total:,}", "Minutes"),
            stat_card(f"{total // 60:,}", "Hours"),
            stat_card(f"{total / 1440:,.1f}", "Days"),
            stat_card(str(len(data)), "Years"),
        ]
        years_card = Card(
            urwid.Pile([bar_row(str(year), minutes, most, f"{minutes:,} min", label_width=6) for year, minutes in data]),
            "Minutes per year",
        )
        return scrolling([card_grid(cards, cell_width=17), urwid.Divider(), years_card])


class WrappedTab(Tab):
    title = "Wrapped"

    def __init__(self, history: ExportHistory):
        super().__init__()
        self.history = history
        self.years: list[int] = []  # newest first
        self.index = 0
        self.cache: dict[int, Wrapped] = {}  # year -> Wrapped

    def load(self) -> Wrapped:
        plays = self.history.plays()
        self.years = years(plays)
        if not self.years:
            raise ValueError("The export has no music plays.")
        year = self.years[self.index]
        if year not in self.cache:
            self.cache[year] = wrapped(plays, year)
        return self.cache[year]

    def warm(self) -> None:
        self.cache = {**wrapped_by_year(self.history.plays()), **self.cache}

    def period_choices(self) -> list[tuple[str, str]]:
        return [(str(year), str(year)) for year in reversed(self.years)]

    def period_id(self) -> str:
        return str(self.years[self.index]) if self.years else ""

    def select_period(self, choice: str) -> bool:
        ids = [str(year) for year in self.years]
        if choice in ids and ids.index(choice) != self.index:
            self.index = ids.index(choice)
            return True
        return False

    def keypress(self, key: str) -> bool:
        if key == "[" and self.index < len(self.years) - 1:
            self.index += 1  # older year
            return True
        if key == "]" and self.index > 0:
            self.index -= 1  # newer year
            return True
        return False

    def hints(self) -> list[tuple[str, str]]:
        return [("[ ]", "year"), ("p", "pick")]

    def status(self) -> str:
        return self.period_id()

    def view(self, data: Wrapped) -> urwid.Widget:
        cards = [
            stat_card(f"{data.total_minutes:,}", "Minutes"),
            stat_card(f"{data.total_minutes // 60:,}", "Hours"),
            stat_card(data.top_artists[0][0] if data.top_artists else "—", "Top artist"),
        ]
        tracks = [(f"{track} — {artist}", minutes) for track, artist, minutes in data.top_tracks]
        return scrolling(
            [
                self.period_bar(),
                urwid.Divider(),
                card_grid(cards, cell_width=23),
                urwid.Divider(),
                Card(urwid.Pile(ranked_rows(data.top_artists)), "Top artists"),
                Card(urwid.Pile(ranked_rows(tracks)), "Top tracks"),
            ]
        )
