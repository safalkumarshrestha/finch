@echo off
setlocal
cd /d "%~dp0"
if exist ..\.venv\Scripts\python.exe (
 ..\.venv\Scripts\python.exe classic.py
 goto done
)
where py >nul 2>&1
if errorlevel 1 goto python
py -3 classic.py
goto done
:python
python classic.py
:done
if errorlevel 1 (
 echo Finch needs Python 3.10 or newer with Tcl/Tk. See README.txt.
 pause
)
