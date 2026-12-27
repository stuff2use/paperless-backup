@echo off
rem Builds Paperless-Backup.exe in this folder and replaces the old one.
rem Needs Python 3.10 or newer. "build.bat nopause" does not wait at the end.
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
set "EXE=Paperless-Backup.exe"

if exist "%EXE%" (
    2>nul (>>"%EXE%" (call )) || (
        echo %EXE% is still open. Please close it and try again.
        goto failed
    )
)

"%PY%" -m pip --version >nul 2>&1
if errorlevel 1 (
    echo Creating the build environment ...
    where py >nul 2>&1 && (py -3 -m venv --clear .venv) || (python -m venv --clear .venv)
    if not exist "%PY%" (
        echo Python was not found. Get it from https://www.python.org/downloads/
        goto failed
    )
)
"%PY%" -m pip install -q --disable-pip-version-check -r requirements.txt || goto failed

echo Building ...
"%PY%" -m PyInstaller --noconfirm --clean --log-level WARN --onefile --windowed --name Paperless-Backup --add-data "%CD%\paperless-backup.sh;." --workpath build\work --specpath build --distpath build\dist paperless_backup.py || goto failed

echo Checking ...
start "" /wait "build\dist\%EXE%" --selftest
if errorlevel 1 (
    echo The new program does not start. The old one was kept.
    goto failed
)
move /y "build\dist\%EXE%" "%EXE%" >nul || goto failed
rmdir /s /q build
if exist __pycache__ rmdir /s /q __pycache__

echo Done: %CD%\%EXE%
if /i not "%~1"=="nopause" pause
exit /b 0

:failed
echo BUILD FAILED
if /i not "%~1"=="nopause" pause
exit /b 1
