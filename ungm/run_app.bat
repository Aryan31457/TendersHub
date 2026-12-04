@echo off
title UNGM Opportunities Marketplace
cd /d "%~dp0"

IF EXIST "..\venv\Scripts\activate.bat" (
    call "..\venv\Scripts\activate.bat"
) ELSE IF EXIST "venv\Scripts\activate.bat" (
    call "venv\Scripts\activate.bat"
) ELSE IF EXIST "..\Tender\venv\Scripts\activate.bat" (
    call "..\Tender\venv\Scripts\activate.bat"
)

echo ===================================================
echo     Starting UNGM Opportunities Marketplace
echo ===================================================
streamlit run app.py
pause
