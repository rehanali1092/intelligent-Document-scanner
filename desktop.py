"""Run IntelliScan in a dedicated Chrome or Chromium window."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

from werkzeug.serving import make_server


def find_browser():
    for command in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        executable = shutil.which(command)
        if executable:
            return executable

    locations = [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")]
    for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        root = os.environ.get(variable)
        if root:
            locations.extend(Path(root) / relative for relative in (
                "Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"
            ))
    return next((str(location) for location in locations if location.is_file()), None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", help="Path to a Chromium-based browser executable")
    args = parser.parse_args()
    browser = args.browser or find_browser()
    if not browser:
        parser.error("Install Chrome or Chromium, or pass --browser with the executable path.")

    from app import app

    with TemporaryDirectory(prefix="intelliscan-desktop-") as profile:
        with make_server("127.0.0.1", 0, app, threaded=True) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                subprocess.run([
                    browser, f"--app=http://127.0.0.1:{server.server_port}/",
                    f"--user-data-dir={profile}", "--no-first-run", "--disable-background-mode",
                ], check=True)
            except (OSError, subprocess.CalledProcessError) as error:
                parser.exit(1, f"Could not open the IntelliScan desktop window: {error}\n")
            except KeyboardInterrupt:
                pass
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    main()
