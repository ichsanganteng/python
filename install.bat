@echo off
REM ============================================================
REM  VoiceJob AI - Instalasi otomatis (Windows 10/11)
REM  Membuat virtual environment, memasang dependensi,
REM  menginisialisasi database SQLite, dan mengunduh model Whisper.
REM  Jalankan dengan klik dua kali atau dari PowerShell/CMD: .\install.bat
REM ============================================================
setlocal EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"

echo.
echo ===== VoiceJob AI : Instalasi =====
echo Folder proyek: %CD%
echo.

REM --- 1. Cari Python yang tersedia di PC ------------------------------
REM Prioritas: 3.11 (versi pengujian), lalu 3.12, 3.13, 3.10, 3.14, lalu Python default.
REM Syarat minimal Python 3.10. Wheel seluruh dependensi terpin tersedia untuk 3.10-3.14 (Windows 64-bit).
set "PYCMD="
set "PYVER="
REM Paksa interpreter tertentu (opsional), contoh:  set VOICEJOB_PYTHON=py -3.12   lalu jalankan install.bat
if defined VOICEJOB_PYTHON (
    %VOICEJOB_PYTHON% -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && set "PYCMD=%VOICEJOB_PYTHON%"
    if not defined PYCMD echo [PERINGATAN] VOICEJOB_PYTHON="%VOICEJOB_PYTHON%" tidak dapat dipakai, mencari Python lain.
)
for %%V in (3.11 3.12 3.13 3.10 3.14) do (
    if not defined PYCMD (
        py -%%V -c "import sys" >nul 2>&1 && set "PYCMD=py -%%V"
    )
)
if not defined PYCMD (
    py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && set "PYCMD=py -3"
)
if not defined PYCMD (
    python -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && set "PYCMD=python"
)
if not defined PYCMD (
    echo [GAGAL] Python 3.10 atau lebih baru tidak ditemukan di PC ini.
    echo         Unduh dari https://www.python.org/downloads/windows/
    echo         lalu centang "Add python.exe to PATH" saat instalasi.
    pause
    exit /b 1
)
for /f "delims=" %%P in ('%PYCMD% -c "import sys; print('%%d.%%d.%%d' %% sys.version_info[:3])"') do set "PYVER=%%P"
echo [OK] Python ditemukan: %PYCMD% (versi %PYVER%)
if not "%PYVER:~0,4%"=="3.11" (
    echo [INFO] Versi pengujian proyek adalah Python 3.11. Versi %PYVER% tetap didukung;
    echo        bila ada paket yang gagal, install.bat otomatis mencoba requirements-flexible.txt.
)

REM --- 2. Virtual environment -----------------------------------------
if exist ".venv\Scripts\python.exe" (
    echo [OK] Virtual environment .venv sudah ada, dipakai ulang.
) else (
    echo [..] Membuat virtual environment .venv ...
    %PYCMD% -m venv .venv
    if errorlevel 1 (
        echo [GAGAL] Tidak dapat membuat virtual environment.
        pause
        exit /b 1
    )
    echo [OK] Virtual environment dibuat.
)
set "VPY=.venv\Scripts\python.exe"

REM --- 3. Dependensi ---------------------------------------------------
echo [..] Memperbarui pip ...
"%VPY%" -m pip install --upgrade pip --quiet
echo [..] Memasang dependensi dari requirements.txt - butuh internet, beberapa menit ...
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [PERINGATAN] Versi terpin gagal dipasang pada Python ini. Mencoba requirements-flexible.txt tanpa pin ...
    "%VPY%" -m pip install -r requirements-flexible.txt
    if errorlevel 1 (
        echo [GAGAL] Instalasi dependensi gagal. Periksa koneksi internet lalu jalankan ulang install.bat.
        pause
        exit /b 1
    )
    echo [OK] Dependensi terpasang dari requirements-flexible.txt. Catat versi aktual dengan: .venv\Scripts\python -m pip freeze
) else (
    echo [OK] Dependensi terpasang sesuai requirements.txt.
)
for /f "delims=" %%P in ('%VPY% -c "import sys; print(sys.version.split()[0])"') do echo [OK] Python di .venv: %%P

REM --- 4. File .env ----------------------------------------------------
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo [OK] File .env dibuat dari .env.example
) else (
    echo [OK] File .env sudah ada.
)

REM --- 5. Database -----------------------------------------------------
echo [..] Inisialisasi database SQLite ...
"%VPY%" scripts\init_db.py
if errorlevel 1 (
    echo [GAGAL] Inisialisasi database gagal.
    pause
    exit /b 1
)

REM --- 6. Model Whisper ------------------------------------------------
echo [..] Mengunduh model Faster-Whisper "small" (sekitar 460 MB, sekali saja) ...
"%VPY%" -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8', download_root='models'); print('[OK] Model small siap.')"
if errorlevel 1 (
    echo [PERINGATAN] Model belum terunduh. Aplikasi akan mencoba mengunduh lagi saat transkripsi pertama.
)

REM --- 7. Dataset awal (opsional) -------------------------------------
echo.
set /p SCRAPE="Bangun dataset awal sekarang dengan live scraping? (y/n, default n): "
if /i "!SCRAPE!"=="y" (
    echo [..] Menjalankan scraper: sumber yang diizinkan robots.txt, rate limit 2 detik ...
    "%VPY%" scripts\run_scraper.py --keywords-file data\test_dataset\scrape_keywords.txt --sources kalibrr lokerindonesia dealls --pages 2
)

echo.
echo ===== Instalasi selesai. Jalankan run.bat untuk membuka aplikasi. =====
pause
endlocal
