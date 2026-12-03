@echo off
title FACTEX AI Installer
cd /d "%~dp0"
echo Checking Python...
py -3.11 --version
if errorlevel 1 (
 echo Python 3.11 was not found. Install Python 3.11 from https://www.python.org/downloads/release/python-3119/
 echo IMPORTANT: tick "Add python.exe to PATH" during installation.
 pause
 exit /b 1
)
echo Creating virtual environment...
py -3.11 -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
 echo Installation failed. Check your internet connection and try again.
 pause
 exit /b 1
)
echo.
echo FACTEX AI installation complete!
pause
