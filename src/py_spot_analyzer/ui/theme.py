"""Colours: the terminal's own background and text, plus a viridis-like gradient accent.

Each palette entry has a 16-colour version and a high-colour version (`#rrggbb`). urwid uses
the high-colour one on 256-colour and true-colour terminals (it maps hex to the 256 cube).
"""

import os
from collections.abc import Mapping

# Viridis-like, without its darkest purple, which is hard to see on a dark terminal.
GRADIENT: tuple[str, ...] = ("#46327e", "#365c8d", "#277f8e", "#1fa187", "#4ac16d", "#a0da39", "#fde725")
GRADIENT_16: tuple[str, ...] = (
    "dark magenta", "dark blue", "dark cyan", "dark cyan", "dark green", "light green", "yellow",
)
ACCENT = "#35b779"
HIGHLIGHT = "#fde725"
DIM = "#8a8a8a"
BORDER = "#5f6f8f"

# (name, fg 16, bg 16, mono, fg high, bg high)
PALETTE: list[tuple[str, ...]] = [
    ("body", "default", "default", "", "default", "default"),
    ("header", "light green,bold", "default", "bold", f"{ACCENT},bold", "default"),
    ("status", "light gray", "default", "", DIM, "default"),
    ("dim", "dark gray", "default", "", DIM, "default"),
    ("border", "dark gray", "default", "", BORDER, "default"),
    ("title", "light green,bold", "default", "bold", f"{ACCENT},bold", "default"),
    ("side", "default", "default", "", "default", "default"),
    ("side_num", "dark gray", "default", "", DIM, "default"),
    ("side_active", "black,bold", "dark green", "standout", "#000000,bold", ACCENT),
    ("side_focus", "default,underline", "default", "underline", "default,underline", "default"),
    ("chip", "default", "default", "", "default", "default"),
    ("chip_active", "black,bold", "dark green", "standout", "#000000,bold", ACCENT),
    ("chip_focus", "black", "light gray", "standout", "#000000", HIGHLIGHT),
    ("key", "light green,bold", "default", "bold", f"{ACCENT},bold", "default"),
    ("notice", "light green", "default", "bold", ACCENT, "default"),
    ("big", "yellow,bold", "default", "bold", f"{HIGHLIGHT},bold", "default"),
    ("rank_top", "yellow,bold", "default", "bold", f"{HIGHLIGHT},bold", "default"),
    ("spinner", "light green,bold", "default", "bold", f"{ACCENT},bold", "default"),
    ("error", "light red,bold", "default", "bold", "#ff5f5f,bold", "default"),
    ("scroll_thumb", "dark green", "default", "", ACCENT, "default"),
    ("scroll_trough", "dark gray", "default", "", "#3a3a3a", "default"),
    *[
        (f"g{i}", low, "default", "", high, "default")
        for i, (low, high) in enumerate(zip(GRADIENT_16, GRADIENT, strict=True))
    ],
    # The same colours as background: urwid's BarGraph fills its bars with the background colour.
    *[
        (f"gb{i}", "default", low, "", "default", high)
        for i, (low, high) in enumerate(zip(GRADIENT_16, GRADIENT, strict=True))
    ],
    ("heat_empty", "dark gray", "default", "", "#303030", "default"),
]


def gradient_attr(fraction: float) -> str:
    """The palette entry for a value at `fraction` (0..1) of the largest value."""
    fraction = min(max(fraction, 0.0), 1.0)
    return f"g{min(int(fraction * len(GRADIENT)), len(GRADIENT) - 1)}"


def terminal_colors(env: Mapping[str, str] = os.environ) -> int | None:
    """True colour when COLORTERM says so; else None, so urwid decides.

    urwid detects colours itself (NO_COLOR, FORCE_COLOR, terminal query replies, then TERM), but it
    does not read COLORTERM, and a true-colour terminal that answers no queries gets 256 colours.
    """
    if "NO_COLOR" in env or "FORCE_COLOR" in env:
        return None
    if env.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return 2**24
    return None
