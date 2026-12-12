#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/home/gb/.gemini/antigravity/scratch/personal-ai-assistant"
DESKTOP_DIR="${HOME}/.local/share/applications"

chmod +x "${APP_DIR}/launch_app.py"
mkdir -p "${DESKTOP_DIR}"
cp "${APP_DIR}/personal-ai-assistant.desktop" "${DESKTOP_DIR}/personal-ai-assistant.desktop"
update-desktop-database "${DESKTOP_DIR}" 2>/dev/null || true

echo "Installed Nova AI Assistant to ${DESKTOP_DIR}/personal-ai-assistant.desktop"
echo "You can now launch it from your app menu or run: python3 ${APP_DIR}/launch_app.py"
