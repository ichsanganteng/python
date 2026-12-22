@echo off
REM ============================================================
REM  VoiceJob AI - Menjalankan aplikasi Streamlit
REM  Jalankan dengan klik dua kali atau dari PowerShell/CMD: .\run.bat
REM  Opsi: run.bat 8502   (memakai port lain, default 8501)
REM ============================================================
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [GAGAL] Virtual environment belum ada. Jalankan install.bat terlebih dahulu.
    pause
    exit /b 1
)

set "PORT=%~1"
if "%PORT%"=="" set "PORT=8501"

if not exist "data\voicejob.db" (
    echo [..] Database belum ada, inisialisasi ...
    ".venv\Scripts\python.exe" scripts\init_db.py
)

echo.
echo ===== VoiceJob AI =====
echo Aplikasi akan terbuka di http://localhost:%PORT%
echo Tekan Ctrl+C di jendela ini untuk menghentikan.
echo.
".venv\Scripts\python.exe" -m streamlit run app\main.py --server.port %PORT% --browser.gatherUsageStats false
if errorlevel 1 (
    echo.
    echo [GAGAL] Aplikasi berhenti dengan kesalahan. Periksa pesan di atas atau logs\app.log.
    pause
)
