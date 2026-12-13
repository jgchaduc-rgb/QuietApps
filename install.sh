#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Install QuietApps for the current user (no sudo needed).
#   ./install.sh            install and (re)start the service
#   ./install.sh --remove   uninstall (the settings in ~/.config/quietapps are kept)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
SHARE="$HOME/.local/share"
DEST="$SHARE/quietapps"
KWIN="$SHARE/kwin/scripts/quietapps"
UNIT="$HOME/.config/systemd/user/quietapps.service"
DESKTOP="$SHARE/applications/quietapps.desktop"

reload_kwin() { qdbus6 org.kde.KWin /KWin reconfigure >/dev/null 2>&1 || true; }

if [ "${1:-}" = "--remove" ]; then
    systemctl --user disable --now quietapps.service 2>/dev/null || true
    kwriteconfig6 --file kwinrc --group Plugins --key quietappsEnabled false
    reload_kwin
    rm -rf "$DEST" "$KWIN" "$UNIT" "$DESKTOP"
    systemctl --user daemon-reload
    echo "QuietApps removed (settings kept in ~/.config/quietapps)."
    exit 0
fi

command -v quietlinux >/dev/null || [ -x "$HOME/.local/bin/quietlinux" ] || {
    echo "QuietLinux is not installed: https://github.com/xSTYX19x/QuietLinux" >&2; exit 1; }
python3 -c 'import evdev, dbus, gi, PyQt6' 2>/dev/null || {
    echo "Missing Python modules: sudo apt install python3-evdev python3-dbus python3-gi python3-pyqt6" >&2; exit 1; }

mkdir -p "$DEST" "$(dirname "$UNIT")" "$(dirname "$DESKTOP")" "$SHARE/kwin/scripts"
rm -rf "$DEST/quietapps" "$KWIN"
cp -r "$HERE/quietapps" "$DEST/quietapps"
cp -r "$HERE/kwin/quietapps" "$KWIN"
cp "$HERE/packaging/quietapps.service" "$UNIT"
sed "s|%h|$HOME|g" "$HERE/packaging/quietapps.desktop" > "$DESKTOP"

kwriteconfig6 --file kwinrc --group Plugins --key quietappsEnabled true
reload_kwin
systemctl --user daemon-reload
systemctl --user enable quietapps.service
systemctl --user restart quietapps.service
echo "QuietApps installed. Settings window: \"QuietApps\" in the application menu."
