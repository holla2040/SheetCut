@echo off
rem Starts SheetCut on this PC. It contacts the real cutter only when you press Connect, and never starts a cut.
title SheetCut
cd /d "%~dp0"
set "PY="
py -3 -c "import sys; sys.exit(sys.version_info<(3,10))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info<(3,10))" >nul 2>&1 && set "PY=python"
if not defined PY goto nopython
%PY% -c "import numpy" >nul 2>&1 || goto nonumpy
%PY% -B -X utf8 app\server.py %*
if errorlevel 1 pause
exit /b
:nopython
echo.
echo   This PC needs Python 3.10 or newer.
echo   Get it from python.org/downloads, tick "Add python.exe to PATH" while installing,
echo   then open this file again.
echo.
pause
exit /b 1
:nonumpy
echo.
echo   Python is here, but it needs one add-on called numpy.
echo   Paste this line into this window or a terminal, then open this file again:
echo.
echo       %PY% -m pip install numpy
echo.
cmd /k
