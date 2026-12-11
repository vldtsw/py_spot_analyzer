from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from py_spot_analyzer.spotify import RecentPlay, SpotifyClient, Track, parse_recent
from py_spot_analyzer.ui import ExportHistory, build_app

KYIV = ZoneInfo("Europe/Kyiv")


def render(app, size=(80, 30)) -> str:
    return "\n".join(line.decode() for line in app.frame.render(size).text)


def test_top_artists_asks_for_50_in_the_given_range(top_sp):
    assert SpotifyClient(sp=top_sp).top_artists("medium_term") == ["Artist One", "Artist Two"]
    assert top_sp.calls == [("top_artists", {"limit": 50, "time_range": "medium_term"})]


def test_top_tracks_joins_all_artists(top_sp):
    assert SpotifyClient(sp=top_sp).top_tracks("medium_term") == [
        Track("Song A", "Artist One, Guest"),
        Track("Song B", "Artist Two"),
    ]


def test_parse_recent_newest_first_in_local_time(top_sp):
    plays = parse_recent(top_sp.fixture["recently_played"]["items"], tz=KYIV)

    assert plays == [
        RecentPlay(datetime(2025, 6, 2, 0, 30, tzinfo=KYIV), Track("Song A", "Artist One")),
        RecentPlay(datetime(2025, 6, 1, 12, 0, 0, 123000, tzinfo=KYIV), Track("Song B", "Artist Two")),
    ]
    assert plays[0].played_at.utcoffset() == datetime(2025, 6, 1, tzinfo=KYIV).utcoffset()


def test_recently_played_asks_for_50(top_sp):
    assert len(SpotifyClient(sp=top_sp).recently_played()) == 2
    assert top_sp.calls == [("recently_played", {"limit": 50})]


def test_top_tabs_start_on_6_months_and_switch_with_s_m_l(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), ExportHistory(lambda: []))

    app.show(1)
    assert "1.  Artist One" in render(app) and "Artist Short" not in render(app)

    app.handle_key("s")
    assert "1.  Artist Short" in render(app)

    app.handle_key("l")
    assert "No data for this period." in render(app)

    app.show(2)  # each tab keeps its own period
    assert "Song A — Artist One, Guest" in render(app)
    assert [call[1]["time_range"] for call in top_sp.calls] == [
        "medium_term", "short_term", "long_term", "medium_term"
    ]


def test_recently_played_tab_lists_plays_newest_first(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), ExportHistory(lambda: []))

    app.show(3)
    screen = render(app)
    assert screen.index("Song A") < screen.index("Song B")
    expected = datetime(2025, 6, 1, 21, 30, tzinfo=UTC).astimezone().strftime("%d.%m %H:%M")
    assert expected in screen
