@echo off
title Equity HQ - Setup
cd /d "%~dp0"
echo.
echo  ===== Equity HQ Fund Manager: one-time setup =====
echo.
where py >nul 2>nul
if %errorlevel%==0 (set PY=py -3) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo  Python is not installed.
    echo  1. Go to https://www.python.org/downloads/ and download Python 3.12 or newer.
    echo  2. When installing, TICK the box "Add python.exe to PATH".
    echo  3. Then double-click setup.bat again.
    echo.
    start https://www.python.org/downloads/
    pause
    exit /b 1
  )
  set PY=python
)
echo  Creating a private Python folder for the app (.venv)...
%PY% -m venv .venv
if errorlevel 1 (
  echo  Could not create .venv. Make sure Python 3.10+ is installed.
  pause
  exit /b 1
)
echo  Installing the libraries the app needs (takes 2-5 minutes)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo  Something went wrong installing libraries. Check your internet and run setup.bat again.
  pause
  exit /b 1
)
if not exist "%USERPROFILE%\.streamlit" mkdir "%USERPROFILE%\.streamlit"
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
  echo [general]> "%USERPROFILE%\.streamlit\credentials.toml"
  echo email = "">> "%USERPROFILE%\.streamlit\credentials.toml"
)
echo.
echo  ===== Setup finished! Now double-click start.bat =====
echo.
pause
