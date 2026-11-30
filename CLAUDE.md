# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Personal project: a console (urwid) app that shows statistics about the user's own Spotify account, with the goal of "Spotify Wrapped"-like insights. Today it shows only the account name and the number of liked tracks. The agreed v1.0 scope (features, uv migration, tests) is the "Roadmap: v1.0" section in `README.md`; anything not listed there is out of scope for v1.0.

## Commands

Managed with uv (`pyproject.toml` + committed `uv.lock`, Python `>=3.12`, build backend `uv_build`).

```bash
uv sync                                        # install dependencies (incl. dev group: pytest)
uv run py-spot-analyzer                        # run the app (q / Q quits); asks for credentials if .env is missing
uv run python -m py_spot_analyzer.env_setup    # rewrite .env interactively
uv run pytest                                  # tests (tests/ — none yet)
uv run pytest tests/test_x.py::test_name       # a single test
```

No linter or formatter is configured. The UI can be checked without a terminal by rendering the frame: `UI().frame.render((cols, rows)).text`.

## Architecture

Package `src/py_spot_analyzer/` (entry point `py-spot-analyzer` → `main:main`); always run from the repo root:

- `main.py` — entry. If `.env` is missing in the current directory it runs `env_setup()` first, then builds `SpotifyClient` and `AppUI`.
- `spotify.py` — `SpotifyClient` wraps `spotipy` with `SpotifyOAuth`. Credentials come from `.env` via `python-dotenv`: `SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET`, `SPOTIPY_REDIRECT_URI`. The OAuth scope is only `user-library-read`; any new endpoint that needs another scope must add it here.
- `ui.py` — two layers:
  - `UI` builds the urwid widget tree (header, two-column `Pile` of labels/values, `ListBox`, `Frame`) and owns the `MainLoop`.
  - `AppUI` is the glue: it fetches all data from the client once, pushes it into `UI` via `update_account_info()`, then starts the loop. Adding a statistic means: a client method in `spotify.py`, a label + value widget in `UI`, and a fetch/update call in `AppUI.run()`.
- `env_setup.py` — prompts for the three credentials and writes `.env`.

Runtime files in the working directory (git-ignored): `.env` (credentials) and `.cache` (spotipy's OAuth token cache). Both are resolved relative to the current directory, so always run from the repo root.
