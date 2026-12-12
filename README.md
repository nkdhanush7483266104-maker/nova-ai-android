# Nova Personal AI Assistant App

A personal, installable All-AI assistant app built with zero external dependencies (Python 3 standard library + SQLite + PWA Web App).

## Features

- **Installable Desktop / Mobile App**:
  - One-click standalone app launcher (`python3 launch_app.py`)
  - Installable **PWA** (`manifest.json` + `sw.js` + `icon.svg`) — click **Install App** in your browser or run `bash install_desktop_app.sh` on Linux to add **Nova AI Assistant** to your app menu.
- **Hands-Free "Off-Camera" Voice Mode**:
  - Toggle **🎧 Hands-Free** in the top bar (in Chrome/Edge) to talk continuously without typing and hear spoken responses.
- **All-AI Multi-Provider Support**:
  - **Built-in Assistant** (works immediately with no API key)
  - **Google Gemini**, **OpenAI / Compatible** (Groq, OpenRouter, DeepSeek, LM Studio), **Anthropic Claude**, and **Local Ollama**
- **Action & Productivity Tools**:
  - `open_app_or_site` — open apps & websites like `"open instagram"`, `"open youtube"`, `"open gmail"`, or any URL
  - `manage_reminders` — set timed background reminders (`"remind me in 10 minutes to take a break"`) with desktop & spoken alerts
  - `manage_files` — create, read, append, and list files inside `assistant_files/`
  - `web_search` & `fetch_webpage`, `calculate`, `manage_tasks`, `save_note` / `search_notes`, `get_current_datetime`

## Run as an App

### Option 1: One-click App Launcher
```bash
python3 launch_app.py
```

### Option 2: Install into Linux App Menu
```bash
bash install_desktop_app.sh
```

### Option 3: Run Server Directly
```bash
python3 app.py
```
Then open `http://127.0.0.1:8765` and click **⬇ Install App** in the top bar (when supported by your browser).

## Run Tests

```bash
python3 -m unittest discover -s tests -v
```
