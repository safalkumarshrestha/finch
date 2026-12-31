@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 goto python
py -3 -m venv .venv
goto install
:python
python -m venv .venv
:install
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
.venv\Scripts\python.exe -c "from finch.apps.windows_apps import Windows; Windows()"
if errorlevel 1 goto fail
echo Ready. Open Start.cmd.
pause
exit /b 0
:fail
echo Setup failed. Check Python, internet access and the messages above.
pause
exit /b 1
