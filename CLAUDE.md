# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Personal project: a console (urwid) app that shows statistics about the user's own Spotify account, with the goal of "Spotify Wrapped"-like insights. v1.1 has six tabs: Overview, Top artists, Top tracks, Genres (Web API) and Listening time, Wrapped (data export); the README "Features" table is the scope. Ideas outside it go to the README "Later" list.

## Commands

Managed with uv (`pyproject.toml` + committed `uv.lock`, Python `>=3.12`, build backend `uv_build`).

```bash
uv sync                                        # install dependencies (incl. dev group: pytest)
uv run py-spot-analyzer                        # run the app (q / Q quits); asks for credentials if .env is missing
uv run python -m py_spot_analyzer.env_setup    # rewrite .env interactively
uv run py-spot-analyzer --demo                 # invented account and export (demo.py), no login
uv run python scripts/screenshots.py           # README screenshots (docs/screenshots/*.svg) from the demo data
uv run pytest                                  # tests
uv run pytest tests/test_x.py::test_name       # a single test
```

No linter or formatter is configured. The UI can be checked without a terminal: build `build_app(fake_client)`, call `show(i)` / `handle_key(key)` (without a running loop, `show` loads synchronously), then read `app.frame.render((cols, rows)).text` (at least 100x30, else it shows the size message); popups take keys via `app.frame.keypress(size, key)` and clicks via `app.frame.mouse_event(...)`.

## Architecture

Package `src/py_spot_analyzer/` (entry point `py-spot-analyzer` → `main:main`); always run from the repo root:

- `main.py` — entry. If `.env` is missing in the current directory it runs `env_setup()` first. It calls `SpotifyClient.login()` **before** the UI starts, because a missing/out-of-scope token opens a browser login that would break the urwid screen.
- `spotify.py` — `SpotifyClient` wraps `spotipy` with `SpotifyOAuth`. Credentials come from `.env` via `python-dotenv`: `SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET`, `SPOTIPY_REDIRECT_URI` (must be a `127.0.0.1` loopback URI with a port; Spotify rejects `localhost`). `SCOPES` holds every scope v1.0 needs; changing it makes spotipy discard the cached token and log in again. Statistics logic lives here as pure functions/dataclasses (e.g. `count_playlists`, `count_genres`, `Overview`) so it can be tested; `TIME_RANGES` maps the `s`/`m`/`l` keys to Spotify's `short_term`/`medium_term`/`long_term` (the API has no longer period; the `a` = All time period of the Top artists/tracks tabs comes from the export via `export.tops`, see `TopTab` in `ui.py`); `SpotifyClient(sp=fake)` accepts a fake `spotipy.Spotify`.
- `ui/` — urwid UI. `app.py`: `App` owns the frame (header status line, left `Sidebar`, a rounded `Card` with the tab content, footer key hints) and `Root`, the top widget: it enforces the 100x30 minimum, routes keys (scroll keys to the content, the rest to `App.handle_key`), shows popups (`?` help, `p` period picker) and must stay `selectable()` or MainLoop drops keys while a popup is open. In the real loop a tab loads in a worker thread (spinner via alarms) and hands its result back with `loop.call_from_thread` (never touch widgets off the loop thread); headless (`loop is None`) it loads synchronously. `tabs.py`: each screen is a `Tab` subclass with `load()`, `view(data)`, optional `keypress(key)` (True = reload), `hints()`, `status()` and the period API (`period_choices`, `period_id`, `select_period`). `widgets.py`: cards, stat cards, `GridFlow`, `ScrollBar` lists, bars, clickable chips, sidebar. `charts.py`: block-character bars. `theme.py`: palette (16-colour + `#rrggbb` high colours on the terminal default background, viridis-like gradient `g0`..`g6`); urwid detects colours itself but ignores COLORTERM, so `terminal_colors()` forces true colour only when COLORTERM says so. `build_app()` in `ui/__init__.py` defines the tab list. Keys (only these, the user wants a minimal set): `↑↓` tabs, `←→` periods (`App.step_period` over `period_choices()`), PgUp/PgDn scroll, `?`, `q`, plus `r` on an error; mouse on the sidebar, period chips and the export DropDown (MainLoop `pop_ups=True`). `App.notify` shows a short message in the footer (urwid `Notifications`; no timeout headless). `share_table` is a urwid `Table` inside `WidgetDisable`, so it never takes the focus or PgUp/PgDn; `sortable_table` sorts on a header click and sits in `MouseOnly` (clicks pass, keys and focus do not). Listening time and Wrapped share one `ExportPeriod` (a year or All time, newest year first); `App.show` reloads a tab whose `loaded_period` differs from its current `period_id()`.
- `export.py` — reads the Extended streaming history from `data/` (any `Streaming_History_*.json` below it): music plays only, exact duplicates dropped, UTC `ts` converted to local time. Pure functions (`minutes_per_year`, `listening` = when, `wrapped` = what and how: tops, albums, skips = plays under 30 s, shuffle/offline share of minutes, devices via `device_family` (groups the raw `platform` text by OS), countries), `discovery_by_period` (new artists = first play of 30 s or more, daily and single-artist streaks; needs all plays in time order, so it computes every period at once and `WrappedTab` keeps the result). Rows are decoded with `msgspec` into frozen Structs (only the fields the app reads; equal Structs = duplicate rows), about 2 s for 400k rows. In `ui.py`, one `ExportHistory` loads the plays once and the Listening time and Wrapped tabs share it; `main()` calls `history.preload()` so the load runs in a background thread during the login and the API tabs. The real export format differs from Spotify's PDF; see the module docstring.
- `demo.py` — `--demo`: `DemoSpotify` (a fake `spotipy.Spotify`) and `demo_plays()` (about 50k plays from a fixed seed, names made of random word pairs). `scripts/screenshots.py` renders the tabs headless and writes the canvas as SVG; regenerate the screenshots after a UI change.
- `ui/app.py` starts the first loads from an alarm inside the running loop: a worker that finishes before `loop.run()` cannot use `call_from_thread`.
- `env_setup.py` — prompts for the three credentials and writes `.env`.

Tests (`tests/`) use only hand-written fake data in `tests/fixtures/` (including a fake export in `tests/fixtures/streaming_history/`) and a `FakeSpotify` in `conftest.py` — never real account data. They cover the statistics logic and a few headless screen checks.

Runtime files in the working directory (git-ignored): `.env` (credentials), `.cache` (spotipy's OAuth token cache) and `data/` (the private data export). All three are resolved relative to the current directory, so always run from the repo root.
