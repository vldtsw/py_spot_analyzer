"""The app frame: header status line, sidebar menu, content card, key hints, popups, loading."""

import threading
import time
from typing import Any

import urwid

from py_spot_analyzer.spotify import Overview
from py_spot_analyzer.ui.tabs import ExportHistory, Tab
from py_spot_analyzer.ui.theme import PALETTE, terminal_colors
from py_spot_analyzer.ui.widgets import SPINNER, Card, Sidebar, message_view

MIN_COLS: int = 100
MIN_ROWS: int = 30
SIDEBAR_WIDTH: int = 24
SCROLL_KEYS: frozenset[str] = frozenset({"page up", "page down"})
SPINNER_SECONDS: float = 0.08
NOTICE_SECONDS: float = 4.0  # how long a footer message stays
SPINNER_DELAY: float = 0.15  # loads faster than this show no spinner

# The only keys: the footer shows the same list.
KEYS: list[tuple[str, str]] = [
    ("↑↓", "switch"),
    ("←→", "period"),
    ("PgUp PgDn", "scroll"),
    ("?", "help"),
    ("q", "quit"),
]
HELP: list[tuple[str, str]] = [
    ("↑ ↓", "previous / next tab"),
    ("← →", "previous / next period"),
    ("PgUp PgDn", "scroll (or the mouse wheel)"),
    ("?", "this help"),
    ("q", "quit, or close this help"),
    ("r", "retry, when a tab shows an error"),
    ("mouse", "click a menu item, a period or the period list"),
]


class Root(urwid.WidgetWrap):
    """The top widget: checks the window size, routes keys, shows popups over the frame."""

    def __init__(self, app: "App", frame: urwid.Widget):
        self.app = app
        self.frame = frame
        super().__init__(frame)

    def show_popup(self, widget: urwid.Widget, width: int, height: int) -> None:
        self._w = urwid.Overlay(widget, self.frame, "center", width, "middle", height)

    def close_popup(self) -> None:
        self._w = self.frame

    @property
    def popup_open(self) -> bool:
        return self._w is not self.frame

    def selectable(self) -> bool:
        # MainLoop sends keys only to a selectable top widget; a help popup has nothing selectable.
        return True

    @staticmethod
    def too_small(size: tuple[int, ...]) -> bool:
        return len(size) == 2 and (size[0] < MIN_COLS or size[1] < MIN_ROWS)

    def render(self, size, focus=False):
        if self.too_small(size):
            cols, rows = size
            text = urwid.Text(
                [("title", "Make the window bigger"), f"\n\nAt least {MIN_COLS}×{MIN_ROWS}, now {cols}×{rows}."],
                align="center",
            )
            return urwid.Filler(text).render(size, focus)
        return super().render(size, focus)

    def keypress(self, size, key):
        if self.popup_open:
            if key in ("esc", "q", "Q", "?"):
                self.close_popup()
                return None
            return self._w.keypress(size, key)
        if key in SCROLL_KEYS and not self.too_small(size):
            return self.frame.keypress(size, key)
        self.app.handle_key(key)
        return None

    def mouse_event(self, size, event, button, col, row, focus):
        if self.too_small(size):
            return False
        return super().mouse_event(size, event, button, col, row, focus)


class App:
    def __init__(self, tabs: list[Tab], history: ExportHistory | None = None):
        self.tabs = tabs
        self.history = history
        self.current = 0
        self.data: dict[int, Any] = {}
        self.errors: dict[int, str] = {}
        self.account = ""
        self.loading: set[int] = set()
        self.generation: dict[int, int] = {}
        self.load_started: dict[int, float] = {}
        self.views: dict[int, urwid.Widget] = {}
        self.warmed: set[int] = set()
        self.loaded_period: dict[int, str] = {}  # the period each loaded tab shows
        self.spin = 0
        for tab in tabs:
            tab.pick_period = self.pick_period

        self.status = urwid.Text("", align="right", wrap="clip")
        title = " ♫ Spotify Analyzer"
        header = urwid.Columns(
            [(len(title) + 1, urwid.Text(("header", title))), self.status], dividechars=2
        )
        self.footer = urwid.Text("", wrap="clip")
        self.notices = urwid.Notifications(max_count=1, timeout=NOTICE_SECONDS, align="right", wrap="clip")
        self.export_announced = False
        self.sidebar = Sidebar([tab.title for tab in tabs], on_select=self.show)
        self.content = urwid.WidgetPlaceholder(message_view(""))
        self.card = Card(self.content, tabs[0].title if tabs else "")
        body = urwid.Columns([(SIDEBAR_WIDTH, self.sidebar), self.card], dividechars=1, focus_column=1)
        frame = urwid.Frame(
            header=urwid.Pile([header, urwid.Divider()]),
            body=body,
            footer=urwid.Pile(
                [
                    urwid.Divider(),
                    urwid.Padding(
                        urwid.Columns([(urwid.PACK, self.footer), self.notices], dividechars=2), left=1, right=1
                    ),
                ]
            ),
        )
        self.frame = Root(self, urwid.AttrMap(frame, "body"))
        self.loop: urwid.MainLoop | None = None

    # --- state -------------------------------------------------------------

    def show(self, index: int, keep_view: bool = False) -> None:
        self.current = index
        self.sidebar.set_active(index)
        self.card.set_title(self.tabs[index].title)
        if index in self.data and self.loaded_period.get(index) != self.tabs[index].period_id():
            # The shared export period changed in another tab since this tab was loaded.
            self.data.pop(index)
            self.views.pop(index, None)
            keep_view = True
        if index in self.data or index in self.errors:
            self._set_body(self._view(index))
        elif index in self.loading:  # being prefetched: wait for it
            self._set_body(self._waiting_view())
        else:
            self._start_load(index, keep_view)
        self._update_chrome()

    def _start_load(self, index: int, keep_view: bool = False) -> None:
        """Load a tab. With `keep_view` (a period change) the old content stays until the spinner shows."""
        if self.loop is None:  # headless (tests): load at once
            self._finish(index, *self._run_load(index))
            self._announce_export()
            return
        generation = self.generation[index] = self.generation.get(index, 0) + 1
        self.loading.add(index)
        self.load_started[index] = time.monotonic()
        if index == self.current and not keep_view:
            self._set_body(self._waiting_view())
        loop = self.loop  # a plain thread does not see the running loop

        def work() -> None:
            # The urwid manual: never touch widgets off the loop thread; hand over with call_from_thread.
            loop.call_from_thread(self._deliver, index, generation, *self._run_load(index))

        threading.Thread(target=work, daemon=True).start()
        if len(self.loading) == 1:
            self.loop.set_alarm_in(SPINNER_SECONDS, self._spin)

    def _prefetch(self) -> None:
        """Load every tab at once in the background, so the first visit of a tab is instant too."""
        for index in range(len(self.tabs)):
            if index not in self.data and index not in self.errors and index not in self.loading:
                self._start_load(index)

    def _warm(self, index: int) -> None:
        """After a tab's first load, fill its cache for the other periods (once per tab)."""
        if self.loop is None or index in self.warmed:
            return
        self.warmed.add(index)
        threading.Thread(target=self.tabs[index].warm, daemon=True).start()

    def _run_load(self, index: int) -> tuple[bool, Any]:
        try:
            return True, self.tabs[index].load()
        except Exception as error:  # noqa: BLE001 - any failure is shown in the tab
            return False, str(error) or type(error).__name__

    def _deliver(self, index: int, generation: int, ok: bool, result: Any) -> None:
        """Runs on the loop thread. A result of an older load of the same tab is dropped."""
        if generation == self.generation.get(index):
            self.loading.discard(index)
            self._finish(index, ok, result)
        self._update_chrome()
        if ok:
            self._warm(index)
            self._announce_export()

    def _finish(self, index: int, ok: bool, result: Any) -> None:
        self.views.pop(index, None)
        self.loaded_period[index] = self.tabs[index].period_id()
        if ok:
            self.data[index] = result
            self.errors.pop(index, None)
            if isinstance(result, Overview):
                self.account = result.account_name
        else:
            self.errors[index] = result
        if index == self.current:
            self._set_body(self._view(index))
            self._update_chrome()

    def _spin(self, *_: Any) -> None:
        if not self.loading:
            return
        self.spin = (self.spin + 1) % len(SPINNER)
        waited = time.monotonic() - self.load_started.get(self.current, 0.0)
        if self.current in self.loading and waited >= SPINNER_DELAY:
            self._set_body(self._waiting_view())
        self.loop.set_alarm_in(SPINNER_SECONDS, self._spin)

    def _waiting_view(self) -> urwid.Widget:
        """Blank at first, so a fast load does not flash a spinner; then the spinner."""
        started = self.load_started.get(self.current, 0.0)
        if time.monotonic() - started < SPINNER_DELAY:
            return urwid.SolidFill(" ")
        return urwid.Filler(
            urwid.Text([("spinner", SPINNER[self.spin]), "  Loading…"], align="center")
        )

    def _view(self, index: int) -> urwid.Widget:
        """The tab's widget, built once per loaded data, so a tab keeps its scroll position."""
        if index in self.errors:
            return message_view([("error", "Error: "), self.errors[index], "\n\nPress r to retry."])
        if index not in self.views:
            self.views[index] = self.tabs[index].view(self.data[index])
        return self.views[index]

    def reload(self, index: int) -> None:
        self.data.pop(index, None)
        self.errors.pop(index, None)
        self.views.pop(index, None)
        self.show(index, keep_view=True)

    def step_period(self, step: int) -> None:
        """Move to the period chip left or right of the current one; stops at the ends."""
        tab = self.tabs[self.current]
        ids = [choice_id for choice_id, _ in tab.period_choices()]
        if tab.period_id() in ids:
            position = ids.index(tab.period_id()) + step
            if 0 <= position < len(ids):
                self.pick_period(ids[position])
            else:
                label = tab.period_choices()[position - step][1]
                self.notify(f"{label} is the {'first' if step < 0 else 'last'} period")

    def notify(self, text: str) -> None:
        """A short message at the right of the footer; it goes away by itself (stays when headless)."""
        if self.loop is None:
            self.notices.notify(("notice", text), timeout=None)
        else:
            self.notices.notify(("notice", text))

    def _announce_export(self) -> None:
        """Once the export is read: how many plays it has."""
        if self.export_announced or not (self.history and self.history.span()):
            return
        self.export_announced = True
        self.notify(f"Export loaded: {len(self.history.plays()):,} plays")

    def pick_period(self, choice: str) -> None:
        if self.tabs[self.current].select_period(choice):
            self.reload(self.current)

    # --- widgets -----------------------------------------------------------

    def _set_body(self, widget: urwid.Widget) -> None:
        self.content.original_widget = widget

    def _update_chrome(self) -> None:
        """The header status line and the footer key hints for the current tab."""
        parts = []
        if self.account:
            parts.append(self.account)
        span = self.history.span() if self.history else None
        if span:
            parts.append(f"export {span[0]:%d.%m.%Y}–{span[1]:%d.%m.%Y}")
        tab = self.tabs[self.current]
        if tab.status():
            parts.append(tab.status())
        self.status.set_text(("status", "  ·  ".join(parts) + " "))

        hints = KEYS
        markup: list = []
        for key, action in hints:
            markup += [("key", key), ("dim", f" {action}   ")]
        self.footer.set_text(markup)

    def open_help(self) -> None:
        rows = [
            urwid.Columns([(16, urwid.Text(("key", key))), urwid.Text(action)], dividechars=1)
            for key, action in HELP
        ]
        self.frame.show_popup(Card(urwid.Filler(urwid.Pile(rows), valign="top"), "Keys"), 74, len(rows) + 2)

    # --- input -------------------------------------------------------------

    def handle_key(self, key: str | tuple) -> None:
        if not isinstance(key, str):
            return  # mouse events arrive as tuples, e.g. ("mouse press", 4, 10, 5)
        if key in ("q", "Q"):
            raise urwid.ExitMainLoop()
        if key == "down":
            self.show((self.current + 1) % len(self.tabs))
        elif key == "up":
            self.show((self.current - 1) % len(self.tabs))
        elif key in ("left", "right"):
            self.step_period(-1 if key == "left" else 1)
        elif key == "?":
            self.open_help()
        elif key == "r" and self.current in self.errors:
            self.reload(self.current)

    def run(self) -> None:
        screen = urwid.display.raw.Screen()
        colors = terminal_colors()
        if colors:
            screen.set_terminal_properties(colors=colors)
        # pop_ups=True: urwid's DropDown opens its list as a pop-up.
        self.loop = urwid.MainLoop(self.frame, palette=PALETTE, screen=screen, handle_mouse=True, pop_ups=True)
        # Start the loads from inside the running loop: a worker that finishes before the loop runs
        # cannot hand its result over (call_from_thread raises), and its tab would never show.
        self.loop.set_alarm_in(0, lambda *_: self._start())
        self.loop.run()

    def _start(self) -> None:
        self.show(0)
        self._prefetch()
