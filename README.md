# Screentime

A small Windows tray app that tracks how long each app is in the foreground and, for
browsers (Chrome, Edge, Firefox, Brave, Opera, Vivaldi), which websites you spend time on.

## Run

    pip install -r requirements.txt
    python -m screentime          # or double-click Screentime.pyw (no console window)

It runs as a small tray app (about 35 MB). The window (iOS Screen Time style) is a separate
process that only runs while it is open; closing it frees its memory. Tray icon: click to open,
right-click for Pause / Quit. Starting Screentime again while it runs just opens the window.
Settings has *Start with Windows*, *Pause tracking*, the idle timeout, and exclusions.

## How it counts

- Polls the active window once a second; time while you are idle (no input for 5 min by
  default) is not counted, unless the app in front is playing sound; time while the PC sleeps
  is not counted. Start menu, search and lock screen are not counted.
- Websites are read from the browser's address bar (domain only, `www.` dropped).
- Excluded apps (by name or `.exe`) and websites (domain incl. subdomains) are not
  recorded at all; excluded site time also does not count toward the browser total.
- Apps are named cleanly ("T3 Code", "qBittorrent"); Python/Java/Node programs are named after
  their script. Store apps (Settings, Calculator) show under their own name.
- Data: `%LOCALAPPDATA%\Screentime\screentime.db` (SQLite), written every 10 s.

Demo with sample data: `python tools/demo_web.py --page today|week|settings [--light] [--empty]`

## Tests

    python -m pytest -q tests
