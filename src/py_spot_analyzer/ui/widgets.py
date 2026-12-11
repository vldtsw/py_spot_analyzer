"""Reusable urwid widgets: rounded cards, ranked rows with bars, clickable chips, the sidebar."""

from collections.abc import Callable, Sequence
from typing import Any

import urwid

from py_spot_analyzer.ui.charts import bar_text, bins, spark_text
from py_spot_analyzer.ui.theme import GRADIENT, gradient_attr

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
                markup: list = [("side_active", f"  {title}".ljust(40))]
            else:
                markup = [("side", f"  {title}")]
            rows.append(Clickable(markup, lambda i=i: self.on_select(i)))
            rows.append(urwid.Divider())
        self.pile.contents = [(row, self.pile.options()) for row in rows]


def column_chart(items: Sequence[tuple[str, int]], height: int = 8) -> urwid.Widget:
    """Vertical columns (urwid BarGraph) with smooth tops, a gradient colour per column and labels below."""
    levels = len(GRADIENT)
    most = max((value for _, value in items), default=0) or 1
    graph = urwid.BarGraph(
        ["body", *[f"gb{i}" for i in range(levels)]],
        satt={(i + 1, 0): f"g{i}" for i in range(levels)},
    )
    # A bar is drawn in the colour of its last segment, so a bar at level L gets L + 1 equal segments.
    graph.set_data([[value] * (int(gradient_attr(value / most)[1:]) + 1) for _, value in items], most)
    labels = urwid.Columns([urwid.Text(("dim", label), align="center", wrap="clip") for label, _ in items])
    values = urwid.Columns(
        [urwid.Text(("dim", compact(value)), align="center", wrap="clip") for _, value in items]
    )
    return urwid.Pile([urwid.BoxAdapter(graph, height), labels, values])


def compact(value: int) -> str:
    """1234 -> 1.2k, 56789 -> 57k."""
    if value >= 10_000:
        return f"{value / 1000:.0f}k"
    if value >= 1000:
        return f"{value / 1000:.1f}k"
    return str(value)


class Sparkline(urwid.Widget):
    """One line of small columns; the values are averaged to fit the width it gets."""

    _sizing = frozenset([urwid.Sizing.FLOW])

    def __init__(self, values: Sequence[int]):
        super().__init__()
        self.values = list(values)

    def rows(self, size, focus=False) -> int:
        return 1

    def render(self, size, focus=False):
        (cols,) = size
        groups = bins(self.values, cols)
        most = max(groups, default=0) or 1
        markup = [(gradient_attr(value / most), char) for value, char in zip(groups, spark_text(groups), strict=True)]
        return urwid.Text(markup or "", wrap="clip").render((cols,), focus)


WEEKDAYS: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def heatmap(grid: Sequence[Sequence[int]]) -> urwid.Widget:
    """Weekday rows x hour columns; each cell is shaded by its share of the busiest cell."""
    most = max((value for row in grid for value in row), default=0) or 1
    axis = "    " + "".join(f"{hour:<6}" for hour in range(0, 24, 3))
    rows: list[urwid.Widget] = [urwid.Text(("dim", axis), wrap="clip")]
    for day, row in zip(WEEKDAYS, grid, strict=True):
        cells: list = [("dim", f"{day} ")]
        for value in row:
            cells.append((gradient_attr(value / most), "██") if value else ("heat_empty", "··"))
        rows.append(urwid.Text(cells, wrap="clip"))
    legend: list = [("dim", "    less ")]
    legend += [(f"g{i}", "██") for i in range(len(GRADIENT))]
    legend.append(("dim", " more"))
    rows.append(urwid.Text(legend, wrap="clip"))
    return urwid.Pile(rows)


def drop_down(choices: Sequence[tuple[str, str]], active: str, on_pick: Callable[[str], None]) -> urwid.Widget:
    """urwid's DropDown with the period choices; a click opens the list (needs MainLoop pop_ups=True)."""
    ids = [choice_id for choice_id, _ in choices]
    widget = urwid.DropDown(
        [label for _, label in choices],
        selected=ids.index(active) if active in ids else 0,
        attr_map="chip_active",
        focus_map="chip_focus",
        launcher_attr_map="chip_active",
        launcher_focus_map="chip_active",
        border=True,
    )
    urwid.connect_signal(widget, "postchange", lambda w, _previous: on_pick(ids[w.selected]))
    return widget


def percent(fraction: float) -> str:
    """`37%`; a share above 0 that rounds to 0 shows as `<1%`."""
    if 0 < fraction < 0.005:
        return "<1%"
    return f"{fraction:.0%}"


def share_table(heading: str, items: Sequence[tuple[str, int]], total: int) -> urwid.Widget:
    """A urwid Table: name, minutes, share of `total` and a bar scaled to the first row."""
    most = max((value for _, value in items), default=0)
    columns = [
        urwid.TableColumn(heading, width=urwid.WHSettings.PACK, wrap="ellipsis"),
        urwid.TableColumn("Minutes", width=urwid.WHSettings.PACK, align="right"),
        urwid.TableColumn("Share", width=urwid.WHSettings.PACK, align="right"),
        urwid.TableColumn("", width=(urwid.WHSettings.WEIGHT, 1)),
    ]
    rows = [
        [name, f"{value:,}", percent(value / total if total else 0.0), _StretchBar(value / most if most else 0.0)]
        for name, value in items
    ]
    table = urwid.Table(columns, rows, header_attr="dim", dividechars=2)
    return urwid.WidgetDisable(table)  # read-only: keep the focus (and PgUp/PgDn) in the list around it


class MouseOnly(urwid.WidgetWrap):
    """Lets clicks through but never takes the focus or a key, so PgUp/PgDn keep scrolling the list."""

    def selectable(self) -> bool:
        return False

    def keypress(self, size, key):
        return key


def sortable_table(
    columns: Sequence[tuple[str, bool]],
    rows: Sequence[Sequence[tuple[str, Any]]],
    sort_by: int,
) -> urwid.Widget:
    """A urwid Table that sorts by a column when its name is clicked; a second click turns the order.

    `columns` holds (name, numeric); a numeric column is right-aligned and sorts the biggest first.
    Each cell is (text, sort value). The table starts sorted by column `sort_by`.
    """
    table = urwid.Table(
        [
            urwid.TableColumn(name, width=urwid.WHSettings.PACK, align="right" if numeric else "left")
            for name, numeric in columns
        ],
        [[text for text, _ in row] for row in rows],
        sortable=True,
        header_attr="dim",
        dividechars=2,
    )
    values = {id(table_row): row for table_row, row in zip(table.body, rows, strict=True)}

    def sort(column: int, reverse: bool) -> None:
        table.sort(column, key=lambda table_row: values[id(table_row)][column][1], reverse=reverse)

    def on_header(_table: urwid.Table, column: int) -> bool:
        numeric = columns[column][1]
        same = table.sort_column == column
        sort(column, not table.sort_reverse if same else numeric)
        return True

    urwid.connect_signal(table, "header activated", on_header)
    sort(sort_by, columns[sort_by][1])
    return MouseOnly(table)
