@echo off
REM ==========================================================================
REM  PriceLens BH - one-click start (Windows)
REM  Double-click this file. First run: about 2-3 minutes (installs packages).
REM  Later runs: a few seconds. Close this window to stop the app.
REM ==========================================================================
setlocal
cd /d "%~dp0"
title PriceLens BH
set "APP=src\dashboard\page.py"

echo.
echo  === PriceLens BH ===
echo.

REM --- 1. Find Python: 3.12 or 3.13 first ----------------------------------
REM  The document search (questions about the laws and guides) needs a Python
REM  older than 3.14, because its embedding library does not install on 3.14.
set "PY="
py -3.12 --version >nul 2>nul && set "PY=py -3.12"
if not defined PY py -3.13 --version >nul 2>nul && set "PY=py -3.13"
if not defined PY py --version >nul 2>nul && set "PY=py"
if not defined PY python --version >nul 2>nul && set "PY=python"
if not defined PY (
    echo  Python is not installed on this computer.
    echo  Install Python 3.12 from https://www.python.org/downloads/
    echo  and tick "Add python.exe to PATH", then double-click this file again.
    goto :fail
)
set "PY_OLDER=0"
%PY% -c "import sys; sys.exit(sys.version_info >= (3, 14))" >nul 2>nul && set "PY_OLDER=1"

REM --- 2. Choose and create the project environment (first run only) --------
REM  .venv is the usual environment. If it was made with Python 3.14 or newer
REM  and this computer also has 3.12 or 3.13, a second environment, .venv312,
REM  is used instead, so the document search works. .venv itself is kept.
set "VENV=.venv"
if not exist ".venv\Scripts\python.exe" goto :venv_chosen
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info >= (3, 14))" >nul 2>nul
if not errorlevel 1 goto :venv_chosen
if "%PY_OLDER%"=="1" set "VENV=.venv312"
:venv_chosen
if not exist "%VENV%\Scripts\python.exe" (
    echo  [1/4] Creating the Python environment in %VENV% - first run only...
    %PY% -m venv "%VENV%" || goto :fail
) else (
    echo  [1/4] Python environment found: %VENV%
)
set "VPY=%VENV%\Scripts\python.exe"
"%VPY%" -c "import sys; print('        Python', sys.version.split()[0])"
"%VPY%" -c "import sys; sys.exit(sys.version_info >= (3, 14))" >nul 2>nul
if errorlevel 1 (
    echo        Note: questions about the documents need Python 3.12, and this computer
    echo        only has a newer one. The rest of the app works. To turn the document
    echo        search on, install Python 3.12 from https://www.python.org/downloads/
    echo        and double-click this file again.
)

REM --- 3. Install the packages listed in requirements.txt -------------------
echo  [2/4] Checking packages - the first run takes a few minutes...
"%VPY%" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :fail

REM --- 4. Dataset 3 check and data preparation ------------------------------
echo  [3/4] Checking the data files...
"%VPY%" -m scripts.download_sources
echo        The app also runs without Dataset 3; only the weights are then missing.
if not exist "data\processed" mkdir "data\processed"
"%VPY%" -m src.pipeline.run > "data\processed\pipeline_log.txt" 2>&1
if errorlevel 1 (
    type "data\processed\pipeline_log.txt"
    goto :fail
)
echo        Data prepared - details in data\processed\quality_report.md

REM --- 5. Skip Streamlit's first-run email question --------------------------
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
    if not exist "%USERPROFILE%\.streamlit" mkdir "%USERPROFILE%\.streamlit"
    > "%USERPROFILE%\.streamlit\credentials.toml" echo [general]
    >> "%USERPROFILE%\.streamlit\credentials.toml" echo email = ""
)

REM --- 6. Start the app -----------------------------------------------------
echo  [4/4] Opening PriceLens BH in your browser. Close this window to stop it.
echo.
"%VPY%" -m streamlit run "%APP%"
goto :eof

:fail
echo.
echo  Something went wrong. Take a screenshot of this window and send it to the group.
pause
exit /b 1
