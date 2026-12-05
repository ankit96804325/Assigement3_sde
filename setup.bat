@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo   RoadDocs AI - Windows Setup (No Docker Required)
echo ============================================================
echo.

REM 1. Check Python installation
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.11 or newer from https://www.python.org/downloads/
    echo Make sure to check "Add Python to PATH" during installation.
    exit /b 1
)
for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set PY_VER=%%v
echo [OK] Python %PY_VER% detected.

REM Check Python >= 3.11
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
    echo [ERROR] Python 3.11 or newer is required. Detected: %PY_VER%
    exit /b 1
)

REM 2. Check Node.js installation
node --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js is not installed or not in PATH.
    echo Please install Node.js 18+ LTS from https://nodejs.org/
    exit /b 1
)
for /f "tokens=1" %%v in ('node --version 2^>^&1') do set NODE_VER=%%v
echo [OK] Node.js %NODE_VER% detected.

REM 3. Check npm installation
call npm --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] npm is not installed or not in PATH.
    exit /b 1
)
for /f "tokens=1" %%v in ('call npm --version 2^>^&1') do set NPM_VER=%%v
echo [OK] npm %NPM_VER% detected.

REM 4. Check Tesseract OCR installation (warn with clear instructions if missing)
set TESS_FOUND=0
where tesseract >nul 2>&1
if not errorlevel 1 set TESS_FOUND=1
if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" set TESS_FOUND=1
if exist "C:\Program Files (x86)\Tesseract-OCR\tesseract.exe" set TESS_FOUND=1
if exist "%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe" set TESS_FOUND=1

if "%TESS_FOUND%"=="1" (
    echo [OK] Tesseract OCR detected.
) else (
    echo [WARNING] Tesseract OCR was not found in PATH or standard Program Files folders.
    echo           Scanned-page OCR will fail unless Tesseract is installed and configured
    echo           via TESSERACT_PATH in .env.
    echo           Windows installer: https://github.com/UB-Mannheim/tesseract/wiki
)

REM 5. Create .env if missing
if not exist ".env" (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        echo [OK] Created .env from .env.example
    ) else (
        echo [ERROR] .env.example not found.
        exit /b 1
    )
)

REM 6. Create required storage folders
echo.
echo Creating local storage directories...
for %%d in (
    "storage"
    "storage\documents"
    "storage\extracted_text"
    "storage\ocr"
    "storage\chroma"
    "storage\database"
    "storage\temporary"
    "storage\logs"
    "evaluations\reports"
) do (
    if not exist "%%~d" mkdir "%%~d"
)
echo [OK] Storage directories ready.

REM 7. Create Python virtual environment
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo Creating Python virtual environment in .venv...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create Python virtual environment.
        exit /b 1
    )
) else (
    echo [OK] Python virtual environment already exists.
)

REM 8. Install Python dependencies
echo.
echo Installing Python backend dependencies...
call ".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
    echo [ERROR] Failed to upgrade pip.
    exit /b 1
)
call ".venv\Scripts\pip.exe" install -r backend\requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install Python dependencies from backend\requirements.txt.
    exit /b 1
)
echo [OK] Python dependencies installed.

REM 9. Install frontend npm dependencies
echo.
echo Installing frontend npm dependencies...
pushd frontend
call npm install
if errorlevel 1 (
    popd
    echo [ERROR] Failed to install frontend npm dependencies.
    exit /b 1
)
popd
echo [OK] Frontend npm dependencies installed.

REM 10. Initialize SQLite database, run Alembic migrations, ChromaDB, and seed demo data
echo.
echo Initializing database, running migrations, and seeding demo data...
set PYTHONPATH=%CD%\backend
pushd backend
call "..\.venv\Scripts\python.exe" -m alembic upgrade head
if errorlevel 1 (
    popd
    echo [ERROR] Alembic database migration failed.
    exit /b 1
)
popd

call ".venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, 'backend'); from app.services.seed_data import initialize_system; initialize_system()"
if errorlevel 1 (
    echo [ERROR] Failed to initialize database, ChromaDB, or demo data.
    exit /b 1
)
echo [OK] Database, ChromaDB, demo accounts, and sample indexing jobs initialized.

echo.
echo ============================================================
echo   Setup completed successfully!
echo   Run start.bat to launch RoadDocs AI.
echo ============================================================
exit /b 0
