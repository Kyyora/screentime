# Screentime

A small Windows tray app that tracks how long each app is in the foreground and, for
browsers (Chrome, Edge, Firefox, Brave, Opera, Vivaldi), which websites you spend time on.

## Run

    pip install -r requirements.txt
    python -m screentime          # or double-click Screentime.pyw (no console window)

Closing the window keeps it running in the tray; use the tray icon's **Quit** to stop.
Settings has *Start with Windows*, *Pause tracking*, the idle timeout, and exclusions.

## How it counts

- Polls the active window once a second; time while you are idle (no input for 5 min by
  default) or while the PC sleeps is not counted.
- Websites are read from the browser's address bar (domain only, `www.` dropped).
- Excluded apps (by name or `.exe`) and websites (domain incl. subdomains) are not
  recorded at all; excluded site time also does not count toward the browser total.
- Data: `%LOCALAPPDATA%\Screentime\screentime.db` (SQLite), written every 30 s.

## Tests

    python -m pytest -q tests
