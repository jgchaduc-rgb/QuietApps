# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-14

### Added

- Per-application actions for M1–M5: key combination, media key or shell command, with a default
  action when no profile matches.
- Per-application key lighting through QuietLinux's realtime mode; the keyboard's stored effect is
  shown again when the application is left.
- "Like the keyboard's effect" background: keys that are not painted keep the stored effect's colour.
- Reactive effect redrawn while per-key colours are shown.
- Settings window (PyQt6) with a clickable keyboard, and a button that opens QuietLinux.
- KWin script, systemd user service and installer.
