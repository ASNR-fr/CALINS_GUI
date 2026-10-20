@echo off
setlocal EnableExtensions

rem ---------------------------------------------------------------------------
rem  CALINS GUI launcher for Windows: double-click to start.
rem  First start: creates the Python environment and installs everything (needs
rem  an internet connection and Python 3.9+). Later starts are fast.
rem  From a terminal:  CALINS.bat --reset   rebuilds the environment
rem                    CALINS.bat --no-update   skips the CALINS update check
rem ---------------------------------------------------------------------------

cd /d "%~dp0"
set "LAUNCHER=%~dp0calins_gui\launch_calins_gui.py"
set "VENV_PYTHON=%~dp0.venv\Scripts\python.exe"
set "SYSTEM_PYTHON="
set "EXIT_CODE=0"

rem --reset must NOT run from the environment it deletes (Windows locks the running python.exe).
set "WANT_RESET="
if not "%~1"=="" for %%A in (%*) do if /I "%%~A"=="--reset" set "WANT_RESET=1"

rem Environment already built: use its Python directly.
if exist "%VENV_PYTHON%" if not defined WANT_RESET goto :use_venv

rem Otherwise look for a system Python 3.9+ (py launcher, python, python3).
rem The Microsoft Store "python" shortcut is rejected automatically by the version test.
for %%C in ("py -3" "python" "python3") do (
    if not defined SYSTEM_PYTHON (
        %%~C -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
        if not errorlevel 1 set "SYSTEM_PYTHON=%%~C"
    )
)
if not defined SYSTEM_PYTHON goto :no_python

%SYSTEM_PYTHON% "%LAUNCHER%" %*
set "EXIT_CODE=%ERRORLEVEL%"
goto :finish

:use_venv
"%VENV_PYTHON%" "%LAUNCHER%" %*
set "EXIT_CODE=%ERRORLEVEL%"
goto :finish

:no_python
echo.
echo CALINS needs Python 3.9 or newer, which was not found on this computer.
echo.
echo   1. Download Python from  https://www.python.org/downloads/windows/
echo   2. Run the installer and TICK "Add python.exe to PATH" on its first page.
echo   3. Double-click CALINS.bat again.
echo.
set "EXIT_CODE=1"

:finish
if not "%EXIT_CODE%"=="0" (
    echo.
    echo CALINS GUI stopped with error code %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%
