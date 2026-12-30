@echo off
setlocal enabledelayedexpansion

echo ============================================================
echo   NETWORK EVOLUTION ENGINE (NEE) - Windows 11 Launcher
echo ============================================================

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"
set "VENV_DIR=%ROOT_DIR%\backend\.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "PY312_EXE="

where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js is not installed or not in PATH.
    echo Please install Node.js 20+ LTS from https://nodejs.org/
    exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
    echo [ERROR] npm is not installed or not in PATH.
    exit /b 1
)

if not exist "%ROOT_DIR%\.env" (
    if exist "%ROOT_DIR%\.env.example" (
        copy /Y "%ROOT_DIR%\.env.example" "%ROOT_DIR%\.env" >nul
        echo [INFO] Created .env from .env.example
    )
)

echo [1/4] Checking Python 3.12 virtual environment...
if exist "%VENV_PY%" (
    "%VENV_PY%" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Existing virtual environment "%VENV_DIR%" is incompatible or not Python 3.12.
        "%VENV_PY%" --version 2>nul
        echo Please remove or rename "%VENV_DIR%" manually, then re-run start.bat.
        exit /b 1
    )
    echo [INFO] Using existing Python 3.12 virtual environment.
    goto :check_backend_deps
)

REM Discover Python 3.12 safely without silently falling back to 3.13/3.14
if defined NEE_PYTHON_EXE (
    "%NEE_PYTHON_EXE%" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>nul
    if not errorlevel 1 (
        set "PY312_EXE=%NEE_PYTHON_EXE%"
        echo [INFO] Using NEE_PYTHON_EXE: !PY312_EXE!
        goto :create_venv
    ) else (
        echo [ERROR] NEE_PYTHON_EXE is set to "%NEE_PYTHON_EXE%" but is not Python 3.12.
        exit /b 1
    )
)

py -3.12 -c "import sys; print(sys.executable)" >nul 2>nul
if not errorlevel 1 (
    for /f "usebackq delims=" %%I in (`py -3.12 -c "import sys; print(sys.executable)"`) do set "PY312_EXE=%%I"
    echo [INFO] Discovered Python 3.12 via py launcher: !PY312_EXE!
    goto :create_venv
)

where uv >nul 2>nul
if not errorlevel 1 (
    for /f "usebackq delims=" %%I in (`uv python find 3.12 2^>nul`) do set "PY312_EXE=%%I"
    if defined PY312_EXE (
        "!PY312_EXE!" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>nul
        if not errorlevel 1 (
            echo [INFO] Discovered Python 3.12 via uv: !PY312_EXE!
            goto :create_venv
        )
        set "PY312_EXE="
    )
)

where python >nul 2>nul
if not errorlevel 1 (
    python -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>nul
    if not errorlevel 1 (
        for /f "usebackq delims=" %%I in (`python -c "import sys; print(sys.executable)"`) do set "PY312_EXE=%%I"
        echo [INFO] Discovered Python 3.12 on PATH: !PY312_EXE!
        goto :create_venv
    )
)

echo [ERROR] Python 3.12 could not be found.
echo NEE pins backend dependencies tested on Python 3.12 and will not silently fall back to Python 3.13/3.14.
echo Fix options:
echo   1. Install Python 3.12 from https://www.python.org/downloads/
echo   2. Install Python 3.12 with uv: uv python install 3.12
echo   3. Set NEE_PYTHON_EXE to your python.exe (3.12) path before running start.bat
exit /b 1

:create_venv
echo [INFO] Creating Python 3.12 virtual environment in "%VENV_DIR%"...
"!PY312_EXE!" -m venv "%VENV_DIR%"
if errorlevel 1 (
    echo [ERROR] Failed to create virtual environment using "!PY312_EXE!".
    exit /b 1
)

:check_backend_deps
echo [2/4] Verifying backend Python dependencies...
"%VENV_PY%" -c "import fastapi, uvicorn, networkx, numpy, pandas, sqlalchemy, pydantic, pydantic_settings, dotenv, pytest, httpx" >nul 2>nul
if errorlevel 1 (
    echo [INFO] Installing backend requirements...
    "%VENV_PY%" -m pip install -r "%ROOT_DIR%\backend\requirements.txt"
    if errorlevel 1 (
        echo [ERROR] Failed to install backend dependencies.
        exit /b 1
    )
)

echo [3/4] Verifying frontend Node dependencies...
if not exist "%ROOT_DIR%\frontend\node_modules" (
    echo [INFO] Installing frontend npm dependencies via npm ci...
    pushd "%ROOT_DIR%\frontend"
    call npm ci
    if errorlevel 1 (
        popd
        echo [ERROR] Failed to install frontend dependencies.
        exit /b 1
    )
    popd
)

set "PORT_FILE=%TEMP%\nee_backend_port_%RANDOM%.txt"
"%VENV_PY%" "%ROOT_DIR%\scripts\find_free_port.py" 8000 8019 > "%PORT_FILE%"
if errorlevel 1 (
    del "%PORT_FILE%" >nul 2>nul
    echo [ERROR] Could not bind any free backend port in range 8000-8019.
    echo Check for Windows reserved ports with: netsh interface ipv4 show excludedportrange protocol=tcp
    exit /b 1
)
set /p NEE_BACKEND_PORT=<"%PORT_FILE%"
del "%PORT_FILE%" >nul 2>nul
if not defined NEE_BACKEND_PORT (
    echo [ERROR] Port discovery did not return a valid port.
    exit /b 1
)

set "VITE_PROXY_TARGET=http://127.0.0.1:%NEE_BACKEND_PORT%"
echo [4/4] Starting Backend (http://127.0.0.1:%NEE_BACKEND_PORT%) and Frontend (http://localhost:5173)...
start "NEE Backend (FastAPI)" /D "%ROOT_DIR%\backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port %NEE_BACKEND_PORT%"
ping -n 4 127.0.0.1 >nul
start "NEE Frontend (Vite)" /D "%ROOT_DIR%\frontend" cmd /k "npm run dev"

echo.
echo [READY] NEE Backend API:  http://127.0.0.1:%NEE_BACKEND_PORT%/docs
echo [READY] NEE Dashboard UI: http://localhost:5173
echo Close the spawned terminal windows to stop the servers.
endlocal
