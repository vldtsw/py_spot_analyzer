# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Personal project: a console (urwid) app that shows statistics about the user's own Spotify account, with the goal of "Spotify Wrapped"-like insights. v1.0 has six tabs: Overview, Top artists, Top tracks, Genres (Web API) and Listening time, Wrapped (data export). The agreed v1.0 scope (features, uv migration, tests) is the "Roadmap: v1.0" section in `README.md`; anything not listed there is out of scope for v1.0.

## Commands

Managed with uv (`pyproject.toml` + committed `uv.lock`, Python `>=3.12`, build backend `uv_build`).

```bash
uv sync                                        # install dependencies (incl. dev group: pytest)
uv run py-spot-analyzer                        # run the app (q / Q quits); asks for credentials if .env is missing
uv run python -m py_spot_analyzer.env_setup    # rewrite .env interactively
uv run pytest                                  # tests
uv run pytest tests/test_x.py::test_name       # a single test
```

No linter or formatter is configured. The UI can be checked without a terminal: build `build_app(fake_client)`, call `show(i)` / `handle_key(key)` (without a running loop, `show` loads synchronously), then read `app.frame.render((cols, rows)).text`.

## Architecture

Package `src/py_spot_analyzer/` (entry point `py-spot-analyzer` → `main:main`); always run from the repo root:

- `main.py` — entry. If `.env` is missing in the current directory it runs `env_setup()` first. It calls `SpotifyClient.login()` **before** the UI starts, because a missing/out-of-scope token opens a browser login that would break the urwid screen.
- `spotify.py` — `SpotifyClient` wraps `spotipy` with `SpotifyOAuth`. Credentials come from `.env` via `python-dotenv`: `SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET`, `SPOTIPY_REDIRECT_URI` (must be a `127.0.0.1` loopback URI with a port; Spotify rejects `localhost`). `SCOPES` holds every scope v1.0 needs; changing it makes spotipy discard the cached token and log in again. Statistics logic lives here as pure functions/dataclasses (e.g. `count_playlists`, `count_genres`, `Overview`) so it can be tested; `TIME_RANGES` maps the `s`/`m`/`l` keys to Spotify's `short_term`/`medium_term`/`long_term` (the API has no longer period; the `a` = All time period of the Top artists/tracks tabs comes from the export via `export.tops`, see `TopTab` in `ui.py`); `SpotifyClient(sp=fake)` accepts a fake `spotipy.Spotify`.
- `ui.py` — `App` owns the urwid `Frame` (title, tab bar, body, footer) and `MainLoop`. Each screen is a `Tab` subclass with `load()` (blocking API call, may raise), `view(data)` (returns a widget) and optional `keypress(key)` (return True to reload). `App` loads a tab lazily on first open (shows "Loading…" via a 0-second alarm first), caches the result in memory, and shows any exception in the tab with `r` to retry. Keys: `1`–`6`, `Tab`/`Shift+Tab` or `→`/`←`, `q`. `build_app()` defines the tab list; a new feature is a client method + a `Tab` subclass registered there.
- `export.py` — reads the Extended streaming history from `data/` (any `Streaming_History_*.json` below it): music plays only, exact duplicates dropped, UTC `ts` converted to local time. Pure functions (`minutes_per_year`, `wrapped`). Rows are decoded with `msgspec` into frozen Structs (only the fields the app reads; equal Structs = duplicate rows), about 2 s for 400k rows. In `ui.py`, one `ExportHistory` loads the plays once and the Listening time and Wrapped tabs share it; `main()` calls `history.preload()` so the load runs in a background thread during the login and the API tabs. The real export format differs from Spotify's PDF; see the module docstring.
- `env_setup.py` — prompts for the three credentials and writes `.env`.

Tests (`tests/`) use only hand-written fake data in `tests/fixtures/` (including a fake export in `tests/fixtures/streaming_history/`) and a `FakeSpotify` in `conftest.py` — never real account data. They cover the statistics logic and a few headless screen checks.

Runtime files in the working directory (git-ignored): `.env` (credentials), `.cache` (spotipy's OAuth token cache) and `data/` (the private data export). All three are resolved relative to the current directory, so always run from the repo root.
