@echo off
title Equity HQ - DEMO mode (made-up data)
cd /d "%~dp0"
set FM_DEMO=1
set FM_DB=%~dp0data\demo.db
".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8502
pause
