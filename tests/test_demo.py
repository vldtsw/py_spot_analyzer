from datetime import datetime

from py_spot_analyzer.demo import FIRST_DAY, FIRST_WORDS, LAST_DAY, DemoSpotify, demo_plays
from py_spot_analyzer.spotify import SpotifyClient
from py_spot_analyzer.ui import ExportHistory, build_app


def test_demo_plays_are_the_same_on_every_run_and_inside_the_demo_dates():
    first, second = demo_plays(), demo_plays()

    assert first == second and len(first) > 10_000
    assert datetime(FIRST_DAY.year, FIRST_DAY.month, FIRST_DAY.day) <= min(p.played_at for p in first)
    assert max(p.played_at for p in first).date() <= LAST_DAY
    assert all(play.artist.split()[0] in FIRST_WORDS for play in first[:500])  # invented names only


def test_every_tab_shows_demo_data_without_an_error():
    app = build_app(SpotifyClient(sp=DemoSpotify()), ExportHistory(demo_plays))

    for index in range(len(app.tabs)):
        app.show(index)
        assert index in app.data, app.errors.get(index)
    screen = "\n".join(line.decode() for line in app.frame.render((120, 40)).text)
    assert "Demo listener" in screen and "export 14.03.2022–30.11.2025" in screen
