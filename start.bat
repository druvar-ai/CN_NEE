@echo off
setlocal enabledelayedexpansion

echo ============================================================
echo   NETWORK EVOLUTION ENGINE (NEE) - Windows 11 Launcher
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.12+ from https://www.python.org/downloads/
    exit /b 1
)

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

if not exist ".env" (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        echo [INFO] Created .env from .env.example
    )
)

echo [1/4] Checking Python virtual environment...
if not exist "backend\.venv\Scripts\python.exe" (
    echo [INFO] Creating Python virtual environment in backend\.venv...
    py -3.12 -m venv backend\.venv 2>nul
    if errorlevel 1 (
        python -m venv backend\.venv
    )
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        exit /b 1
    )
)

echo [2/4] Verifying backend Python dependencies...
backend\.venv\Scripts\python.exe -c "import fastapi, networkx, numpy, pandas, sqlalchemy, pydantic" 2>nul
if errorlevel 1 (
    echo [INFO] Installing backend requirements...
    backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install backend dependencies.
        exit /b 1
    )
)

echo [3/4] Verifying frontend Node dependencies...
if not exist "frontend\node_modules" (
    echo [INFO] Installing frontend npm dependencies...
    pushd frontend
    call npm install
    if errorlevel 1 (
        popd
        echo [ERROR] Failed to install frontend dependencies.
        exit /b 1
    )
    popd
)

for /f "usebackq delims=" %%P in (`backend\.venv\Scripts\python.exe -c "import socket; ports=range(8000,8020); p=next((x for x in ports if socket.socket().connect_ex(('127.0.0.1',x))!=0), 8000); print(p)"`) do set NEE_BACKEND_PORT=%%P
if "%NEE_BACKEND_PORT%"=="" set NEE_BACKEND_PORT=8000

echo [4/4] Starting Backend (http://127.0.0.1:%NEE_BACKEND_PORT%) and Frontend (http://localhost:5173)...
start "NEE Backend (FastAPI)" cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port %NEE_BACKEND_PORT%"
timeout /t 3 /nobreak >nul
start "NEE Frontend (Vite)" cmd /k "cd /d %~dp0frontend && set VITE_PROXY_TARGET=http://127.0.0.1:%NEE_BACKEND_PORT% && npm run dev"

echo.
echo [READY] NEE Backend API:  http://127.0.0.1:%NEE_BACKEND_PORT%/docs
echo [READY] NEE Dashboard UI: http://localhost:5173
echo Close the spawned terminal windows to stop the servers.
endlocal
