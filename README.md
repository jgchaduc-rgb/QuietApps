# QuietApps

Per-application profiles for the **be quiet! Light Mount** keyboard on Linux (KDE Plasma, Wayland),
built on top of [QuietLinux](https://github.com/xSTYX19x/QuietLinux).

*Version française : [README.fr.md](README.fr.md)*

![The settings window](docs/screenshot.png)

> Unofficial project, not affiliated with or endorsed by be quiet!. Tested on one keyboard
> (Light Mount, French ISO, firmware 2.3.0). Use at your own risk.

## What it does

- **M1–M5 per application.** A macro key can do something different depending on the window in
  front: a key combination, a media key or a shell command. Example: in the Claude desktop app,
  M1 toggles dictation (Ctrl+D) and M2 sends the prompt; everywhere else M1 stays play/pause.
- **Key lighting per application.** An application can light some keys in chosen colours while it
  is in front (for example the Blender shortcuts G, R, S, E, Tab, …). Leaving it shows the
  keyboard's own effect again. Nothing is written to the keyboard's memory for this.
- **Keeps the keyboard's look.** Keys you do not paint keep the background colour of the
  keyboard's stored effect. The Light Mount has a single lighting layer, so per-key colours stop
  its animations; if the stored effect is *reactive*, QuietApps redraws it (a pressed key lights
  up and fades back).
- **Settings window** (PyQt6, in French) with a clickable keyboard to paint keys, plus a button
  that opens QuietLinux for everything else (effects, rebinding any key, macros, game mode), like
  the vendor's IO Center.

## How it works

| Part | Role |
|---|---|
| KWin script (`kwin/quietapps`) | reports the active window to the service over D-Bus |
| Service (`quietapps/daemon.py`, systemd user unit) | picks the profile, performs M-key actions, applies the lighting |
| `quietapps/hid.py` | reads key notifications from the keyboard's vendor HID interface (QLink `11:02`) |
| `quietapps/inject.py` | sends key combinations and media keys through a uinput virtual keyboard |
| `quietapps/reactive.py` | redraws the reactive effect with QLink `10:0d` realtime updates |
| `quietapps/gui.py` | the settings window |
| [QuietLinux](https://github.com/xSTYX19x/QuietLinux) CLI | key bindings and per-key colours (`quietlinux bind`, `light set`) |

A managed M key is bound once in the keyboard to a **report-only** action
(`quietlinux bind M1 website https://quietapps.invalid/M1`): the keyboard then sends nothing to
the PC by itself and only reports the press, which QuietApps acts on. Do not use
`shortcut calculator` for this: the keyboard sends the Calculator key itself
([QuietLinux#2](https://github.com/xSTYX19x/QuietLinux/issues/2)).

## Requirements

- be quiet! Light Mount (USB `373f:0002`)
- KDE Plasma 6 (KWin scripting; tested on Plasma 6.6, Wayland)
- [QuietLinux](https://github.com/xSTYX19x/QuietLinux) installed (`quietlinux` in `PATH` or `~/.local/bin`)
- Python 3.11+ with `python3-evdev`, `python3-dbus`, `python3-gi`, `python3-pyqt6`
  (Debian/Ubuntu package names)
- Read/write access for your user to the keyboard's vendor interface (`/dev/hidraw*`, interface 2;
  QuietLinux's udev rule gives it) and to `/dev/uinput`

## Install

```sh
git clone https://github.com/jgchaduc-rgb/QuietApps.git
cd QuietApps
./install.sh            # copies to ~/.local/share/quietapps, enables the KWin script and the service
./install.sh --remove   # uninstall; settings in ~/.config/quietapps are kept
```

Then open **QuietApps** from the application menu.

Logs: `journalctl --user -u quietapps -f`

## Configuration

Settings live in `~/.config/quietapps/config.json` and are edited by the window. An application is
matched by its window class or desktop file name (for example `org.blender.blender`). Key names are
the physical-position names QuietLinux uses (`KeyQ` is the key right of Tab, labelled A on a French
keyboard).

Before changing an M key for the first time, the window saves the keyboard's settings to
`~/.config/quietapps/sauvegarde-clavier-origine.toml`; `quietlinux apply FILE` restores them.

## Security and privacy

- The keyboard reports **every key press** on its vendor interface, and access to it is given to your
  user. Any program running as you can therefore read what you type on this keyboard (QuietLinux
  documents the same).
- QuietApps uses only the **key ID** of a press: to pick M-key actions, and to light the pressed key
  while it redraws the reactive effect. It never reads characters and does not log or store presses.
- The virtual keyboard (uinput) can type into any window; QuietApps types only the combinations you
  configure.

## Limitations

- KDE Plasma only (active window from a KWin script).
- Per-key colours stop the keyboard's animated effects; only the reactive effect is redrawn.
- Profiles switch on window focus, with a short delay (QuietLinux is run for each lighting change).
- Tested on a single keyboard and firmware version.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

## Credits

- [QuietLinux](https://github.com/xSTYX19x/QuietLinux) by xSTYX19x: protocol documentation, packet
  format and the CLI QuietApps relies on.
- [lightmount](https://github.com/bbossa/keyboard_bequiet_lightmount_rgb) by bbossa: first decoding
  of the Light Mount's lighting protocol.

## License

[GPL-3.0-or-later](LICENSE), like QuietLinux.
