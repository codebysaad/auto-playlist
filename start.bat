@echo off
setlocal EnableDelayedExpansion
title Playlist Gen's — Offline Local Studio

cd /d "%~dp0"

echo ========================================================
echo   Playlist Gen's - 100%% Offline Audio ^& Visual Studio
echo ========================================================

:: 1. Ensure uv is available in PATH (including default user install dir)
if exist "%USERPROFILE%\.local\bin\uv.exe" (
    set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)
where uv >nul 2>nul
if errorlevel 1 (
    echo [ERROR] 'uv' tidak ditemukan di PATH.
    echo         Pasang terlebih dahulu dari https://astral.sh/uv/
    pause
    exit /b 1
)

:: 2. Ensure FFmpeg & FFprobe are available
where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo [ERROR] 'ffmpeg' tidak ditemukan di PATH.
    echo         Pasang FFmpeg dan tambahkan ke System PATH.
    pause
    exit /b 1
)
where ffprobe >nul 2>nul
if errorlevel 1 (
    echo [ERROR] 'ffprobe' tidak ditemukan di PATH.
    pause
    exit /b 1
)

:: 3. Ensure production frontend bundle exists
if not exist "frontend\dist\index.html" (
    echo [INFO] Build produksi frontend belum ada. Menjalankan npm run build...
    pushd frontend
    call npm run build
    if errorlevel 1 (
        echo [ERROR] Build frontend gagal.
        popd
        pause
        exit /b 1
    )
    popd
)

:: 4. Launch browser in app mode (Edge/Chrome fallback to default browser)
set "APP_URL=http://127.0.0.1:8000"
start "" /b cmd /c "timeout /t 2 /nobreak >nul & (where msedge >nul 2>nul && start msedge --app=%APP_URL% || start %APP_URL%)"

:: 5. Start single unified FastAPI server
echo [INFO] Menyalakan server lokal di %APP_URL% ...
echo [INFO] Tekan Ctrl+C untuk menghentikan aplikasi.
pushd backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
popd
endlocal
