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


SPARK: str = " ▁▂▃▄▅▆▇█"


def bins(values: list[int], width: int) -> list[float]:
    """Average `values` into at most `width` equal groups (one per character)."""
    if not values or width <= 0:
        return []
    if len(values) <= width:
        return [float(value) for value in values]
    groups = []
    for i in range(width):
        start = i * len(values) // width
        end = (i + 1) * len(values) // width
        groups.append(sum(values[start:end]) / (end - start))
    return groups


def spark_text(values: list[float]) -> str:
    """One character per value, from blank (0) to a full block (the largest value)."""
    most = max(values, default=0) or 1
    return "".join(
        SPARK[max(1, round(value / most * (len(SPARK) - 1)))] if value > 0 else SPARK[0] for value in values
    )
