from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from py_spot_analyzer.export import (
    NoExportError,
    Wrapped,
    find_history_files,
    load_plays,
    minutes_per_year,
    parse_plays,
    read_records,
    tops,
    wrapped,
    wrapped_by_year,
    years,
)
from py_spot_analyzer.ui import ExportHistory, build_app

EXPORT = Path(__file__).parent / "fixtures" / "streaming_history"
KYIV = ZoneInfo("Europe/Kyiv")


@pytest.fixture
def plays():
    return load_plays(EXPORT, tz=KYIV)


def test_find_history_files_searches_subfolders():
    assert [path.name for path in find_history_files(EXPORT)] == ["Streaming_History_Audio_2024.json"]


def test_load_plays_without_files_raises(tmp_path):
    with pytest.raises(NoExportError, match="No export loaded"):
        load_plays(tmp_path)


def test_parse_plays_keeps_music_only_and_drops_duplicates(plays):
    # 9 rows: 1 exact duplicate, 1 podcast episode, 1 audiobook.
    assert len(plays) == 6
    assert {play.track_uri for play in plays} == {
        "spotify:track:fakeA",
        "spotify:track:fakeB",
        "spotify:track:fakeC",
    }


def test_parse_plays_uses_local_time_for_the_year():
    records = read_records(next(EXPORT.rglob("*.json")))
    last_2024_utc = [r for r in records if r.ts == "2024-12-31T22:30:00Z"]

    assert parse_plays(last_2024_utc, tz=UTC)[0].played_at.year == 2024
    assert parse_plays(last_2024_utc, tz=KYIV)[0].played_at.year == 2025


def test_minutes_per_year_newest_first(plays):
    assert minutes_per_year(plays) == [(2025, 2), (2024, 11), (2023, 1)]


def test_years_newest_first(plays):
    assert years(plays) == [2025, 2024, 2023]


def test_wrapped_tops_by_time_and_newest_track_name(plays):
    assert wrapped(plays, 2024) == Wrapped(
        year=2024,
        total_minutes=11,
        top_artists=[("Artist Two", 6), ("Artist One", 5)],
        top_tracks=[
            ("Song A (Remastered)", "Artist One", 5),
            ("Song B", "Artist Two", 4),
            ("Song C", "Artist Two", 2),
        ],
    )


def test_wrapped_limits_to_top_n(plays):
    result = wrapped(plays, 2024, top_n=1)
    assert result.top_artists == [("Artist Two", 6)]
    assert len(result.top_tracks) == 1


def render(app, size=(120, 40)) -> str:
    return "\n".join(line.decode() for line in app.frame.render(size).text)


def test_wrapped_tab_starts_on_newest_year_and_moves_with_brackets():
    app = build_app(None, ExportHistory(lambda: load_plays(EXPORT, tz=KYIV)))

    app.show(5)
    assert "2025" in render(app) and "Song B" in render(app)

    app.handle_key("[")
    assert " 2024 " in render(app) and "Song A (Remastered)" in render(app)

    app.handle_key("[")
    app.handle_key("[")  # already the oldest year
    assert " 2023 " in render(app)

    app.handle_key("]")
    assert " 2024 " in render(app)


def test_export_tabs_show_missing_export(tmp_path):
    app = build_app(None, ExportHistory(lambda: load_plays(tmp_path)))

    app.show(4)
    assert "No export loaded" in render(app)


def test_up_down_switch_tabs_and_wrap_around(tmp_path):
    app = build_app(None, ExportHistory(lambda: load_plays(tmp_path)))

    app.show(4)
    app.handle_key("down")
    assert app.current == 5
    app.handle_key("down")
    assert app.current == 0
    app.handle_key("up")
    assert app.current == 5


def test_left_right_move_the_wrapped_year_and_stop_at_the_ends():
    app = build_app(None, ExportHistory(lambda: load_plays(EXPORT, tz=KYIV)))

    app.show(5)  # newest year, 2025
    app.handle_key("right")  # already the newest
    assert app.tabs[5].period_id() == "2025"
    app.handle_key("left")
    assert app.tabs[5].period_id() == "2024" and " 2024 " in render(app)
    assert app.current == 5


def test_mouse_events_are_ignored(tmp_path):
    app = build_app(None, ExportHistory(lambda: load_plays(tmp_path)))

    app.show(4)
    app.handle_key(("mouse press", 4, 10, 5))
    assert app.current == 4


def test_tops_over_all_years(plays):
    result = tops(plays)

    assert result.total_minutes == 14
    assert result.top_artists == [("Artist Two", 9), ("Artist One", 5)]
    assert result.top_tracks[0] == ("Song B", "Artist Two", 6)
    assert result.last_play == datetime(2025, 1, 1, 0, 30, tzinfo=KYIV)


def test_root_takes_keys_while_a_popup_without_selectable_widgets_is_open(tmp_path):
    app = build_app(None, ExportHistory(lambda: load_plays(tmp_path)))
    app.show(4)

    app.handle_key("?")
    assert app.frame.popup_open and app.frame.selectable()  # else MainLoop drops the keys
    app.frame.keypress((120, 40), "esc")
    assert not app.frame.popup_open


def test_wrapped_by_year_matches_wrapped_for_each_year(plays):
    assert wrapped_by_year(plays) == {year: wrapped(plays, year) for year in years(plays)}
