# Spotify Profile Analyzer

Your own Spotify statistics in the terminal, like Spotify Wrapped but for any year and for your whole account lifetime. A console app built with [urwid](https://urwid.org): a sidebar menu, rounded cards, gradient bar charts, a listening heatmap and mouse support.

A personal tool: it reads only your own account and your own data export.

![Listening time](docs/screenshots/listening-time.svg)

**Try it without an account:** `uv run py-spot-analyzer --demo` shows invented data. It needs no login and no export. All screenshots here come from the demo.

## Features

Version 1.1. Six tabs: Overview, Top artists, Top tracks and Genres read the Spotify Web API; Listening time and Wrapped read your [data export](#getting-your-spotify-data-export).

| Tab | What it shows | Periods |
| --- | --- | --- |
| **Overview** | Liked tracks, saved albums, followed artists, own and followed playlists | – |
| **Top artists** | Your top 50 artists | 4 weeks, 6 months, 1 year; All time from the export, by minutes |
| **Top tracks** | Your top 50 tracks | the same |
| **Genres** | The genres of your top 50 artists, with the number of artists per genre | 4 weeks, 6 months, 1 year |
| **Listening time** | *When* you listen: minutes per month (or per year), every day as a small chart, an hour × weekday heatmap, your busiest hour and day | a year or All time |
| **Wrapped** | *What and how* you listen: top artists, tracks and albums; skipped, shuffle and offline shares; devices and countries; new artists and streaks | a year or All time |

![Wrapped](docs/screenshots/wrapped.svg)

**Discovery** (in Wrapped): how many new artists you found per month, the most played of them (click a column name in the table to sort), your longest daily listening streak and the most plays of one artist in a row.

![Discovery](docs/screenshots/wrapped-discovery.svg)

<details>
<summary>More screenshots</summary>

![Overview](docs/screenshots/overview.svg)
![Top artists](docs/screenshots/top-artists.svg)
![Top tracks](docs/screenshots/top-tracks.svg)
![Genres](docs/screenshots/genres.svg)
![Devices and countries](docs/screenshots/wrapped-devices.svg)

</details>

## Requirements

- A Spotify account with **Premium**. Since March 2026, Spotify requires Premium for the owner of a development-mode app.
- A Spotify app from the [developer dashboard](https://developer.spotify.com/dashboard) (Client ID, Client Secret, Redirect URI).
- [uv](https://docs.astral.sh/uv/getting-started/installation/). It also installs Python 3.12+ when needed.

## Installation

1. **Clone the Repository:** Run `git clone git@github.com:vldtsw/py_spot_analyzer.git`.
2. **Install Dependencies:** In the project directory (`cd py_spot_analyzer`), run `uv sync`.
3. **Environment Variables Setup:** The app asks for the Client ID, Client Secret and Redirect URI on the first start, when `.env` is missing, and writes them to `.env`.
   - Use the Redirect URI `http://127.0.0.1:8989/login`, both in the developer dashboard and in `.env`. Since 27 November 2025, Spotify rejects `localhost` and HTTP redirect URIs, except for the loopback IP `127.0.0.1` ([Spotify docs](https://developer.spotify.com/documentation/web-api/concepts/redirect_uri)).
4. **Run the Application:** Run `uv run py-spot-analyzer` from the project directory. Press `q` to quit.

On the first run, a browser opens for the Spotify login. The login token is saved in `.cache` in the project directory.

## Usage

The window must be at least 100×30 characters. The menu is on the left; the current tab is on the right, with its period at the top.

| Key | Action |
| --- | --- |
| `↑` / `↓` | Previous / next tab |
| `←` / `→` | Previous / next period |
| `PgUp` / `PgDn` | Scroll a long tab (the mouse wheel works too) |
| `?` | Show the keys |
| `q` | Quit (or close the help) |

When a tab shows an error, `r` tries again.

Mouse: click a menu item, a period, or a column name in a sortable table. In Listening time and Wrapped, click the period to open a list of all years.

Periods: Top artists and Top tracks start on 6 months. Listening time and Wrapped share one period; they start on the newest year, and `←` goes back in time, to All time.

The app loads all tabs and all their periods in the background right after the start, so switching is instant after a few seconds. It reads the data export in the background too (about 2 seconds for 400,000 plays) and says in the footer when it is ready. Each tab keeps its scroll position until you quit.

Colours: the app uses your terminal's own background and text colours, plus a viridis-like gradient. It uses true colour when `COLORTERM` is `truecolor` or `24bit`, and 256 or 16 colours otherwise.

## Getting your Spotify data export

Listening time, Wrapped and the All time period of the Top tabs need the **Extended streaming history** package. It covers your whole account lifetime. The "Account data" package is not enough, because its streaming history covers only the past year.

1. Log in at spotify.com and open the [Account Privacy](https://www.spotify.com/account/privacy/) page.
2. In the **Download your data** tool, select **Extended streaming history**. Spotify offers three packages (Account data, Extended streaming history, Technical log information). You can request them separately or all at once.
3. Wait for Spotify to deliver the data. Spotify's support pages do not state the delivery time. Third-party reports say it can take up to 30 days, so request it early.
4. Unzip the ZIP file into `data/` in the project directory. A subfolder is fine (for example `data/Spotify Extended Streaming History/`): the app reads every `Streaming_History_*.json` file under `data/`. The ZIP also contains a "Read Me First" PDF that describes each field.

### How the app counts

- Music only. Podcast episodes and audiobooks are left out.
- Time is the `ms_played` of each play, so short and skipped plays count only with the time you really listened.
- Dates and hours are in the local time of your computer. Spotify stores UTC, so a play near midnight on 31 December can move to the next year.
- Exact duplicate rows in the export (the same values in every field the app reads) are counted once.
- **Skipped:** a play shorter than 30 seconds. Spotify's own `skipped` field is empty before 2022, so the app does not use it.
- **Shuffle** and **offline:** the share of the minutes played in shuffle mode or offline.
- **Devices:** the export's platform text (for example `Android OS 11 API 30 (Google, Pixel 4a)`) grouped by system: Android, iOS, Windows, macOS, Linux, Web player, Speakers and TV.
- **New artist:** an artist counts as new on its first play of 30 seconds or more. Your export starts with your first play, so in the first year every artist is new.
- **Daily streak:** the most days in a row with music, inside the period. **Artist streak:** the most plays of one artist in a row; plays under 30 seconds are left out.

The real files differ a little from the PDF: `ts` looks like `2019-08-28T16:56:17Z`, the IP field is `ip_addr`, and there are `audiobook_*` fields.

`data/` is git-ignored, because the export contains private data (for example, IP addresses and your full listening history). If the tool does not work for you, you can also ask privacy@spotify.com for the data.

Sources: [Data rights and privacy settings](https://support.spotify.com/us/article/data-rights-and-privacy-settings/), [Understanding my data](https://support.spotify.com/us/article/understanding-your-data/).

## Development

```bash
uv run pytest                        # tests: fake data only, never a real account or export
uv run python scripts/screenshots.py # writes docs/screenshots/*.svg from the demo data
```

## Later (not in v1.1)

- A background job that saves recently played tracks to build your own history after the export date.
- The other export packages (Account data, Technical log information).
- Liked tracks over time.
- A comparison with Spotify's own Wrapped.
