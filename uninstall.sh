#!/usr/bin/env bash
set -u
BIN="$HOME/.local/bin"; DEST="$HOME/.local/share/privacy-display"
"$BIN/privacyctl" panic >/dev/null 2>&1
"$BIN/privacyctl" quit >/dev/null 2>&1
PYTHONPATH="$DEST" python3 -c "from privacy_display.shortcuts import cinnamon; cinnamon.uninstall()" 2>/dev/null
for f in privacy-display privacy-display-daemon privacy-display-tray privacyctl; do rm -f "$BIN/$f"; done
rm -rf "$DEST" "$HOME/.local/share/applications/privacy-display.desktop" "$HOME/.config/autostart/privacy-display.desktop"
echo "Removed. Settings kept in ~/.config/privacy-display (delete it manually if you want)."
