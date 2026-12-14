@echo off
rem ---------------------------------------------------------------------------
rem  Bish: one-click start. Double-click this file.
rem  It builds the website, starts the server and opens http://localhost:8000
rem  (set BISH_PORT to use another port)
rem  Close this window (or press Ctrl+C) to stop the server.
rem ---------------------------------------------------------------------------
setlocal
if not defined BISH_PORT set "BISH_PORT=8000"
cd /d "%~dp0"
title Bish server

rem Pick a Python that has the backend's packages. Plain "python" on this PC
rem can be a different version with nothing installed, so try 3.10 first.
set "PY="
py -3.10 -c "import fastapi, uvicorn" >nul 2>&1 && set "PY=py -3.10"
if not defined PY python -c "import fastapi, uvicorn" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo [!] Could not find a Python with FastAPI installed.
  echo     Install the backend once:  py -3.10 -m pip install -e core -e backend
  pause
  exit /b 1
)

echo [1/3] Building the website...
pushd frontend
if not exist node_modules (
  call npm install || goto :fail
)
rem Build against the real server (not the in-browser offline demo).
set "VITE_USE_API=1"
call npm run build || goto :fail
popd

echo [2/3] Opening your browser in a few seconds...
if not defined BISH_NO_BROWSER start "" cmd /c "timeout /t 6 /nobreak >nul & start http://localhost:%BISH_PORT%/login"

echo [3/3] Starting the server on http://localhost:%BISH_PORT%  (close this window to stop)
echo.
echo     Demo sign-in: officer@bish.demo  /  bish-demo-2026
echo     (all demo accounts are listed on the sign-in page)
echo.
rem Keep people signed in when the server restarts: make a private signing key once and reuse it.
rem (.bish-secret is git-ignored; delete it to sign everyone out.)
if not defined BISH_SECRET (
  if not exist ".bish-secret" %PY% -c "import secrets; open('.bish-secret','w').write(secrets.token_urlsafe(48))"
  set /p BISH_SECRET=<".bish-secret"
)
set "PYTHONPATH=%~dp0core;%~dp0backend"
%PY% -m uvicorn bish_api.main:app --app-dir backend --port %BISH_PORT%
goto :eof

:fail
popd
echo [!] The website build failed. See the messages above.
pause
exit /b 1
