@echo off
rem run.bat - one-place launcher for careerops-ru (details: README.md)
rem ASCII-only on purpose: cmd's parser splits lines inside multi-byte
rem UTF-8 (even with chcp 65001), so Russian lives in README.md instead.
setlocal
cd /d "%~dp0"

rem 1) Is Python installed and new enough?
rem    3.14+ REQUIRED: os.kill(pid, 0) is a liveness probe only from 3.14;
rem    on 3.13- it sends CTRL_C_EVENT -> lock fail-open (see README).
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] python not found. Install Python 3.14+ and add it to PATH.
    exit /b 1
)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 14) else 1)" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.14+ required, found:
    python --version
    echo Lock liveness probing is fail-open on older Windows Pythons.
    exit /b 1
)

rem 2) Required modules present?
python -c "import requests, yaml" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] missing requests / pyyaml. Install them:
    echo     python -m pip install requests pyyaml
    exit /b 1
)

rem 3) Hints + local dashboard API (http://127.0.0.1:8765)
echo Response waves:
echo     python core\wave.py --status      hh captcha queue, no lock
echo     python core\wave.py 5 --dry       hh wave without submit
echo.
python core\dashboard_api.py
endlocal
