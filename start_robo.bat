@echo off
cd /d "C:\App_SEI"
call .venv\Scripts\activate.bat
python robo_sei.py
pause