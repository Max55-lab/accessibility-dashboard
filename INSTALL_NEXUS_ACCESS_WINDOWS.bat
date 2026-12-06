@echo off
setlocal EnableExtensions
cd /d "%~dp0"

 title NEXUS ACCESS - Installer
 echo ================================================
 echo              NEXUS ACCESS
 echo          Windows 10 / Windows 11
 echo ================================================
 echo.

where py >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python Launcher was not found.
    echo Install 64-bit Python 3.10 or newer from https://www.python.org/downloads/
    echo During installation enable: Add python.exe to PATH and Python Launcher.
    goto :fail
)

set "PYTHON_CMD="
py -3.14 -c "import sys,struct; assert sys.version_info >= (3,10) and struct.calcsize('P') == 8" >nul 2>nul
if not errorlevel 1 set "PYTHON_CMD=py -3.14"
if not defined PYTHON_CMD py -3.13 -c "import sys,struct; assert sys.version_info >= (3,10) and struct.calcsize('P') == 8" >nul 2>nul
if not defined PYTHON_CMD if not errorlevel 1 set "PYTHON_CMD=py -3.13"
if not defined PYTHON_CMD py -3.12 -c "import sys,struct; assert sys.version_info >= (3,10) and struct.calcsize('P') == 8" >nul 2>nul
if not defined PYTHON_CMD if not errorlevel 1 set "PYTHON_CMD=py -3.12"
if not defined PYTHON_CMD py -3.11 -c "import sys,struct; assert sys.version_info >= (3,10) and struct.calcsize('P') == 8" >nul 2>nul
if not defined PYTHON_CMD if not errorlevel 1 set "PYTHON_CMD=py -3.11"
if not defined PYTHON_CMD py -3.10 -c "import sys,struct; assert sys.version_info >= (3,10) and struct.calcsize('P') == 8" >nul 2>nul
if not defined PYTHON_CMD if not errorlevel 1 set "PYTHON_CMD=py -3.10"
if not defined PYTHON_CMD python -c "import sys,struct; assert sys.version_info >= (3,10) and struct.calcsize('P') == 8" >nul 2>nul
if not defined PYTHON_CMD if not errorlevel 1 set "PYTHON_CMD=python"

if not defined PYTHON_CMD (
    echo [ERROR] A supported 64-bit Python 3.10+ installation was not found.
    echo NEXUS ACCESS is tested with Python 3.13 and also supports 3.10-3.14.
    echo Install 64-bit Python 3.13 (recommended), then run this installer again.
    goto :fail
)

echo [1/4] Creating isolated Python environment...
if not exist ".venv\Scripts\python.exe" (
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 goto :error
) else (
    .venv\Scripts\python.exe -c "import sys,struct; assert sys.version_info >= (3,10) and struct.calcsize('P') == 8" >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Existing .venv uses an unsupported or 32-bit Python.
        echo Delete the .venv folder and run this installer again.
        goto :fail
    )
)

echo [2/4] Updating pip and build tools...
.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto :error

echo [3/4] Installing NEXUS ACCESS and Windows support...
.venv\Scripts\python.exe -m pip install -e ".[dev,native]"
if errorlevel 1 goto :error

echo [4/4] Checking required dependencies...
.venv\Scripts\python.exe tools\doctor.py
if errorlevel 1 goto :error

echo.
echo [SUCCESS] Installation completed.
echo Start NEXUS ACCESS with RUN_NEXUS_ACCESS_WINDOWS.bat
 echo This installation does not enable camera or microphone automatically.
echo.
pause
exit /b 0

:error
echo.
echo [ERROR] Installation failed. Keep this window open and copy the full error.
echo Check that 64-bit Python 3.10+ is installed and that this folder is writable.
:fail
pause
exit /b 1
