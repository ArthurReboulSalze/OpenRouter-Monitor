#!/bin/sh
# Install or remove OpenRouter Monitor for the current user (no root required).
# Usage: ./install.sh            install into ~/.local
#        ./install.sh --uninstall
set -eu

APP_ID=openrouter-monitor
HERE=$(cd "$(dirname "$0")" && pwd)
BIN_DIR="$HOME/.local/bin"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
DESKTOP_FILE="$DATA_HOME/applications/$APP_ID.desktop"
ICON_FILE="$DATA_HOME/icons/hicolor/256x256/apps/$APP_ID.png"

refresh_caches() {
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATA_HOME/applications" >/dev/null 2>&1 || true
    command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t "$DATA_HOME/icons/hicolor" >/dev/null 2>&1 || true
}

if [ "${1:-}" = "--uninstall" ]; then
    rm -f "$BIN_DIR/$APP_ID" "$DESKTOP_FILE" "$ICON_FILE"
    refresh_caches
    echo "OpenRouter Monitor removed. Settings in ~/.openrouter_monitor were kept."
    exit 0
fi

mkdir -p "$BIN_DIR" "$(dirname "$DESKTOP_FILE")" "$(dirname "$ICON_FILE")"
install -m 755 "$HERE/$APP_ID" "$BIN_DIR/$APP_ID"
install -m 644 "$HERE/$APP_ID.png" "$ICON_FILE"
# Use the absolute path so the menu entry works even when ~/.local/bin is not on PATH.
sed "s|^Exec=.*|Exec=$BIN_DIR/$APP_ID|" "$HERE/$APP_ID.desktop" > "$DESKTOP_FILE"
chmod 644 "$DESKTOP_FILE"
refresh_caches

echo "OpenRouter Monitor installed in $BIN_DIR/$APP_ID"
echo "Launch it from your applications menu or run: $APP_ID"
