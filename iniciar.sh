#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo "=============================================="
echo "  MiEstudio · Arranque rápido local-first"
echo "=============================================="

for cmd in uv node npm; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "[FALTA] No se encontró '$cmd'. Instálalo antes de continuar."
    exit 1
  fi
done

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[AVISO] FFmpeg no está en PATH (necesario para importar videos)."
fi

if [[ ! -f ".env" && -f ".env.example" ]]; then
  cp ".env.example" ".env"
  echo "[OK] Creado archivo .env a partir de .env.example"
fi

if [[ ! -d "$ROOT/apps/web/node_modules" ]]; then
  (cd "$ROOT/apps/web" && npm install)
fi

cleanup() {
  echo ""
  echo "Deteniendo MiEstudio..."
  kill "${API_PID:-}" "${WEB_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(cd "$ROOT/apps/server" && uv run uvicorn main:app --host 127.0.0.1 --port 8000) &
API_PID=$!

(cd "$ROOT/apps/web" && npm run dev) &
WEB_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:8000/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

URL="http://localhost:3000"
if command -v open >/dev/null 2>&1; then
  open "$URL"
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL"
else
  echo "Abre tu navegador en: $URL"
fi

wait
