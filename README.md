# Screentime

A small Windows tray app that tracks how long each app is in the foreground and, for
browsers (Chrome, Edge, Firefox, Brave, Opera, Vivaldi), which websites you spend time on.
iPhone Screen Time style window, with day and week views.

![Screentime](shots/web_today.png)

## Download

Get the latest from [Releases](https://github.com/Kyyora/screentime/releases/latest):

- **Screentime-Setup-x.y.z.exe**: installer. Per-user, no admin rights needed. Starts with
  Windows (switch it off in Settings). Data: `%LOCALAPPDATA%\Screentime`.
- **Screentime-Portable-x.y.z.zip**: unzip anywhere and run `Screentime.exe`. Everything,
  including your data, stays in that folder (`data\`).

Both check this repository for new versions (on start, then every 12 hours; switch off in
Settings). When there is one, the tray menu and Settings show **Update to x.y.z**. One click
downloads it, closes Screentime, installs it and starts it again. Your data is kept.

Windows may show a SmartScreen warning the first time, because the app is not code-signed:
click *More info* → *Run anyway*.

## Use

The tray icon: click to open the window; right-click for Pause / Quit. Starting Screentime
again while it runs just opens the window. Right-click an app or site in the list to exclude
it. Settings has *Start with Windows*, *Pause tracking*, the idle timeout, exclusions and updates.

It is light: the tracker uses about 35 to 65 MB. The window is a separate process that only
runs while it is open.

## How it counts

- Polls the active window once a second. Time stops counting 30 s (setting) after your last
  click or keystroke, unless the app in front is playing sound. Time while the PC sleeps, and
  the Start menu, search and lock screen, are not counted.
- Websites are read from the browser's address bar (domain only, `www.` dropped).
- Excluded apps (by name or `.exe`) and websites (domain incl. subdomains) are not recorded
  at all; excluded site time also does not count toward the browser total.
- Apps are named cleanly ("T3 Code", "qBittorrent"); Python/Java/Node programs are named after
  their script. Store apps (Settings, Calculator) show under their own name.
- Data is a SQLite file (`screentime.db`), written every 10 s.

## Develop

    pip install -r requirements.txt
    python -m screentime          # or double-click Screentime.pyw (no console window)
    python -m pytest -q tests
    python tools/demo_web.py --page today|week|settings [--light] [--empty]   # sample data

Running from source uses the same data folder as the installed app.

## Release an update

    .\tools\release.ps1 1.1.0

This runs the tests, sets the version in `screentime/version.py`, commits, tags `v1.1.0` and
pushes. GitHub Actions ([release.yml](.github/workflows/release.yml)) then tests, builds the
installer and portable zip, checks that the installer installs, starts and uninstalls, and
publishes the release. Every installed and portable copy then offers the update.

Build locally: `pip install pyinstaller` and `python tools/build.py` (the installer also needs
[Inno Setup 6](https://jrsoftware.org/isinfo.php)); output goes to `dist/`.
