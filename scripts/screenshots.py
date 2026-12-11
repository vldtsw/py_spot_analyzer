"""Render the app's tabs from demo data to SVG files for the README.

    uv run python scripts/screenshots.py            # writes docs/screenshots/*.svg

Uses only the invented demo data (py_spot_analyzer.demo), never a real account or export.
The app runs headless: each tab is rendered to a urwid canvas, and the canvas text and
palette colours are written as SVG.
"""

import re
from html import escape
from pathlib import Path

import urwid

from py_spot_analyzer.demo import DemoSpotify, demo_plays
from py_spot_analyzer.spotify import SpotifyClient
from py_spot_analyzer.ui import ExportHistory, build_app
from py_spot_analyzer.ui.theme import PALETTE

OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
SIZE = (110, 34)  # terminal columns and rows
CHAR_W, LINE_H, FONT_SIZE, PAD = 9.0, 17, 15, 16  # line height = glyph height: box lines join
BACKGROUND, FOREGROUND = "#1d1f27", "#d7dae0"
WORDS = re.compile(r"\S+(?: \S+)*")  # text with single spaces inside
FONT = "'JetBrains Mono', 'DejaVu Sans Mono', Menlo, Consolas, monospace"

# palette name -> (fg colour, bg colour, bold), from the high-colour columns of the palette
COLORS: dict[str, tuple[str, str, bool]] = {}
for name, _fg16, _bg16, _mono, fg_high, bg_high in PALETTE:
    parts = fg_high.split(",")
    fg = next((part for part in parts if part.startswith("#")), FOREGROUND)
    bg = bg_high if bg_high.startswith("#") else ""
    COLORS[name] = (fg, bg, "bold" in parts)


def to_svg(canvas) -> str:
    cols, rows = SIZE
    width, height = cols * CHAR_W + 2 * PAD, rows * LINE_H + 2 * PAD
    shapes: list[str] = []
    texts: list[str] = []
    for row, runs in enumerate(canvas.content()):
        x_col = 0
        y = PAD + row * LINE_H
        for attr, _charset, raw in runs:
            text = raw.decode("utf-8")
            fg, bg, bold = COLORS.get(palette_name(attr), (FOREGROUND, "", False))
            x = PAD + x_col * CHAR_W
            if bg:
                shapes.append(
                    f'<rect x="{x:.1f}" y="{y}" width="{len(text) * CHAR_W:.1f}" height="{LINE_H}" fill="{bg}"/>'
                )
            weight = ' font-weight="bold"' if bold else ""
            # One <text> per word group: an SVG viewer may collapse runs of spaces, so place each group itself.
            for match in WORDS.finditer(text):
                shown = match.group()
                texts.append(
                    f'<text x="{x + match.start() * CHAR_W:.1f}" y="{y + LINE_H - 4}" fill="{fg}"{weight}'
                    f' textLength="{len(shown) * CHAR_W:.1f}" lengthAdjust="spacingAndGlyphs">{escape(shown)}</text>'
                )
            x_col += len(text)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}"'
        f' viewBox="0 0 {width:.0f} {height:.0f}">\n'
        f'<rect width="100%" height="100%" rx="10" fill="{BACKGROUND}"/>\n'
        f'<g font-family="{FONT}" font-size="{FONT_SIZE}">\n'
        + "\n".join(shapes + texts)
        + "\n</g>\n</svg>\n"
    )


def palette_name(attr) -> str:
    """The palette name that decides the colours: urwid stacks the attributes innermost first."""
    if isinstance(attr, urwid.LayeredAttr):
        attr = attr.layers[0]
    return attr if isinstance(attr, str) else "body"


def scroll_to(app, text: str) -> None:
    """Scroll the tab's list so that the first part showing `text` is at the top."""
    listbox = app.content.original_widget.original_widget  # ScrollBar -> ListBox
    width = SIZE[0]
    for index, widget in enumerate(listbox.body):
        if any(text in line.decode() for line in widget.render((width,)).text):
            listbox.set_focus(index)
            listbox.set_focus_valign("top")
            return
    raise ValueError(f"{text!r} is not on the tab")


def main() -> None:
    history = ExportHistory(demo_plays)
    history.plays()  # loaded first, so every shot has the export dates in its header
    app = build_app(SpotifyClient(sp=DemoSpotify()), history)
    shots = [
        ("overview", 0, None),
        ("top-artists", 1, None),
        ("top-tracks", 2, None),
        ("genres", 3, None),
        ("listening-time", 4, None),
        ("wrapped", 5, None),
        ("wrapped-discovery", 5, "Discovery"),
        ("wrapped-devices", 5, "Devices"),
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    for name, tab, scroll in shots:
        app.show(tab)
        if scroll:
            scroll_to(app, scroll)
        path = OUT / f"{name}.svg"
        path.write_text(to_svg(app.frame.render(SIZE)))
        print(f"wrote {path.relative_to(OUT.parent.parent)}", flush=True)


if __name__ == "__main__":
    main()
