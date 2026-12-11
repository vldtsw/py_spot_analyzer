"""Reusable urwid widgets: rounded cards, ranked rows with bars, clickable chips, the sidebar."""

from collections.abc import Callable, Sequence
from typing import Any

import urwid

from py_spot_analyzer.ui.charts import bar_text
from py_spot_analyzer.ui.theme import gradient_attr

ROUNDED: dict[str, str] = {
    "tlcorner": "╭", "trcorner": "╮", "blcorner": "╰", "brcorner": "╯",
    "tline": "─", "bline": "─", "lline": "│", "rline": "│",
}
SPINNER: str = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
BAR_WIDTH: int = 24
VALUE_WIDTH: int = 14


class Card(urwid.WidgetWrap):
    """A panel with a rounded border and a title in the border."""

    def __init__(self, widget: urwid.Widget, title: str = ""):
        self.box = urwid.LineBox(
            urwid.Padding(urwid.AttrMap(widget, "body"), left=1, right=1),
            title=f" {title} " if title else "",
            title_align="left",
            title_attr="title",
            **ROUNDED,
        )
        super().__init__(urwid.AttrMap(self.box, "border"))

    def set_title(self, title: str) -> None:
        self.box.set_title(f" {title} " if title else "")


def message_view(markup: Any) -> urwid.Widget:
    return urwid.Filler(urwid.Padding(urwid.Text(markup), left=1, right=1), valign="top", top=1)


def scrolling(widgets: Sequence[urwid.Widget]) -> urwid.Widget:
    """A scrollable list with a slim scroll bar that shows only when the list is longer than the box."""
    listbox = urwid.ListBox(urwid.SimpleFocusListWalker(list(widgets)))
    return urwid.ScrollBar(
        listbox,
        thumb_char="┃",
        trough_char="│",
        thumb_attr="scroll_thumb",
        attr="scroll_trough",
    )


def stat_card(value: str, label: str) -> urwid.Widget:
    return Card(
        urwid.Pile(
            [
                urwid.Text(("big", value), align="center"),
                urwid.Text(("dim", label), align="center"),
            ]
        )
    )


def card_grid(cards: Sequence[urwid.Widget], cell_width: int = 22) -> urwid.Widget:
    """Cards that flow into as many columns as fit."""
    return urwid.GridFlow(list(cards), cell_width=cell_width, h_sep=1, v_sep=0, align="left")


def rank_text(rank: int) -> urwid.Text:
    return urwid.Text(("rank_top" if rank <= 3 else "dim", f"{rank:>2}."))


def numbered_rows(names: Sequence[str]) -> list[urwid.Widget]:
    """Numbered names without values (the Web API gives ranks only)."""
    return [
        urwid.Columns([(4, rank_text(rank)), urwid.Text(name, wrap="ellipsis")], dividechars=1)
        for rank, name in enumerate(names, 1)
    ]


def bar_row(
    label: urwid.Widget | str,
    value: int,
    most: int,
    value_text: str,
    label_width: int | None = None,
) -> urwid.Widget:
    """`label ... ████▍ value`: the bar length and colour show value / most.

    With `label_width`, the label is that wide and the bar takes the rest of the line.
    """
    fraction = value / most if most else 0.0
    if isinstance(label, str):
        label = urwid.Text(label, wrap="ellipsis")
    bar = urwid.Text((gradient_attr(fraction), bar_text(fraction, BAR_WIDTH)))
    if label_width is not None:
        bar = _StretchBar(fraction)
    return urwid.Columns(
        [
            label if label_width is None else (label_width, label),
            bar if label_width is not None else (BAR_WIDTH, bar),
            (VALUE_WIDTH, urwid.Text(f"{value_text} ", align="right")),
        ],
        dividechars=1,
    )


class _StretchBar(urwid.Widget):
    """A one-line bar that fills `fraction` of whatever width it gets."""

    _sizing = frozenset([urwid.Sizing.FLOW])

    def __init__(self, fraction: float):
        super().__init__()
        self.fraction = fraction

    def rows(self, size, focus=False) -> int:
        return 1

    def render(self, size, focus=False):
        (cols,) = size
        text = urwid.Text((gradient_attr(self.fraction), bar_text(self.fraction, cols)), wrap="clip")
        return text.render((cols,), focus)


def ranked_rows(items: Sequence[tuple[str, int]], unit: str = "min") -> list[urwid.Widget]:
    """Numbered `name ... bar ... N unit` lines; the first item has the longest bar."""
    most = max((value for _, value in items), default=0)
    return [
        bar_row(
            urwid.Columns([(4, rank_text(rank)), urwid.Text(name, wrap="ellipsis")], dividechars=1),
            value,
            most,
            f"{value:,} {unit}",
        )
        for rank, (name, value) in enumerate(items, 1)
    ]


class Clickable(urwid.WidgetWrap):
    """Text that calls `on_click` on a left mouse click."""

    def __init__(self, markup: Any, on_click: Callable[[], None], align: str = "left"):
        self.on_click = on_click
        super().__init__(urwid.Text(markup, align=align, wrap="clip"))

    def mouse_event(self, size, event, button, col, row, focus) -> bool:
        if event == "mouse press" and button == 1:
            self.on_click()
            return True
        return False


def chip_bar(choices: Sequence[tuple[str, str]], active: str, on_pick: Callable[[str], None]) -> urwid.Widget:
    """A row of clickable period chips; the active one is filled with the accent colour."""
    chips: list = []
    for choice_id, label in choices:
        style = "chip_active" if choice_id == active else "chip"
        text = f" {label} "
        chips.append((len(text), Clickable((style, text), lambda c=choice_id: on_pick(c))))
    return urwid.Columns(chips, dividechars=1)


class MenuItem(urwid.WidgetWrap):
    """A selectable line in a popup menu: Enter or a click picks it."""

    def __init__(self, label: str, on_pick: Callable[[], None], active: bool = False):
        self.on_pick = on_pick
        text = urwid.Text(("chip_active" if active else "chip", f"  {label}  "))
        super().__init__(urwid.AttrMap(text, None, focus_map="chip_focus"))

    def selectable(self) -> bool:
        return True

    def keypress(self, size, key):
        if key in ("enter", " "):
            self.on_pick()
            return None
        return key

    def mouse_event(self, size, event, button, col, row, focus) -> bool:
        if event == "mouse press" and button == 1:
            self.on_pick()
            return True
        return False


class Sidebar(urwid.WidgetWrap):
    """The tab menu on the left; a click opens a tab."""

    def __init__(self, titles: Sequence[str], on_select: Callable[[int], None]):
        self.titles = list(titles)
        self.on_select = on_select
        self.pile = urwid.Pile([])
        self.set_active(0)
        super().__init__(Card(urwid.Filler(self.pile, valign="top"), "Menu"))

    def set_active(self, active: int) -> None:
        rows: list[urwid.Widget] = []
        for i, title in enumerate(self.titles):
            if i == active:
                markup: list = [("side_active", f"▍ {i + 1}  {title}".ljust(40))]
            else:
                markup = [("side_num", f"  {i + 1}  "), ("side", title)]
            rows.append(Clickable(markup, lambda i=i: self.on_select(i)))
            rows.append(urwid.Divider())
        self.pile.contents = [(row, self.pile.options()) for row in rows]
