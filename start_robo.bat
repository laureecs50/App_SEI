@echo off
chcp 65001 > nul
title Robô SEI-RN integrado ao painel
cd /d "%~dp0"

echo O robo agora e integrado ao painel para evitar abrir um segundo Chrome.
echo Iniciando o painel unico; a sessao do SEI fica na area "Robo e leitura SEI".
echo.
call "%~dp0iniciar_app.bat"
