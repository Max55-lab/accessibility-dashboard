@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title NEXUS ACCESS

if not exist ".venv\Scripts\python.exe" (
    echo NEXUS ACCESS has not been installed yet.
    echo Run INSTALL_NEXUS_ACCESS_WINDOWS.bat first.
    pause
    exit /b 1
)

.venv\Scripts\python.exe -c "import sys,struct; assert sys.version_info >= (3,10) and struct.calcsize('P') == 8" >nul 2>nul
if errorlevel 1 (
    echo The virtual environment uses an unsupported Python version.
    echo Delete .venv and run INSTALL_NEXUS_ACCESS_WINDOWS.bat again.
    pause
    exit /b 1
)

.venv\Scripts\python.exe tools\doctor.py
if errorlevel 1 (
    echo.
    echo Required dependencies are missing. Run the installer again.
    pause
    exit /b 1
)

.venv\Scripts\python.exe main.py %*
if errorlevel 1 (
    echo.
    echo NEXUS ACCESS closed with an error.
    echo Check accessibility_dashboard.log in this folder.
    pause
    exit /b 1
)
