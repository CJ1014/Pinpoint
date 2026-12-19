@echo off
title PinPoint

REM ── Configure your model here ──────────────────────────────────────────────
set OLLAMA_MODEL=llama3.3:latest
REM set OLLAMA_BASE_URL=http://localhost:11434/v1
REM ───────────────────────────────────────────────────────────────────────────

REM Prefer the py launcher: the "python" name can be the Microsoft Store placeholder on Windows.
set PY=
where py >nul 2>nul
if not errorlevel 1 set PY=py
if not defined PY (
    where python >nul 2>nul
    if not errorlevel 1 set PY=python
)
if not defined PY (
    echo Python not found. Install from https://python.org and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

%PY% -m pip install -q -r requirements.txt
%PY% main.py %*
pause
