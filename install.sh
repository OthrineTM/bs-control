#!/usr/bin/env bash
# Per-user install of BS Control. Needs python + pyside6 (pacman -S pyside6).
# The udev rule is the only root step; it is printed at the end if missing.
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/bs-control"
RULE=/etc/udev/rules.d/70-flydigi-cooler.rules

if [[ "${1:-}" == "--uninstall" ]]; then
    python3 -B "$SRC/bs-control" quit 2>/dev/null || true
    rm -rf "$DEST"
    rm -f "$HOME/.local/bin/bs-control" \
          "$HOME/.local/share/applications/bs-control.desktop" \
          "$HOME/.local/share/icons/hicolor/scalable/apps/bs-control.svg" \
          "$HOME/.config/autostart/bs-control.desktop"
    echo "Removed. To drop device access too: sudo rm $RULE"
    exit 0
fi

python3 -c 'import PySide6' 2>/dev/null || { echo "PySide6 missing: sudo pacman -S pyside6"; exit 1; }

# the launcher entry is written late, so an install that stopped halfway still counts as first
FIRST_INSTALL=1
[[ -e "$HOME/.local/share/applications/bs-control.desktop" ]] && FIRST_INSTALL=
rm -rf "$DEST"
mkdir -p "$DEST" "$HOME/.local/bin" "$HOME/.local/share/applications" \
         "$HOME/.local/share/icons/hicolor/scalable/apps" "$HOME/.config/autostart"
cp -r "$SRC/bscontrol" "$SRC/icons" "$SRC/bs-control" "$DEST/"
find "$DEST" -name __pycache__ -prune -exec rm -rf {} +

# Flydigi's product photo is never shipped; use a local copy when there is one
if [[ -d "$SRC/assets" ]]; then
    cp -r "$SRC/assets" "$DEST/"
fi
ln -sf "$DEST/bs-control" "$HOME/.local/bin/bs-control"
cp "$SRC/icons/bs-control.svg" "$HOME/.local/share/icons/hicolor/scalable/apps/"
# full path: ~/.local/bin is often not in PATH yet when the session starts autostart entries
BIN="$HOME/.local/bin/bs-control"
AUTOSTART="$HOME/.config/autostart/bs-control.desktop"
sed "s|^Exec=.*|Exec=\"$BIN\"|" "$SRC/bs-control.desktop" > "$HOME/.local/share/applications/bs-control.desktop"
if [[ -n "$FIRST_INSTALL" || -e "$AUTOSTART" ]]; then  # an update keeps the "Start in the tray at login" choice
    sed "s|^Exec=.*|Exec=\"$BIN\" gui --tray|" "$SRC/bs-control.desktop" > "$AUTOSTART"
fi
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "Installed to $DEST${FIRST_INSTALL:+ (tray icon starts at login)}."
if [[ ! -f $RULE ]]; then
    echo "Device access missing. Run once:"
    echo "  sudo install -m644 '$SRC/70-flydigi-cooler.rules' /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger --subsystem-match=hidraw"
fi
