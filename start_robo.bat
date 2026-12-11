@echo off
chcp 65001 > nul
title Robô SEI-RN integrado ao painel
cd /d "%~dp0"

echo O robo agora e integrado ao painel para evitar abrir um segundo Chrome.
echo Iniciando o painel unico; conecte-se ao SEI pela area "Analise de processo".
echo.
call "%~dp0iniciar_app.bat"
