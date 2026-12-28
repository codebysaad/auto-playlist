#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "========================================================"
echo "  Playlist Gen's - 100% Offline Audio & Visual Studio"
echo "========================================================"

if [ -d "$HOME/.local/bin" ]; then
  export PATH="$HOME/.local/bin:$PATH"
fi

for cmd in uv ffmpeg ffprobe; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "[ERROR] '$cmd' tidak ditemukan di PATH." >&2
    exit 1
  fi
done

if [ ! -f "frontend/dist/index.html" ]; then
  echo "[INFO] Build produksi frontend belum ada. Menjalankan npm run build..."
  (cd frontend && npm run build)
fi

APP_URL="http://127.0.0.1:8000"
(
  sleep 2
  if command -v google-chrome >/dev/null 2>&1; then
    google-chrome --app="$APP_URL" >/dev/null 2>&1 &
  elif command -v chromium >/dev/null 2>&1; then
    chromium --app="$APP_URL" >/dev/null 2>&1 &
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$APP_URL" >/dev/null 2>&1 &
  fi
) &

echo "[INFO] Menyalakan server lokal di $APP_URL ..."
echo "[INFO] Tekan Ctrl+C untuk menghentikan aplikasi."
cd backend
exec uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
