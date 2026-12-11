"""Text charts drawn with Unicode block characters."""

EIGHTHS: str = " ▏▎▍▌▋▊▉"
FULL: str = "█"


def bar_text(fraction: float, width: int) -> str:
    """A horizontal bar `fraction` (0..1) of `width` cells long, in 1/8-cell steps.

    A value above 0 always gets at least the thinnest bar, so it stays visible.
    """
    fraction = min(max(fraction, 0.0), 1.0)
    eighths = round(fraction * width * 8)
    if fraction > 0 and eighths == 0:
        eighths = 1
    full, rest = divmod(eighths, 8)
    return FULL * full + (EIGHTHS[rest] if rest else "")
