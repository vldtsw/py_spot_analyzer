"""The screens of the app. Each `Tab` loads its data (may block, may raise) and builds a widget."""

import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import urwid

from py_spot_analyzer.export import (
    SKIP_MS,
    UNKNOWN_COUNTRY,
    Discovery,
    Listening,
    Play,
    Tops,
    Wrapped,
    discovery_by_period,
    listening,
    load_plays,
    tops,
    wrapped,
    wrapped_by_year,
)
from py_spot_analyzer.spotify import TIME_RANGES, TOP_LIMIT, Genres, Overview, SpotifyClient, Track
from py_spot_analyzer.ui.widgets import (
    WEEKDAYS,
    Card,
    Sparkline,
    card_grid,
    chip_bar,
    column_chart,
    drop_down,
    heatmap,
    numbered_rows,
    percent,
    ranked_rows,
    scrolling,
    share_table,
    sortable_table,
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

    def warm(self) -> None:
        """Load the data of the other periods into the tab's cache. Runs in a worker thread."""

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
        self._years: list[int] = []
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
                    self._years = sorted({play.played_at.year for play in plays})
                self._plays = plays
            return self._plays

    def span(self) -> tuple[datetime, datetime] | None:
        """First and last play, once the export is loaded; never blocks."""
        return self._span

    def years(self) -> list[int]:
        """Years with plays, oldest first, once the export is loaded; never blocks."""
        return self._years


ALL: str = "all"  # the export period id for "All time"


class ExportPeriod:
    """The period of all export tabs: a year or All time. Starts on the newest year; shared by the tabs."""

    def __init__(self, history: ExportHistory):
        self.history = history
        self.selected: str | None = None

    def choices(self) -> list[tuple[str, str]]:
        """All time first, then the years from old to new, so `←` goes back in time."""
        return [(ALL, "All time"), *[(str(year), str(year)) for year in self.history.years()]]

    def current(self) -> str:
        if self.selected is not None:
            return self.selected
        years = self.history.years()
        return str(years[-1]) if years else ALL

    def year(self) -> int | None:
        current = self.current()
        return None if current == ALL else int(current)

    def label(self) -> str:
        return dict(self.choices()).get(self.current(), "")

    def select(self, choice: str) -> bool:
        if choice in dict(self.choices()) and choice != self.current():
            self.selected = choice
            return True
        return False


class ExportTab(Tab):
    """A tab that shows the shared export period, chosen with a DropDown or `←`/`→`."""

    def __init__(self, history: ExportHistory, period: ExportPeriod):
        super().__init__()
        self.history = history
        self.period = period
        self.cache: dict[str, Any] = {}  # period id -> data

    def period_choices(self) -> list[tuple[str, str]]:
        return self.period.choices()

    def period_id(self) -> str:
        return self.period.current()

    def select_period(self, choice: str) -> bool:
        return self.period.select(choice)

    def status(self) -> str:
        return self.period.label()

    def period_bar(self) -> urwid.Widget:
        choices = self.period_choices()
        width = max(len(label) for _, label in choices) + 4
        return urwid.Columns(
            [
                (urwid.PACK, urwid.Text(("dim", "Period "))),
                (width, drop_down(choices, self.period_id(), self.pick_period)),
                urwid.Text(("dim", "   ← → or click"), wrap="clip"),
            ]
        )

    def load(self) -> Any:
        self.history.plays()  # the years must be known before the period
        return self.load_period(self.period.current())

    def load_period(self, period_id: str) -> Any:
        if period_id not in self.cache:
            year = None if period_id == ALL else int(period_id)
            self.cache[period_id] = self.compute(self.history.plays(), year)
        return self.cache[period_id]

    def compute(self, plays: list[Play], year: int | None) -> Any:
        raise NotImplementedError

    def warm(self) -> None:
        self.history.plays()
        for period_id, _ in reversed(self.period.choices()):  # newest first
            self.load_period(period_id)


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


def hour_text(hour: int | None) -> str:
    return "—" if hour is None else f"{hour:02d}:00–{(hour + 1) % 24:02d}:00"


class ListeningTimeTab(ExportTab):
    """When you listen: minutes per month (a year) or per year (all time), every day, weekday x hour."""

    title = "Listening time"

    def compute(self, plays: list[Play], year: int | None) -> Listening:
        return listening(plays, year)

    def view(self, data: Listening) -> urwid.Widget:
        days = len(data.daily)
        per_day = data.total_minutes // data.active_days if data.active_days else 0
        cards = [
            stat_card(f"{data.total_minutes:,}", "Minutes"),
            stat_card(f"{data.total_minutes // 60:,}", "Hours"),
            stat_card(f"{data.active_days:,} of {days:,}", "Music days"),
            stat_card(f"{per_day:,} min", "Per music day"),
        ]
        weekday = data.busiest_weekday
        busiest = urwid.Text(
            [
                ("dim", "Busiest hour "),
                ("title", hour_text(data.busiest_hour)),
                ("dim", "   ·   busiest day "),
                ("title", "—" if weekday is None else WEEKDAYS[weekday]),
            ]
        )
        widgets: list[urwid.Widget] = [self.period_bar(), urwid.Divider(), card_grid(cards, cell_width=17)]
        if data.total_minutes:
            columns_title = "Minutes per month" if data.year is not None else "Minutes per year"
            last_day = data.first_day + timedelta(days=days - 1)
            span = f"{data.first_day:%d.%m.%Y} – {last_day:%d.%m.%Y}"
            widgets += [
                Card(column_chart(data.columns), columns_title),
                Card(urwid.Pile([Sparkline(data.daily), urwid.Text(("dim", span), align="right")]), "Every day"),
                Card(urwid.Pile([heatmap(data.heatmap), urwid.Divider(), busiest]), "When you listen"),
            ]
        else:
            widgets += [urwid.Divider(), urwid.Text(("dim", "No plays in this period."))]
        return scrolling(widgets)


class WrappedTab(ExportTab):
    title = "Wrapped"

    def __init__(self, history: ExportHistory, period: ExportPeriod):
        super().__init__(history, period)
        self._discoveries: dict[int | None, Discovery] | None = None
        self._discovery_lock = threading.Lock()  # the load and the warm-up threads both ask

    def discoveries(self, plays: list[Play]) -> dict[int | None, Discovery]:
        """New artists and streaks of every period: they need all the plays in order, so all at once."""
        with self._discovery_lock:
            if self._discoveries is None:
                self._discoveries = discovery_by_period(plays)
            return self._discoveries

    def compute(self, plays: list[Play], year: int | None) -> tuple[Wrapped, Discovery | None]:
        return wrapped(plays, year), self.discoveries(plays).get(year)

    def warm(self) -> None:
        plays = self.history.plays()
        found = self.discoveries(plays)
        for year, result in wrapped_by_year(plays).items():  # one pass for all the years
            self.cache.setdefault(str(year), (result, found.get(year)))
        self.load_period(ALL)

    def view(self, data: tuple[Wrapped, Discovery | None]) -> urwid.Widget:
        data, found = data
        widgets: list[urwid.Widget] = [self.period_bar(), urwid.Divider()]
        if not data.plays:
            return scrolling(widgets + [urwid.Text(("dim", "No plays in this period."))])
        cards = [
            stat_card(f"{data.total_minutes:,}", "Minutes"),
            stat_card(f"{data.plays:,}", "Plays"),
            stat_card(percent(data.skip_share), "Skipped"),
            stat_card(percent(data.share(data.shuffle_minutes)), "Shuffle"),
            stat_card(percent(data.share(data.offline_minutes)), "Offline"),
        ]
        tracks = [(f"{track} — {artist}", minutes) for track, artist, minutes in data.top_tracks]
        albums = [(f"{album} — {artist}", minutes) for album, artist, minutes in data.top_albums]
        countries = [(country_name(code), minutes) for code, minutes in data.countries]
        widgets += [
            card_grid(cards, cell_width=13),
            urwid.Text(("dim", f"Skipped: plays under {SKIP_MS // 1000} s. Shuffle, offline: share of the minutes.")),
            Card(urwid.Pile(ranked_rows(data.top_artists)), "Top artists"),
            Card(urwid.Pile(ranked_rows(tracks)), "Top tracks"),
            Card(urwid.Pile(ranked_rows(albums)), "Top albums"),
            *(self.discovery_widgets(found) if found else []),
            Card(share_table("Device", data.devices, data.total_minutes), "Devices"),
            Card(share_table("Country", countries, data.total_minutes), "Countries"),
        ]
        return scrolling(widgets)


    def discovery_widgets(self, found: Discovery) -> list[urwid.Widget]:
        cards = [
            stat_card(f"{found.new_artists:,}", "New artists"),
            stat_card(f"{found.daily_streak:,} days", "Daily streak"),
            stat_card(f"{found.artist_streak:,} plays", "Artist streak"),
        ]
        notes = []
        if found.daily_streak_start:
            last = found.daily_streak_start + timedelta(days=found.daily_streak - 1)
            notes.append(f"Daily streak: music every day, {found.daily_streak_start:%d.%m.%Y} – {last:%d.%m.%Y}.")
        if found.artist_streak_artist:
            notes.append(
                f"Artist streak: {found.artist_streak_artist}, {found.artist_streak} plays in a row"
                f" from {found.artist_streak_start:%d.%m.%Y}."
            )
        span = self.history.span()
        if span and found.year == span[0].year:
            notes.append(f"Your export starts on {span[0]:%d.%m.%Y}, so every artist of {found.year} is new.")
        rows = [
            [(artist, artist.casefold()), (f"{first:%d.%m.%Y}", first), (f"{minutes:,}", minutes)]
            for artist, first, minutes in found.top_new
        ]
        chart_title = "New artists per year" if found.year is None else "New artists per month"
        table_title = "Most played artists" if found.year is None else "Most played new artists"
        widgets: list[urwid.Widget] = [
            urwid.Divider(),
            urwid.Text(("title", " Discovery")),
            urwid.Text(
                ("dim", f" New artist: first play of {SKIP_MS // 1000} s or more. Artist streak: shorter plays left out.")
            ),
            card_grid(cards, cell_width=17),
            *[urwid.Text(("dim", note)) for note in notes],
            Card(column_chart(found.columns, height=6), chart_title),
        ]
        if rows:
            table = sortable_table([("Artist", False), ("First heard", False), ("Minutes", True)], rows, sort_by=2)
            hint = urwid.Text(("dim", "Click a column name to sort."))
            widgets.append(Card(urwid.Pile([table, urwid.Divider(), hint]), table_title))
        return widgets


def country_name(code: str) -> str:
    return "Unknown" if code == UNKNOWN_COUNTRY else code
