#!/usr/bin/env bash
# Installs Privacy Display for the current user (no root needed except the optional apt step).
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/privacy-display"
BIN="$HOME/.local/bin"
PKGS="gir1.2-gtk-4.0 gir1.2-ayatanaappindicator3-0.1 gir1.2-gtk-3.0 python3-opencv python3-numpy python3-xlib python3-gi python3-gi-cairo python3-cairo xdotool"

missing=""
for p in $PKGS; do dpkg -s "$p" >/dev/null 2>&1 || missing="$missing $p"; done
if [ -n "$missing" ]; then
  echo "Missing system packages:$missing"
  echo "Run:  sudo apt install -y$missing"
  [ "${1:-}" = "--apt" ] && sudo apt install -y $missing || { echo "Then re-run ./install.sh (or use ./install.sh --apt)"; exit 1; }
fi
[ "${XDG_SESSION_TYPE:-}" = "x11" ] || echo "WARNING: not an X11 session; overlay and app rules will not work (see README)."

mkdir -p "$DEST" "$BIN" "$HOME/.local/share/applications"
rm -rf "$DEST/privacy_display" "$DEST/bin"
cp -r "$SRC/privacy_display" "$SRC/bin" "$DEST/"
find "$DEST" -name __pycache__ -prune -exec rm -rf {} +
for f in privacy-display privacy-display-daemon privacy-display-tray privacyctl; do ln -sf "$DEST/bin/$f" "$BIN/$f"; done

cat > "$HOME/.local/share/applications/privacy-display.desktop" <<D
[Desktop Entry]
Type=Application
Name=Privacy Display
Comment=Software screen privacy filter with webcam detection
Exec=$BIN/privacy-display
Icon=security-high-symbolic
Categories=Utility;Security;
Terminal=false
D

# keyboard shortcuts (Cinnamon custom keybindings) with defaults
PYTHONPATH="$DEST" python3 -c "
from privacy_display import config; from privacy_display.shortcuts import cinnamon
cinnamon.install(config.load())"
# start at login by default (daemon + tray); window close only minimizes
PYTHONPATH="$DEST" python3 -c "
from privacy_display import config; from privacy_display.system import autostart
c = config.load(); c.autostart = True; config.save(c); autostart.set_enabled(True)"
echo "Installed. Launch 'Privacy Display' from the menu, or run: privacy-display"
echo "Toggle: Super+Shift+P   Emergency disable: Super+Shift+Esc   (or: privacyctl panic)"
echo "Make sure $BIN is on your PATH (log out/in once if it was just created)."
