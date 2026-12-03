@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "PROJECT_DIR=%~dp0"
set "VIRTUAL_ENV=%PROJECT_DIR%.venv"
set "PYTHON=%VIRTUAL_ENV%\Scripts\python.exe"

if not exist "%PYTHON%" (
    >&2 echo Virtual environment interpreter not found: "%PYTHON%"
    >&2 echo Create a .venv for Windows and install requirements.txt; see README.md.
    exit /b 1
)

pushd "%PROJECT_DIR%" || (
    >&2 echo Could not change directory to "%PROJECT_DIR%".
    exit /b 1
)

set "PATH=%VIRTUAL_ENV%\Scripts;%PATH%"
set "PYTHONHOME="
set "PYTHONDONTWRITEBYTECODE=1"
"%PYTHON%" main.py %*
set "EXIT_CODE=%ERRORLEVEL%"
popd
exit /b %EXIT_CODE%
