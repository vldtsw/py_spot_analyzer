from py_spot_analyzer.spotify import Overview, SpotifyClient, count_playlists


def test_count_playlists_splits_own_and_followed():
    playlists = [
        {"owner": {"id": "me"}},
        {"owner": {"id": "spotify"}},
        {"owner": {"id": "me"}},
    ]
    assert count_playlists(playlists, "me") == (2, 1)


def test_count_playlists_empty():
    assert count_playlists([], "me") == (0, 0)


def test_get_overview_reads_totals_and_all_playlist_pages(overview_sp):
    overview = SpotifyClient(sp=overview_sp).get_overview()

    assert overview == Overview(
        account_name="Fake User",
        liked_tracks=849,
        saved_albums=42,
        followed_artists=17,
        own_playlists=2,
        followed_playlists=2,
    )


def test_get_overview_falls_back_to_user_id_without_display_name(overview_sp):
    overview_sp.fixture["current_user"]["display_name"] = None

    assert SpotifyClient(sp=overview_sp).get_overview().account_name == "fake_user"
