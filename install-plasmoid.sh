#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${HOME}/.local/share/plasma/plasmoids/org.mylett.thoughtbox"

mkdir -p "$(dirname "$TARGET_DIR")"
ln -sfn "${SCRIPT_DIR}/plasmoid" "$TARGET_DIR"

echo "Installed ThoughtBox KDE Plasma 6 widget -> ${TARGET_DIR}"
echo "Right-click your panel or desktop -> Add Widgets -> search 'ThoughtBox'."
echo "Open Settings inside the widget to point it at your ThoughtBox server URL."
