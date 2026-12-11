## Spotify Profile Analyzer

Dive into your Spotify listening habits with this Python-based analyzer! Gain insights into your music preferences and discover hidden trends, just like your annual Spotify Wrapped. This project provides a console-based interface (powered by the urwid library) to analyze your Spotify data, offering unique perspectives on your musical journey.

A personal tool: it reads only your own account.

### Status

Version 1.0: all six tabs of the roadmap below work. Tabs 1–4 read the Spotify Web API; tabs 5–6 read your data export.

### Requirements

- A Spotify account with **Premium**. Since March 2026, Spotify requires Premium for the owner of a development-mode app.
- A Spotify app from the [developer dashboard](https://developer.spotify.com/dashboard) (Client ID, Client Secret, Redirect URI).
- [uv](https://docs.astral.sh/uv/getting-started/installation/). It also installs Python 3.12+ when needed.

### Installation

1. **Clone the Repository:** Run `git clone git@github.com:vldtsw/py_spot_analyzer.git`.
2. **Install Dependencies:** In the project directory (`cd py_spot_analyzer`), run `uv sync`.
3. **Environment Variables Setup:** The app asks for the Client ID, Client Secret and Redirect URI on the first start, when `.env` is missing, and writes them to `.env`.
   - Use the Redirect URI `http://127.0.0.1:8989/login`, both in the developer dashboard and in `.env`. Since 27 November 2025, Spotify rejects `localhost` and HTTP redirect URIs, except for the loopback IP `127.0.0.1` ([Spotify docs](https://developer.spotify.com/documentation/web-api/concepts/redirect_uri)).
4. **Run the Application:** Run `uv run py-spot-analyzer` from the project directory. Press `q` to quit.

On the first run, a browser opens for the Spotify login. The login token is saved in `.cache` in the project directory.

### Usage

The window must be at least 100×30 characters. The menu is on the left; the current tab is on the right, with its periods as buttons at the top.

| Key | Action |
| --- | --- |
| `↑` / `↓` | Previous / next tab |
| `1`–`6` | Open a tab directly |
| `Tab` / `Shift+Tab` | Next / previous tab (same as `↓` / `↑`) |
| `←` / `→` | Previous / next period: the buttons at the top of Top artists, Top tracks, Genres and Wrapped |
| `p` | Pick a period from a list (`↑` / `↓` and `Enter` in the list) |
| `s` / `m` / `l` / `a` | Top artists and Top tracks: last 4 weeks / 6 months / 1 year / all time (`a` needs the data export; Genres has no all time). Starts on 6 months. |
| `[` / `]` | Wrapped: older / newer year. Starts on the newest year. |
| `PgUp` / `PgDn`, `Home` / `End` | Scroll a long list |
| `r` | Retry a tab that shows an error |
| `?` | Show all keys |
| `Esc` / `q` | Close a popup |
| `q` | Quit |

Mouse: click a menu item or a period button; the wheel scrolls.

The app loads all tabs and all their periods in the background right after the start, so switching tabs and periods is instant after a few seconds. It reads the data export in the background too (about 2 seconds for 400,000 plays). Each tab keeps its scroll position until you quit.

### Roadmap: v1.0

v1.0 is a fixed list. Anything else goes to "Later".

**Setup**

- Move from Poetry to `uv`, with a `src/py_spot_analyzer/` package and a `py-spot-analyzer` command. (done)
- Python `>=3.12`. (done)
- `pytest` tests for the statistics code (fake Spotify responses, no live calls). (done)

**Features from the Spotify Web API**

1. **Overview:** account name, liked tracks, saved albums, followed artists, playlists. (done)
2. **Top artists:** up to 50, for the last 4 weeks, 6 months or 1 year (`s`/`m`/`l`). (done) With a data export, also **All time** (`a`): ranked by time played over the whole export, so it ends on the export date. The Web API has no longer period.
3. **Top tracks:** up to 50, for the same periods. (done)
4. **Genres:** the genres of your top 50 artists, for the same periods, with the number of artists per genre. Spotify marks artist genres as deprecated, so some artists have none; the tab shows how many. (done)

**Features from your Spotify data export (optional)**

The Web API has no listening time and no full history. These features read your **Extended streaming history** from `data/` (see [Getting your Spotify data export](#getting-your-spotify-data-export)). Without an export, they show "No export loaded".

5. **Listening time:** minutes listened per year, over the whole account lifetime. (done)
6. **Your Wrapped:** the top artists and tracks by time played, for a year you choose (`[`/`]` changes the year). (done)

### Getting your Spotify data export

Features 5 and 6 need the **Extended streaming history** package. It covers your whole account lifetime. The "Account data" package is not enough, because its streaming history covers only the past year.

1. Log in at spotify.com and open the [Account Privacy](https://www.spotify.com/account/privacy/) page.
2. In the **Download your data** tool, select **Extended streaming history**. Spotify offers three packages (Account data, Extended streaming history, Technical log information). You can request them separately or all at once.
3. Wait for Spotify to deliver the data. Spotify's support pages do not state the delivery time. Third-party reports say it can take up to 30 days, so request it early.
4. Unzip the ZIP file into `data/` in the project directory. A subfolder is fine (for example `data/Spotify Extended Streaming History/`): the app reads every `Streaming_History_*.json` file under `data/`. The ZIP also contains a "Read Me First" PDF that describes each field.

How the app counts:

- Music only. Podcast episodes and audiobooks are left out.
- Time is the `ms_played` of each play, so short and skipped plays count only with the time you really listened.
- Years are in the local time of your computer. Spotify stores UTC, so a play near midnight on 31 December can move to the next year.
- Exact duplicate rows in the export (the same values in every field the app reads: time, track, artist, play time, start and end reason) are counted once.

The real files differ a little from the PDF: `ts` looks like `2019-08-28T16:56:17Z`, the IP field is `ip_addr`, and there are `audiobook_*` fields.

`data/` is git-ignored, because the export contains private data (for example, IP addresses and your full listening history). If the tool does not work for you, you can also ask privacy@spotify.com for the data.

Sources: [Data rights and privacy settings](https://support.spotify.com/us/article/data-rights-and-privacy-settings/), [Understanding my data](https://support.spotify.com/us/article/understanding-your-data/).

### Later (not in v1.0)

- Listening by hour or weekday.
- A background job that saves recently played tracks to build your own history.
