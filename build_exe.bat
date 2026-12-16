@echo off
setlocal
cd /d "%~dp0"
rem Builds dist\Protos.exe (standalone, no Python needed to run it). Needs Python 3.7+ once, to build.
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY ( echo Python 3.7 or newer is needed to build. & pause & exit /b 1 )
%PY% -m pip install --upgrade pyinstaller dnfile || ( pause & exit /b 1 )
%PY% -m pip install cryptography || echo cryptography is optional: the built-in AES will be used.
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name Protos --add-data "maps;maps" --hidden-import protos.games.graces_f --collect-submodules protos run_exe_entry.py || ( pause & exit /b 1 )
echo.
echo Built: %~dp0dist\Protos.exe
echo Put Protos.exe in any folder. It writes local\ (your keys) and output\ next to itself.
pause
