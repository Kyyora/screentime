# Screentime — spec

A small Windows tray app that records how long each app is in the foreground, and for
browsers (Chrome, Edge, Firefox, Brave, Opera, Vivaldi) also which website. Apps and sites
can be excluded. Compact dark GUI: a day view (apps / websites), history chart, settings.
Python 3.14 + customtkinter + SQLite + uiautomation + pystray. Data in %LOCALAPPDATA%\Screentime.

## Decisions
D1 (2026-11-21): Python + customtkinter (already installed), not .NET. Reason: fastest to a working, small app.
D2 (2026-11-21): Site = domain without "www." read from the address bar via UI Automation. Reason: titles do not carry domains; no extension to install.
D3 (2026-11-21): Excluded site time counts nowhere (not in the browser total either). Excluded = not tracked.
D4 (2026-11-21): Idle (no input for 5 min by default) is not counted. Gaps over 5 s between polls (sleep) not counted. [replaced by D8]
D5 (2026-11-21): Closing the window hides to tray; Quit is in the tray menu. Optional "Start with Windows" (HKCU Run).
D6 (2026-11-21): Apps keyed by friendly name (exe FileDescription, fallback exe stem). App exclusions match name or exe, case-insensitive. [replaced by D7]
D7 (2026-11-21): Hybrid naming. Normal apps: exe FileDescription. Script runtimes (python/pythonw/py, java/javaw, node): named after the script/module/jar from the command line (polarchivous.py -> "Polarchivous"). Reason: owner's Python apps showed as "Python"; titles alone would split mpv/browsers per file/page.
D8 (2026-11-21): Idle after 30 s without input (default; Settings offers 30 s-10 min), except while the foreground app's exe has an active audio session (video/music keeps counting). Gaps over 5 s between polls still not counted. Reason: owner wants "in use" = recently interacted.
D9 (2026-11-21): GUI rebuilt as an iOS-Screen-Time-style web page in pywebview (Edge WebView2), replacing customtkinter (D1's GUI part). Python side: screentime/api.py is the contract; web/ holds index.html, style.css, app.js. Reason: owner found the CTk window plain, ugly and slow.
D10 (2026-11-21): App names cleaned (clean_name): drop "(Nightly)", "(x64)", " - tagline"; dotted names use ProductName; runtime descriptions (Bun, Electron) use the exe name. Launcher renamed Screentime.pyw so it names itself "Screentime". Reason: owner saw a folder name and "T3 Code (Nightly)".
D11 (2026-11-21): Two processes. Tracker + tray (python -m screentime, ~36 MB) always runs; the window (python -m screentime.ui, pywebview) starts on Open and exits on close. They share SQLite; tracker flushes and re-reads settings (incl. "paused") every 10 s. Reason: one process with WebView2 held ~420 MB even while hidden; owner asked for lightweight.
D12 (2026-11-21): Store/UWP apps resolved through ApplicationFrameHost's child window; Start menu, search, lock screen, touch keyboard hosts are not counted.
D13 (2026-11-29): Distribution. PyInstaller onedir build (one Screentime.exe; --window starts the window process). Two forms: per-user Inno Setup installer (%LOCALAPPDATA%\Programs\Screentime, no admin, data in %LOCALAPPDATA%\Screentime) and portable zip (portable.txt marker -> data\ next to the exe). Updates: GitHub releases of Kyyora/screentime; app checks on start + every 12 h, user clicks Update; installer runs /VERYSILENT, portable copies over itself via a wait script. Releases built by GitHub Actions on v* tags (tools/release.ps1). Public repo history published with the GitHub noreply email and without real-data screenshots. Reason: owner wants to share it and push updates to users.
