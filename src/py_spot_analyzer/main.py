import argparse
import os

from py_spot_analyzer.demo import DemoSpotify, demo_plays
from py_spot_analyzer.env_setup import env_setup
from py_spot_analyzer.spotify import SpotifyClient
from py_spot_analyzer.ui import ExportHistory, build_app


def main():
    """
    Main function to run the Spotify Analytics application.
    It first checks if the .env file exists, and if not, it runs the env_setup function to create it.
    Then it logs in to Spotify (before the UI starts, because the login may open a browser
    and read from the terminal) and runs the app.
    With --demo it shows a fake account and a fake export instead: no login, no real data.
    """
    parser = argparse.ArgumentParser(prog="py-spot-analyzer", description="Spotify statistics in the terminal.")
    parser.add_argument("--demo", action="store_true", help="show invented data; needs no login and no export")
    if parser.parse_args().demo:
        history = ExportHistory(demo_plays)
        history.preload()
        build_app(SpotifyClient(sp=DemoSpotify()), history).run()
        return

    if not os.path.exists(".env"):
        try:
            env_setup()
        except Exception as e:
            print(f"Failed to set up environment: {e}")
            return

    history = ExportHistory()
    history.preload()  # runs during the login and the first API tabs

    try:
        client = SpotifyClient()
        client.login()
    except Exception as e:
        print(f"Failed to authenticate with Spotify: {e}")
        return

    build_app(client, history).run()


if __name__ == "__main__":
    main()
