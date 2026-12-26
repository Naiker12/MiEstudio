@echo off
setlocal EnableExtensions
title MiEstudio — Iniciando...
cd /d "%~dp0"

echo ==============================================
echo   MiEstudio · Arranque rapido local-first
echo ==============================================
echo.

where uv >nul 2>&1
if errorlevel 1 (
  echo [FALTA] No se encontro 'uv'. Instalalo con:
  echo   powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
  pause
  exit /b 1
)

where node >nul 2>&1
if errorlevel 1 (
  echo [FALTA] No se encontro Node.js 20+. Instalalo desde https://nodejs.org
  pause
  exit /b 1
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
  echo [AVISO] FFmpeg no esta en PATH. Necesario para importar videos.
  echo   Windows: winget install Gyan.FFmpeg
  echo.
)

if not exist ".env" if exist ".env.example" (
  copy ".env.example" ".env" >nul
  echo [OK] Creado archivo .env a partir de .env.example
)

echo [1/3] Iniciando servidor API en http://127.0.0.1:8000 ...
start "MiEstudio API" /min cmd /k "cd /d ""%~dp0apps\server"" && uv run uvicorn main:app --host 127.0.0.1 --port 8000"

echo [2/3] Iniciando interfaz web en http://localhost:3000 ...
start "MiEstudio Web" /min cmd /k "cd /d ""%~dp0apps\web"" && (if not exist node_modules call npm install) && call npm run dev"

echo [3/3] Esperando a que el servidor este listo...
powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Seconds 1 }; exit 1" >nul 2>&1

if errorlevel 1 (
  echo [AVISO] El servidor tardo mas de lo esperado en responder.
  echo   Revisa la ventana "MiEstudio API".
) else (
  echo [OK] MiEstudio listo. Abriendo navegador...
)

start "" "http://localhost:3000"
echo.
echo Puedes cerrar esta ventana. Para detener MiEstudio, cierra las ventanas minimizadas "MiEstudio API" y "MiEstudio Web".
pause >nul
