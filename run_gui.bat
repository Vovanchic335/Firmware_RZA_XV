@echo off
chcp 65001 >nul
cd /d "%~dp0gui"
if not exist ".venv" (
    echo Creating virtual environment...
    python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
python main.py