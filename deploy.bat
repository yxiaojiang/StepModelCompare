@echo off
setlocal
chcp 65001 >nul 2>nul
pushd "%~dp0"

py -3.13 --version >nul 2>nul
if not errorlevel 1 goto RUN_PY313

where python >nul 2>nul
if not errorlevel 1 goto RUN_PYTHON

echo [ERROR] Python 3.13 was not found. Please install Python 3.13 and try again.
popd
pause
exit /b 1

:RUN_PY313
py -3.13 Tools\Scripts\DeployPanelServer.py
set "RESULT=%ERRORLEVEL%"
goto FINISH

:RUN_PYTHON
python Tools\Scripts\DeployPanelServer.py
set "RESULT=%ERRORLEVEL%"

:FINISH
popd
if not "%RESULT%"=="0" pause
exit /b %RESULT%
