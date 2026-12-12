#!/usr/bin/env python3
"""One-click launcher that starts the Personal AI Assistant in the background and opens the app."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HOST = os.environ.get("ASSISTANT_HOST", "127.0.0.1")
PORT = int(os.environ.get("ASSISTANT_PORT", "8765"))
URL = f"http://{HOST}:{PORT}"
HEALTH_URL = f"{URL}/api/health"
LOG_PATH = os.path.join(BASE_DIR, "assistant.log")


def is_running() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=1.5) as resp:
            return resp.status == 200
    except Exception:  # noqa: BLE001
        return False


def start_background_server() -> None:
    app_py = os.path.join(BASE_DIR, "app.py")
    log_file = open(LOG_PATH, "a", encoding="utf-8")
    subprocess.Popen(
        [sys.executable, app_py, "--host", HOST, "--port", str(PORT)],
        cwd=BASE_DIR,
        stdout=log_file,
        stderr=log_file,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(30):
        if is_running():
            return
        time.sleep(0.2)


def open_app_window() -> None:
    # Prefer Chromium/Chrome --app mode if installed for a native standalone window
    for browser in ("google-chrome", "chromium", "chromium-browser", "brave-browser"):
        bin_path = shutil.which(browser)
        if bin_path:
            subprocess.Popen(
                [bin_path, f"--app={URL}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return

    xdg_bin = shutil.which("xdg-open")
    if xdg_bin:
        subprocess.Popen(
            [xdg_bin, URL],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


def main() -> None:
    if not is_running():
        start_background_server()
    open_app_window()
    print(f"Personal AI Assistant App running at {URL}")


if __name__ == "__main__":
    main()
