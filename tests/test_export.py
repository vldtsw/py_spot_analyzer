from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from py_spot_analyzer.export import (
    NoExportError,
    Play,
    Wrapped,
    device_family,
    discovery_by_period,
    find_history_files,
    listening,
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
    # 10 rows: 1 exact duplicate, 1 podcast episode, 1 audiobook.
    assert len(plays) == 7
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
        top_albums=[("Album Two", "Artist Two", 6), ("Album One", "Artist One", 5)],
        plays=5,
        skips=1,  # the 10 s play of Song B
        shuffle_minutes=6,  # 2 + 4 min
        offline_minutes=4,
        devices=[("Android", 6), ("Linux", 5)],
        countries=[("UA", 6), ("ZZ", 5)],
    )


def test_device_family_groups_the_raw_platform_text():
    assert device_family("Android OS 11 API 30 (Google, Pixel 4a)") == device_family("android") == "Android"
    assert device_family("Linux Ubuntu Core 18 (snap package) [x86-64 0]") == "Linux"
    assert device_family("web_player windows 10;firefox 94.0;desktop") == "Web player"
    assert device_family("Windows 10 (10.0.17763; x64)") == "Windows"
    assert device_family("iOS 17.1 (iPhone15,2)") == "iOS"
    assert device_family("OS X 14.1.0 [arm 2]") == "macOS"
    assert device_family("Partner google cast;Onkyo_TX-NR686;;4.1.5") == "Speakers and TV"
    assert device_family(None) == "Other"


def test_wrapped_limits_to_top_n(plays):
    result = wrapped(plays, 2024, top_n=1)
    assert result.top_artists == [("Artist Two", 6)]
    assert len(result.top_tracks) == 1


def render(app, size=(120, 40)) -> str:
    return "\n".join(line.decode() for line in app.frame.render(size).text)


def test_export_tabs_share_one_period_that_starts_on_the_newest_year():
    app = build_app(None, ExportHistory(lambda: load_plays(EXPORT, tz=KYIV)))

    app.show(5)  # Wrapped
    assert app.tabs[5].period_id() == "2025" and "Song B" in render(app)

    app.handle_key("left")
    assert app.tabs[5].period_id() == "2024" and "Song A (Remastered)" in render(app)

    app.show(4)  # Listening time shows the same year
    assert app.tabs[4].period_id() == "2024" and "Minutes per month" in render(app)

    app.handle_key("left")
    app.handle_key("left")  # 2023, then All time (one step past the oldest year)
    assert app.tabs[4].period_id() == "all" and "Minutes per year" in render(app)
    app.handle_key("left")  # already the first choice
    assert app.tabs[4].period_id() == "all"

    app.show(5)  # Wrapped follows: it loads All time when it is shown again
    assert "All time" in render(app) and "14" in render(app)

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


def test_listening_for_a_year_counts_months_days_and_weekday_hours(plays):
    result = listening(plays, 2024)

    assert result.total_minutes == 11
    assert result.columns[:4] == [("Jan", 0), ("Feb", 0), ("Mar", 11), ("Apr", 0)]
    assert result.first_day == date(2024, 1, 1)
    assert result.daily[59:64] == [0, 3, 2, 4, 2]  # 29 Feb (leap year), then 1-4 March
    assert len(result.daily) == 64  # until the last play, 4 March
    assert result.active_days == 4
    assert result.busiest_hour == 12
    assert result.busiest_weekday == 6  # Sunday 3 March: 4 min


def test_listening_all_time_has_a_column_per_year(plays):
    result = listening(plays, None)

    assert result.columns == [("2023", 1), ("2024", 11), ("2025", 2)]
    assert result.first_day == date(2023, 6, 1)
    assert sum(sum(day) for day in result.heatmap) == result.total_minutes == 14


def test_listening_without_plays():
    result = listening([], 2024)

    assert result.total_minutes == 0 and result.daily == [] and result.busiest_hour is None


def test_wrapped_tab_shows_habits_devices_and_countries():
    app = build_app(None, ExportHistory(lambda: load_plays(EXPORT, tz=KYIV)))
    app.show(5)
    app.handle_key("left")  # 2024

    screen = render(app, (120, 120))
    for text in ("20%", "Skipped", "55%", "Shuffle", "36%", "Offline", "Album Two — Artist Two"):
        assert text in screen
    assert screen.index("Android") < screen.index("Linux")  # devices, most minutes first
    assert "UA" in screen and "Unknown" in screen  # ZZ is the export's code for an unknown country


def test_left_at_the_first_period_shows_a_notice():
    app = build_app(None, ExportHistory(lambda: load_plays(EXPORT, tz=KYIV)))
    app.show(5)
    for _ in range(4):  # 2025 -> 2024 -> 2023 -> All time, then one more
        app.handle_key("left")

    assert "All time is the first period" in render(app).splitlines()[-1]


def test_footer_tells_once_when_the_export_is_loaded():
    app = build_app(None, ExportHistory(lambda: load_plays(EXPORT, tz=KYIV)))
    app.show(4)

    assert "Export loaded: 7 plays" in render(app).splitlines()[-1]


def test_discovery_new_artists_and_streaks_per_year(plays):
    found = discovery_by_period(plays)

    assert found[2023].new_artists == 1  # Artist Two, the first play of the export
    assert found[2024].new_artists == 1 and found[2024].columns[2] == ("Mar", 1)
    assert found[2024].top_new == [("Artist One", date(2024, 3, 1), 5)]
    assert (found[2024].daily_streak, found[2024].daily_streak_start) == (4, date(2024, 3, 1))
    # Artist Two on 3 March, 4 March and 1 January 2025; the 10 s play between does not count.
    assert (found[2024].artist_streak, found[2024].artist_streak_artist) == (3, "Artist Two")
    assert found[2025].new_artists == 0 and found[2025].daily_streak == 1


def test_discovery_all_time_counts_new_artists_per_year(plays):
    found = discovery_by_period(plays)[None]

    assert found.columns == [("2023", 1), ("2024", 1), ("2025", 0)]
    assert found.new_artists == 2 and found.daily_streak == 4
    assert [artist for artist, _, _ in found.top_new] == ["Artist Two", "Artist One"]


def test_discovery_skips_do_not_discover_an_artist():
    play = Play(datetime(2024, 1, 1, 12), 10_000, "spotify:track:x", "Skipped Artist", "Song")

    assert discovery_by_period([play])[2024].new_artists == 0


def test_wrapped_tab_shows_discovery_and_the_first_year_note():
    app = build_app(None, ExportHistory(lambda: load_plays(EXPORT, tz=KYIV)))
    app.show(5)
    app.handle_key("left")
    app.handle_key("left")  # 2023, the first year of the export

    screen = render(app, (120, 120))
    assert "Discovery" in screen and "Most played new artists" in screen
    assert "Your export starts on 01.06.2023, so every artist of 2023 is new." in screen
