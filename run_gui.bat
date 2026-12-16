@echo off
setlocal
cd /d "%~dp0"
rem Pick ONE interpreter and use it for everything: the py launcher first, then python.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo Python 3.7 or newer is needed. Get it from https://www.python.org/downloads/
  pause & exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,7) else 1)" || (
  echo This Python is too old. Python 3.7 or newer is needed.
  pause & exit /b 1
)
%PY% -c "import sys; print('Using Python', sys.version.split()[0], 'at', sys.executable)"
%PY% -c "import tkinter" 2>nul || (
  echo This Python has no tkinter. Install Python from python.org with the "tcl/tk" option.
  pause & exit /b 1
)
%PY% -c "import dnfile" 2>nul || (
  echo Installing requirements into this Python...
  %PY% -m pip install dnfile
  %PY% -m pip install cryptography || echo cryptography is optional: the built-in AES will be used.
)
%PY% -m protos.gui
if errorlevel 1 pause
