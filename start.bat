@echo off
title Equity HQ - Fund Manager (keep this window open)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo  Please run setup.bat first.
  pause
  exit /b 1
)
echo.
echo  Equity HQ is starting... your browser will open at http://localhost:8501
echo  Keep this black window open while you use the app. Close it to stop the app.
echo.
".venv\Scripts\python.exe" -m streamlit run app.py
pause
