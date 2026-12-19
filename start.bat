@echo off
title PinPoint
cd /d "%~dp0"

REM PinPoint chat app: opens in your browser at http://127.0.0.1:8765/
REM Needs Ollama running (the Ollama app from the Start menu) and one model, e.g.
REM     ollama pull llama3.1:8b
REM The old console app (autonomous sessions, tools) is start_legacy.bat.

REM Prefer the py launcher: "python" can be the Microsoft Store placeholder on Windows.
set PY=
where py >nul 2>nul
if not errorlevel 1 set PY=py
if not defined PY (
    where python >nul 2>nul
    if not errorlevel 1 set PY=python
)
if not defined PY (
    echo Python not found. Install it from https://python.org and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

%PY% -m pinpoint.app %*
if errorlevel 1 pause
