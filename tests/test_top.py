from py_spot_analyzer.spotify import Genres, SpotifyClient, Track, count_genres
from py_spot_analyzer.ui import ExportHistory, build_app

def render(app, size=(120, 40)) -> str:
    return "\n".join(line.decode() for line in app.frame.render(size).text)


def test_top_artists_asks_for_50_in_the_given_range(top_sp):
    assert SpotifyClient(sp=top_sp).top_artists("medium_term") == ["Artist One", "Artist Two", "Artist Three"]
    assert top_sp.calls == [("top_artists", {"limit": 50, "time_range": "medium_term"})]


def test_top_tracks_joins_all_artists(top_sp):
    assert SpotifyClient(sp=top_sp).top_tracks("medium_term") == [
        Track("Song A", "Artist One, Guest"),
        Track("Song B", "Artist Two"),
    ]


def test_count_genres_counts_artists_per_genre_most_first():
    artists = [
        {"genres": ["techno", "ambient"]},
        {"genres": ["techno", "techno"]},  # a repeated genre counts once per artist
        {"genres": []},
        {},
    ]
    assert count_genres(artists) == Genres(
        counts=[("techno", 2), ("ambient", 1)], artists=4, without_genre=2
    )


def fake_export():
    from pathlib import Path
    from zoneinfo import ZoneInfo

    from py_spot_analyzer.export import load_plays

    root = Path(__file__).parent / "fixtures" / "streaming_history"
    return ExportHistory(lambda: load_plays(root, tz=ZoneInfo("Europe/Kyiv")))


def test_too_small_window_asks_for_a_bigger_one(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), ExportHistory(lambda: []))
    app.show(1)

    assert "Make the window bigger" in render(app, (99, 30))
    assert "Make the window bigger" not in render(app, (100, 30))


def test_click_on_sidebar_opens_the_tab(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), ExportHistory(lambda: []))
    app.show(1)
    screen = render(app).splitlines()
    row = next(i for i, line in enumerate(screen) if "Top tracks" in line and line.startswith("│"))

    app.frame.mouse_event((120, 40), "mouse press", 1, 5, row, True)
    assert app.current == 2


def test_genres_and_top_artists_share_one_api_call_per_period(top_sp):
    client = SpotifyClient(sp=top_sp)

    client.top_artists("short_term")
    client.top_genres("short_term")
    assert top_sp.calls == [("top_artists", {"limit": 50, "time_range": "short_term"})]


def test_warm_fills_every_period_without_changing_the_shown_one(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), fake_export())
    tab = app.tabs[1]

    tab.warm()
    assert tab.period == "m" and set(tab.cache) == {"s", "m", "l", "a"}
    app.show(1)
    app.handle_key("left")
    assert len(top_sp.calls) == 3  # s, m, l once each; showing them asks nothing more


def test_top_tabs_start_on_6_months_and_left_right_move_the_period(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), ExportHistory(lambda: []))

    app.show(1)
    assert "1.  Artist One" in render(app) and "Artist Short" not in render(app)

    app.handle_key("left")
    assert "1.  Artist Short" in render(app)
    app.handle_key("left")  # already the first period
    assert app.tabs[1].period == "s"

    app.handle_key("right")
    app.handle_key("right")
    assert app.tabs[1].period == "l" and "No data for this period." in render(app)

    app.handle_key("left")
    assert "1.  Artist One" in render(app) and app.current == 1

    app.show(2)  # each Top tab keeps its own period
    assert "Song A — Artist One, Guest" in render(app)
    assert [call[1]["time_range"] for call in top_sp.calls] == [
        "medium_term", "short_term", "long_term", "medium_term"  # a period seen before is not asked again
    ]


def test_genres_tab_shows_counts_and_artists_without_genre(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), ExportHistory(lambda: []))

    app.show(3)
    screen = render(app)
    assert "From your top 3 artists; 1 of them have no genre." in screen
    assert screen.index("techno") < screen.index("ambient")
    assert "2 artists" in screen

    app.handle_key("left")  # 4 weeks: Artist Short has no genres
    assert "No data for this period." in render(app)


def test_top_tabs_all_time_comes_from_the_export(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), fake_export())

    app.show(1)
    app.handle_key("right")
    app.handle_key("right")
    screen = render(app)
    assert app.tabs[1].period == "a" and "until 01.01.2025" in screen
    assert screen.index("Artist Two") < screen.index("Artist One") and "9 min" in screen

    app.show(2)
    app.handle_key("right")
    app.handle_key("right")
    assert "Song B — Artist Two" in render(app) and "6 min" in render(app)
    assert all(call[1]["time_range"] != "a" for call in top_sp.calls)  # no API call for All time


def test_genres_tab_has_no_all_time(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), fake_export())

    app.show(3)
    assert "All time" not in render(app)
    app.handle_key("right")
    app.handle_key("right")  # stops at 1 year
    assert app.tabs[3].period == "l"


def test_all_time_without_export_shows_the_error(top_sp, tmp_path):
    from py_spot_analyzer.export import load_plays

    app = build_app(SpotifyClient(sp=top_sp), ExportHistory(lambda: load_plays(tmp_path)))

    app.show(1)
    app.handle_key("right")
    app.handle_key("right")
    assert "No export loaded" in render(app)


def test_click_on_a_period_chip(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), ExportHistory(lambda: []))
    app.show(1)
    screen = render(app).splitlines()
    row = next(i for i, line in enumerate(screen) if "4 weeks" in line)

    app.frame.mouse_event((120, 40), "mouse press", 1, screen[row].index("4 weeks"), row, True)
    assert "1.  Artist Short" in render(app)
    assert [call[1]["time_range"] for call in top_sp.calls] == ["medium_term", "short_term"]


def test_footer_shows_only_the_basic_keys(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), ExportHistory(lambda: []))
    app.show(1)

    footer = render(app).splitlines()[-1]
    assert footer.split() == ["↑↓", "switch", "←→", "period", "PgUp", "PgDn", "scroll", "?", "help", "q", "quit"]
