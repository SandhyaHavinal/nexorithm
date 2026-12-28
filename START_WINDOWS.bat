@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.10 -m venv .venv
  if errorlevel 1 goto :error
)
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
if errorlevel 1 goto :error
if not exist .env copy .env.example .env
echo Open http://127.0.0.1:5000 in your browser.
python app.py
goto :eof
:error
echo Setup failed. Check Python 3.10 and internet connection.
pause
