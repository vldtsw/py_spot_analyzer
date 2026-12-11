from typing import Any

import urwid

from py_spot_analyzer.export import Play, Wrapped, load_plays, minutes_per_year, wrapped, years
from py_spot_analyzer.spotify import TIME_RANGES, RecentPlay, SpotifyClient, Track

PALETTE: list[tuple[str, str, str]] = [
    ("header", "white,bold", "dark blue"),
    ("tab", "light gray", "dark blue"),
    ("tab_active", "black,bold", "light gray"),
    ("body", "black", "light gray"),
    ("footer", "white", "dark blue"),
    ("error", "dark red,bold", "light gray"),
]

PADDING: int = 2
BAR_WIDTH: int = 30


def rows_view(rows: list[tuple[str, str]]) -> urwid.Widget:
    """A two-column label/value list."""
    width = max(len(label) for label, _ in rows) + 4
    return urwid.ListBox(
        urwid.SimpleListWalker(
            [
                urwid.Columns([(width, urwid.Text(label)), urwid.Text(value)])
                for label, value in rows
            ]
        )
    )


def message_view(markup: Any) -> urwid.Widget:
    return urwid.Filler(urwid.Text(markup), valign="top")


def minutes_text(minutes: int) -> str:
    return f"{minutes:,} min ({minutes // 60:,} h)"


def ranked_rows(items: list[tuple[str, int]]) -> list[urwid.Widget]:
    """Numbered "name ... N min" lines."""
    return [
        urwid.Columns(
            [
                (4, urwid.Text(f"{rank:>2}.")),
                urwid.Text(name, wrap="ellipsis"),
                (12, urwid.Text(f"{minutes:,} min", align="right")),
            ],
            dividechars=1,
        )
        for rank, (name, minutes) in enumerate(items, 1)
    ]


class Tab:
    """One screen of the app. `load` may block and may raise; its result is cached."""

    title: str = ""

    def load(self) -> Any:
        raise NotImplementedError

    def view(self, data: Any) -> urwid.Widget:
        raise NotImplementedError

    def keypress(self, key: str) -> bool:
        """Handle a tab-specific key. Return True when the data must be loaded again."""
        return False


def numbered_rows(names: list[str]) -> list[urwid.Widget]:
    return [
        urwid.Columns([(4, urwid.Text(f"{rank:>2}.")), urwid.Text(name, wrap="ellipsis")], dividechars=1)
        for rank, name in enumerate(names, 1)
    ]


def track_text(track: Track) -> str:
    return f"{track.name} — {track.artists}"


class TopTab(Tab):
    """Top items for a period; `s`/`m`/`l` switch between 4 weeks, 6 months and 1 year."""

    def __init__(self, client: SpotifyClient):
        self.client = client
        self.period = "m"

    def time_range(self) -> str:
        return TIME_RANGES[self.period][0]

    def keypress(self, key: str) -> bool:
        if key in TIME_RANGES and key != self.period:
            self.period = key
            return True
        return False

    def names(self, data: Any) -> list[str]:
        raise NotImplementedError

    def view(self, data: Any) -> urwid.Widget:
        periods: list = []
        for key, (_, label) in TIME_RANGES.items():
            periods += [("tab_active" if key == self.period else "body", f" {label} "), " "]
        names = self.names(data)
        rows = numbered_rows(names) if names else [urwid.Text("No data for this period.")]
        header = urwid.Text([*periods, "  s/m/l: period"])
        return urwid.ListBox(urwid.SimpleListWalker([header, urwid.Divider(), *rows]))


class TopArtistsTab(TopTab):
    title = "Top artists"

    def load(self) -> list[str]:
        return self.client.top_artists(self.time_range())

    def names(self, data: list[str]) -> list[str]:
        return data


class TopTracksTab(TopTab):
    title = "Top tracks"

    def load(self) -> list[Track]:
        return self.client.top_tracks(self.time_range())

    def names(self, data: list[Track]) -> list[str]:
        return [track_text(track) for track in data]


class RecentlyPlayedTab(Tab):
    title = "Recently played"

    def __init__(self, client: SpotifyClient):
        self.client = client

    def load(self) -> list[RecentPlay]:
        return self.client.recently_played()

    def view(self, data: list[RecentPlay]) -> urwid.Widget:
        if not data:
            return message_view("No recent plays.")
        return urwid.ListBox(
            urwid.SimpleListWalker(
                [
                    urwid.Columns(
                        [
                            (11, urwid.Text(play.played_at.strftime("%d.%m %H:%M"))),
                            urwid.Text(track_text(play.track), wrap="ellipsis"),
                        ],
                        dividechars=1,
                    )
                    for play in data
                ]
            )
        )


class OverviewTab(Tab):
    title = "Overview"

    def __init__(self, client: SpotifyClient):
        self.client = client

    def load(self):
        return self.client.get_overview()

    def view(self, data) -> urwid.Widget:
        return rows_view(
            [
                ("Account name:", data.account_name),
                ("Liked tracks:", str(data.liked_tracks)),
                ("Saved albums:", str(data.saved_albums)),
                ("Followed artists:", str(data.followed_artists)),
                ("Playlists:", f"{data.own_playlists} own · {data.followed_playlists} followed"),
            ]
        )


class ExportHistory:
    """The plays from the data export, read once and shared by the export tabs."""

    def __init__(self, loader=load_plays):
        self.loader = loader
        self._plays: list[Play] | None = None

    def plays(self) -> list[Play]:
        if self._plays is None:
            self._plays = self.loader()
        return self._plays


class ListeningTimeTab(Tab):
    title = "Listening time"

    def __init__(self, history: ExportHistory):
        self.history = history

    def load(self) -> list[tuple[int, int]]:
        return minutes_per_year(self.history.plays())

    def view(self, data: list[tuple[int, int]]) -> urwid.Widget:
        most = max((minutes for _, minutes in data), default=0) or 1
        rows = [
            (str(year), f"{minutes_text(minutes):<24} {'█' * round(BAR_WIDTH * minutes / most)}")
            for year, minutes in data
        ]
        rows += [("", ""), ("Total:", minutes_text(sum(minutes for _, minutes in data)))]
        return rows_view(rows)


class WrappedTab(Tab):
    title = "Wrapped"

    def __init__(self, history: ExportHistory):
        self.history = history
        self.years: list[int] = []  # newest first
        self.index = 0

    def load(self) -> Wrapped:
        plays = self.history.plays()
        self.years = years(plays)
        if not self.years:
            raise ValueError("The export has no music plays.")
        return wrapped(plays, self.years[self.index])

    def keypress(self, key: str) -> bool:
        if key == "[" and self.index < len(self.years) - 1:
            self.index += 1  # older year
            return True
        if key == "]" and self.index > 0:
            self.index -= 1  # newer year
            return True
        return False

    def view(self, data: Wrapped) -> urwid.Widget:
        widgets: list[urwid.Widget] = [
            urwid.Text(
                [("tab_active", f" {data.year} "), f"   [/]: year ({self.years[-1]}–{self.years[0]})"]
            ),
            urwid.Text(f"Total: {minutes_text(data.total_minutes)}"),
            urwid.Divider(),
            urwid.Text(("tab_active", " Top artists ")),
            *ranked_rows(data.top_artists),
            urwid.Divider(),
            urwid.Text(("tab_active", " Top tracks ")),
            *ranked_rows([(f"{track} — {artist}", minutes) for track, artist, minutes in data.top_tracks]),
        ]
        return urwid.ListBox(urwid.SimpleListWalker(widgets))


class App:
    def __init__(self, tabs: list[Tab]):
        self.tabs = tabs
        self.current = 0
        self.data: dict[int, Any] = {}
        self.errors: dict[int, str] = {}

        self.tab_bar = urwid.Text("")
        header = urwid.Pile(
            [
                urwid.AttrMap(urwid.Text("Spotify Analytics", align="center"), "header"),
                urwid.AttrMap(self.tab_bar, "tab"),
            ]
        )
        footer = urwid.AttrMap(
            urwid.Text(f" 1-{len(tabs)} / Tab / ←→: switch tab   r: retry   q: quit"), "footer"
        )
        self.body = urwid.AttrMap(urwid.Padding(message_view(""), left=PADDING, right=PADDING), "body")
        self.frame = urwid.Frame(header=header, body=self.body, footer=footer)
        self.loop: urwid.MainLoop | None = None

    # --- state -------------------------------------------------------------

    def show(self, index: int) -> None:
        self.current = index
        self._update_tab_bar()
        if index in self.data or index in self.errors:
            self._set_body(self._view(index))
            return
        self._set_body(message_view("Loading…"))
        if self.loop is None:
            self._load(index)
        else:
            # Let urwid draw "Loading…" before the blocking API call.
            self.loop.set_alarm_in(0, lambda *_: self._load(index))

    def _load(self, index: int) -> None:
        try:
            self.data[index] = self.tabs[index].load()
            self.errors.pop(index, None)
        except Exception as error:  # noqa: BLE001 - any failure is shown in the tab
            self.errors[index] = str(error) or type(error).__name__
        if index == self.current:
            self._set_body(self._view(index))

    def _view(self, index: int) -> urwid.Widget:
        if index in self.errors:
            return message_view(
                [("error", "Error: "), self.errors[index], "\n\nPress r to retry."]
            )
        return self.tabs[index].view(self.data[index])

    def reload(self, index: int) -> None:
        self.data.pop(index, None)
        self.errors.pop(index, None)
        self.show(index)

    # --- widgets -----------------------------------------------------------

    def _set_body(self, widget: urwid.Widget) -> None:
        self.body.original_widget.original_widget = widget

    def _update_tab_bar(self) -> None:
        markup: list = []
        for i, tab in enumerate(self.tabs):
            style = "tab_active" if i == self.current else "tab"
            markup.append((style, f" {i + 1} {tab.title} "))
        self.tab_bar.set_text(markup)

    # --- input -------------------------------------------------------------

    def handle_key(self, key: str | tuple) -> None:
        if not isinstance(key, str):
            return  # mouse events arrive as tuples, e.g. ("mouse press", 4, 10, 5)
        if key in ("q", "Q"):
            raise urwid.ExitMainLoop()
        if key.isdigit() and 1 <= int(key) <= len(self.tabs):
            self.show(int(key) - 1)
        elif key in ("tab", "right"):
            self.show((self.current + 1) % len(self.tabs))
        elif key in ("shift tab", "left"):
            self.show((self.current - 1) % len(self.tabs))
        elif key == "r" and self.current in self.errors:
            self.reload(self.current)
        elif self.tabs[self.current].keypress(key):
            self.reload(self.current)

    def run(self) -> None:
        self.loop = urwid.MainLoop(self.frame, palette=PALETTE, unhandled_input=self.handle_key)
        self.show(0)
        self.loop.run()


def build_app(client: SpotifyClient, history: ExportHistory | None = None) -> App:
    history = history or ExportHistory()
    return App(
        [
            OverviewTab(client),
            TopArtistsTab(client),
            TopTracksTab(client),
            RecentlyPlayedTab(client),
            ListeningTimeTab(history),
            WrappedTab(history),
        ]
    )
