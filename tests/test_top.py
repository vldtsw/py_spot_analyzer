from py_spot_analyzer.spotify import Genres, SpotifyClient, Track, count_genres
from py_spot_analyzer.ui import ExportHistory, build_app

def render(app, size=(80, 30)) -> str:
    return "\n".join(line.decode() for line in app.frame.render(size).text)


def test_top_artists_asks_for_50_in_the_given_range(top_sp):
    assert SpotifyClient(sp=top_sp).top_artists("medium_term") == ["Artist One", "Artist Two", "Artist Three"]
    assert top_sp.calls == [("top_artists", {"limit": 50, "time_range": "medium_term"})]


def test_top_tracks_joins_all_artists(top_sp):
    assert SpotifyClient(sp=top_sp).top_tracks("medium_term") == [
        Track("Song A", "Artist One, Guest"),
        Track("Song B", "Artist Two"),
    ]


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


def test_genres_tab_shows_counts_and_artists_without_genre(top_sp):
    app = build_app(SpotifyClient(sp=top_sp), ExportHistory(lambda: []))

    app.show(3)
    screen = render(app)
    assert "From your top 3 artists; 1 of them have no genre." in screen
    assert screen.index("techno") < screen.index("ambient")
    assert "2 artists" in screen

    app.handle_key("s")  # Artist Short has no genres
    assert "No data for this period." in render(app)
