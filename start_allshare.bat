@echo off
setlocal
chcp 65001 >nul 2>&1
title Perdanga AllShare
pushd "%~dp0"

set "VENV_PY=.venv\Scripts\python.exe"
set "BASE_PYTHON="
set "UV_BIN="
set "EXIT_CODE=0"

if exist "%VENV_PY%" (
    "%VENV_PY%" -c "import sys, ssl, urllib.request, logging; raise SystemExit(0 if sys.version_info >= (3, 9) and hasattr(logging, 'Logger') else 1)" >nul 2>&1
    if not errorlevel 1 goto :ensure_pip
    echo [SETUP] Existing .venv is broken or incompatible. Rebuilding...
    rmdir /s /q ".venv" 2>nul
)

call :find_python
if defined BASE_PYTHON goto :create_venv

call :find_uv
if defined UV_BIN (
    echo [SETUP] Python not found. Provisioning .venv via uv...
    "%UV_BIN%" venv ".venv" --python 3.12 --seed
    if exist "%VENV_PY%" (
        "%VENV_PY%" -c "import sys, ssl, urllib.request, logging; raise SystemExit(0 if sys.version_info >= (3, 9) and hasattr(logging, 'Logger') else 1)" >nul 2>&1
        if not errorlevel 1 goto :ensure_pip
    )
)

echo [SETUP] Python 3.9+ not found. Attempting automatic installation...
where winget >nul 2>&1
if not errorlevel 1 (
    echo [SETUP] Installing Python 3.12 via winget...
    winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
    call :find_python
    if defined BASE_PYTHON goto :create_venv

    winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
    call :find_python
    if defined BASE_PYTHON goto :create_venv
)

echo [SETUP] Downloading official Python 3.12.8 installer...
set "PY_URL=https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe"
if /i "%PROCESSOR_ARCHITECTURE%"=="x86" if not defined PROCESSOR_ARCHITEW6432 (
    set "PY_URL=https://www.python.org/ftp/python/3.12.8/python-3.12.8.exe"
)
set "PY_INSTALLER=%TEMP%\perdanga-python-3.12.8.exe"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri '%PY_URL%' -OutFile '%PY_INSTALLER%' -UseBasicParsing"
if exist "%PY_INSTALLER%" (
    echo [SETUP] Installing Python 3.12.8 silently...
    "%PY_INSTALLER%" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0
    del /f /q "%PY_INSTALLER%" 2>nul
)

call :find_python
if not defined BASE_PYTHON (
    echo [ERROR] Could not find or install Python 3.9+.
    echo         Please install Python 3.9+ from https://www.python.org/downloads/ and re-run this script.
    goto :fail
)

:create_venv
echo [SETUP] Creating virtual environment (.venv)...
"%BASE_PYTHON%" -m venv ".venv"
if errorlevel 1 (
    echo [SETUP] Retrying venv creation without pip...
    "%BASE_PYTHON%" -m venv --without-pip ".venv"
)
"%VENV_PY%" -c "import sys, ssl, urllib.request, logging; raise SystemExit(0 if sys.version_info >= (3, 9) and hasattr(logging, 'Logger') else 1)" >nul 2>&1
if errorlevel 1 (
    call :find_uv
    if defined UV_BIN (
        echo [SETUP] Retrying .venv creation via uv...
        rmdir /s /q ".venv" 2>nul
        "%UV_BIN%" venv ".venv" --python 3.12 --seed
    )
)
"%VENV_PY%" -c "import sys, ssl, urllib.request, logging; raise SystemExit(0 if sys.version_info >= (3, 9) and hasattr(logging, 'Logger') else 1)" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Failed to create a working Python virtual environment.
    goto :fail
)

:ensure_pip
"%VENV_PY%" -m pip --version >nul 2>&1
if not errorlevel 1 goto :ensure_deps

echo [SETUP] Installing pip into .venv...
"%VENV_PY%" -m ensurepip --upgrade >nul 2>&1
"%VENV_PY%" -m pip --version >nul 2>&1
if not errorlevel 1 goto :ensure_deps

echo [SETUP] Bootstrapping pip via get-pip.py...
set "GET_PIP=%TEMP%\perdanga-get-pip.py"
"%VENV_PY%" -c "import urllib.request; urllib.request.urlretrieve('https://bootstrap.pypa.io/get-pip.py', r'%GET_PIP%')"
if exist "%GET_PIP%" (
    "%VENV_PY%" "%GET_PIP%"
    del /f /q "%GET_PIP%" 2>nul
)
"%VENV_PY%" -m pip --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] pip is unavailable inside .venv. Check internet connection and retry.
    goto :fail
)

:ensure_deps
if not exist "requirements.txt" goto :run_app

"%VENV_PY%" -c "import hashlib, importlib.metadata, pathlib, re; req = pathlib.Path('requirements.txt'); stamp = pathlib.Path('.venv/.req_hash'); h = hashlib.sha256(req.read_bytes()).hexdigest(); pkgs = [re.split(r'[<>=!~;\[\s]', l.strip())[0] for l in req.read_text(encoding='utf-8').splitlines() if l.strip() and not l.strip().startswith('#')]; ok = stamp.exists() and stamp.read_text().strip() == h and all(importlib.metadata.distribution(p) for p in pkgs if p); raise SystemExit(0 if ok else 1)" >nul 2>&1
if not errorlevel 1 goto :run_app

echo [SETUP] Installing required Python packages...
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install packages from requirements.txt.
    goto :fail
)
"%VENV_PY%" -c "import hashlib, pathlib; pathlib.Path('.venv/.req_hash').write_text(hashlib.sha256(pathlib.Path('requirements.txt').read_bytes()).hexdigest())"

:run_app
"%VENV_PY%" run.py
set "EXIT_CODE=%errorlevel%"
goto :done

:fail
set "EXIT_CODE=1"

:done
popd
pause
exit /b %EXIT_CODE%

:find_python
set "BASE_PYTHON="
for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do (
    if not defined BASE_PYTHON call :try_python "%%P"
)
if defined BASE_PYTHON goto :eof

for /f "delims=" %%P in ('where python 2^>nul') do (
    if not defined BASE_PYTHON call :try_python "%%P"
)
if defined BASE_PYTHON goto :eof

for /f "delims=" %%P in ('where python3 2^>nul') do (
    if not defined BASE_PYTHON call :try_python "%%P"
)
if defined BASE_PYTHON goto :eof

for /d %%D in ("%LocalAppData%\Programs\Python\Python3*") do (
    if not defined BASE_PYTHON call :try_python "%%D\python.exe"
)
if defined BASE_PYTHON goto :eof

for /d %%D in ("%ProgramFiles%\Python3*") do (
    if not defined BASE_PYTHON call :try_python "%%D\python.exe"
)
if defined BASE_PYTHON goto :eof

for /d %%D in ("%ProgramFiles(x86)%\Python3*") do (
    if not defined BASE_PYTHON call :try_python "%%D\python.exe"
)
if defined BASE_PYTHON goto :eof

for /d %%D in ("%AppData%\uv\python\cpython-3*") do (
    if not defined BASE_PYTHON call :try_python "%%D\python.exe"
)
if defined BASE_PYTHON goto :eof

for /d %%D in ("%LocalAppData%\uv\python\cpython-3*") do (
    if not defined BASE_PYTHON call :try_python "%%D\python.exe"
)
if defined BASE_PYTHON goto :eof

for /d %%D in ("%UserProfile%\.pyenv\pyenv-win\versions\3*") do (
    if not defined BASE_PYTHON call :try_python "%%D\python.exe"
)
if defined BASE_PYTHON goto :eof

for /d %%D in ("C:\Python3*") do (
    if not defined BASE_PYTHON call :try_python "%%D\python.exe"
)
goto :eof

:try_python
if not exist "%~1" goto :eof
"%~1" -c "import sys, venv, ssl, urllib.request, logging; raise SystemExit(0 if sys.version_info >= (3, 9) and hasattr(logging, 'Logger') else 1)" >nul 2>&1
if not errorlevel 1 set "BASE_PYTHON=%~1"
goto :eof

:find_uv
set "UV_BIN="
for /f "delims=" %%U in ('where uv 2^>nul') do (
    if not defined UV_BIN if exist "%%U" set "UV_BIN=%%U"
)
if defined UV_BIN goto :eof
if exist "%UserProfile%\.local\bin\uv.exe" set "UV_BIN=%UserProfile%\.local\bin\uv.exe"
if defined UV_BIN goto :eof
if exist "%LocalAppData%\Microsoft\WinGet\Links\uv.exe" set "UV_BIN=%LocalAppData%\Microsoft\WinGet\Links\uv.exe"
goto :eof
