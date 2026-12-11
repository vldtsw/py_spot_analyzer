import pytest

from py_spot_analyzer.ui.charts import bar_text
from py_spot_analyzer.ui.theme import GRADIENT, gradient_attr, terminal_colors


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
