from typing import Any

import urwid

from py_spot_analyzer.spotify import SpotifyClient

PALETTE: list[tuple[str, str, str]] = [
    ("header", "white,bold", "dark blue"),
    ("tab", "light gray", "dark blue"),
    ("tab_active", "black,bold", "light gray"),
    ("body", "black", "light gray"),
    ("footer", "white", "dark blue"),
    ("error", "dark red,bold", "light gray"),
]

PADDING: int = 2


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


class PlaceholderTab(Tab):
    def __init__(self, title: str):
        self.title = title

    def load(self) -> None:
        return None

    def view(self, data: None) -> urwid.Widget:
        return message_view("Coming in a later v1.0 step.")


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
            urwid.Text(f" 1-{len(tabs)} / Tab: switch tab   r: retry   q: quit"), "footer"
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

    def handle_key(self, key: str) -> None:
        if key in ("q", "Q"):
            raise urwid.ExitMainLoop()
        if key.isdigit() and 1 <= int(key) <= len(self.tabs):
            self.show(int(key) - 1)
        elif key == "tab":
            self.show((self.current + 1) % len(self.tabs))
        elif key == "shift tab":
            self.show((self.current - 1) % len(self.tabs))
        elif key == "r" and self.current in self.errors:
            self.reload(self.current)
        elif self.tabs[self.current].keypress(key):
            self.reload(self.current)

    def run(self) -> None:
        self.loop = urwid.MainLoop(self.frame, palette=PALETTE, unhandled_input=self.handle_key)
        self.show(0)
        self.loop.run()


def build_app(client: SpotifyClient) -> App:
    return App(
        [
            OverviewTab(client),
            PlaceholderTab("Top artists"),
            PlaceholderTab("Top tracks"),
            PlaceholderTab("Recently played"),
            PlaceholderTab("Listening time"),
            PlaceholderTab("Wrapped"),
        ]
    )
