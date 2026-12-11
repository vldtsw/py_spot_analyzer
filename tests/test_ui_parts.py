import pytest

from py_spot_analyzer.ui.charts import bar_text, bins, spark_text
from py_spot_analyzer.ui.theme import GRADIENT, gradient_attr, terminal_colors
from py_spot_analyzer.ui.widgets import sortable_table


@pytest.mark.parametrize(
    ("fraction", "width", "expected"),
    [
        (1.0, 4, "████"),
        (0.5, 4, "██"),
        (0.5625, 4, "██▎"),  # 2.25 cells = 2 full + 2/8
        (0.0, 4, ""),
        (0.001, 4, "▏"),  # a value above 0 stays visible
        (2.0, 3, "███"),  # clamped
    ],
)
def test_bar_text_uses_eighth_blocks(fraction, width, expected):
    assert bar_text(fraction, width) == expected


def test_gradient_attr_runs_from_first_to_last_colour():
    assert gradient_attr(0) == "g0"
    assert gradient_attr(1) == f"g{len(GRADIENT) - 1}"
    assert gradient_attr(0.5) == f"g{len(GRADIENT) // 2}"


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"COLORTERM": "truecolor"}, 2**24),
        ({"COLORTERM": "24bit", "TERM": "xterm"}, 2**24),
        ({"TERM": "xterm-256color"}, None),  # urwid detects it
        ({"COLORTERM": "truecolor", "NO_COLOR": "1"}, None),
    ],
)
def test_terminal_colors_reads_colorterm_only(env, expected):
    assert terminal_colors(env) == expected


def test_bins_average_into_the_width():
    assert bins([1, 2, 3, 4], 2) == [1.5, 3.5]
    assert bins([5, 6], 10) == [5.0, 6.0]
    assert bins([], 5) == []


def test_spark_text_scales_to_the_largest_value():
    assert spark_text([0, 4, 8]) == " ▄█"
    assert spark_text([0.1, 8]) == "▁█"  # a small value stays visible


def test_sortable_table_sorts_by_a_clicked_column_and_turns_on_a_second_click():
    rows = [[("Bb", "bb"), ("5", 5)], [("Aa", "aa"), ("1,200", 1200)], [("Cc", "cc"), ("9", 9)]]
    table = sortable_table([("Artist", False), ("Minutes", True)], rows, sort_by=1)

    def names():
        return [line.decode().split()[0] for line in table.render((30,)).text[1:]]

    assert names() == ["Aa", "Cc", "Bb"]  # numbers: the biggest first
    table.mouse_event((30,), "mouse press", 1, 1, 0, True)
    assert names() == ["Aa", "Bb", "Cc"]
    table.mouse_event((30,), "mouse press", 1, 1, 0, True)
    assert names() == ["Cc", "Bb", "Aa"]
    assert not table.selectable()  # PgUp/PgDn keep scrolling the tab
