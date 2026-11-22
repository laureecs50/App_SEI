@echo off
chcp 65001 > nul
title Robô SEI-RN - Varredura Automática
cd /d "%~dp0"

echo =====================================================
echo   ROBÔ SEI-RN - VARREDURA E ANÁLISE AUTOMÁTICA
echo =====================================================
echo.

set "PYTHON_EXE=python"
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else if exist "..\python_portatil\python\python.exe" (
    set "PYTHON_EXE=..\python_portatil\python\python.exe"
)

"%PYTHON_EXE%" robo_sei.py
pause
