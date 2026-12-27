@echo off
chcp 65001 > nul
title App SEI-RN - COADI-SPI-GAEB / SESAP
cd /d "%~dp0"

echo =====================================================
echo   INICIANDO PAINEL SEI-RN (SEAD-RN / SESAP-RN)
echo =====================================================
echo.

set "PYTHON_EXE="

:: 1. Procura o Python portatil na pasta vizinha ou na pasta do projeto
if exist "..\python_portatil\python\python.exe" set "PYTHON_EXE=..\python_portatil\python\python.exe"
if defined PYTHON_EXE goto python_found
if exist "python_portatil\python\python.exe" set "PYTHON_EXE=python_portatil\python\python.exe"
if defined PYTHON_EXE goto python_found

:: 2. Se nao houver Python portatil, usa ou cria a .venv local
if not defined PYTHON_EXE if exist ".venv\Scripts\python.exe" set "PYTHON_EXE=.venv\Scripts\python.exe"
if not defined PYTHON_EXE (
    where python > nul 2>&1
    if not errorlevel 1 (
        python -m venv .venv
        if exist ".venv\Scripts\python.exe" set "PYTHON_EXE=.venv\Scripts\python.exe"
    )
)
if not defined PYTHON_EXE (
    where py > nul 2>&1
    if not errorlevel 1 (
        py -3 -m venv .venv
        if exist ".venv\Scripts\python.exe" set "PYTHON_EXE=.venv\Scripts\python.exe"
    )
)
if defined PYTHON_EXE goto python_found
echo [ERRO] Nao foi possivel criar o ambiente virtual.
echo Instale Python 3 ou use a pasta python_portatil ao lado do projeto.
exit /b 1

:python_found
echo [OK] Python selecionado: %PYTHON_EXE%

:: 3. Verifica dependencias essenciais
::    CORRECAO: lista de modulos extraida para variavel (era duplicada no arquivo)
set "DEPS_ESSENCIAIS=streamlit selenium webdriver_manager pypdf docx dotenv requests httpx PIL pandas ollama pytesseract cv2 openpyxl dateutil loguru pytest"

"%PYTHON_EXE%" -c "import importlib.util,sys; mods=sys.argv[1].split(); sys.exit(0 if all(importlib.util.find_spec(m) for m in mods) else 1)" %DEPS_ESSENCIAIS% 2>nul
if not errorlevel 1 goto dependencias_prontas
echo.
echo [INFO] Instalando bibliotecas do requirements.txt (aguarde)...
:: CORRECAO: usa --user para evitar problemas de permissao em Python global
"%PYTHON_EXE%" -m pip install --disable-pip-version-check --user -r requirements.txt
if errorlevel 1 (
    echo [AVISO] pip install --user falhou; tentando sem --user...
    "%PYTHON_EXE%" -m pip install --disable-pip-version-check -r requirements.txt
    if errorlevel 1 exit /b 1
)
:: Re-verifica dependencias apos install
"%PYTHON_EXE%" -c "import importlib.util,sys; mods=sys.argv[1].split(); sys.exit(0 if all(importlib.util.find_spec(m) for m in mods) else 1)" %DEPS_ESSENCIAIS% 2>nul
if errorlevel 1 (
    echo [ERRO] A instalacao terminou, mas ainda faltam dependencias.
    echo Verifique a janela do terminal e sua conexao com a internet.
    exit /b 1
)

:dependencias_prontas

:: 4. Verifica binarios externos (Tesseract para OCR, Chrome para Selenium)
::    CORRECAO: antes nao verificava esses binarios; falhava silenciosamente
::    quando o robo tentava usar Selenium ou OCR
echo.
echo [INFO] Verificando binarios externos...
where tesseract > nul 2>&1
if errorlevel 1 (
    echo [AVISO] Tesseract nao encontrado no PATH.
    echo         OCR de PDFs digitalizados nao funcionara.
    echo         Instale em: https://github.com/UB-Mannheim/tesseract/wiki
)
where chrome > nul 2>&1
if errorlevel 1 (
    if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (
        echo [OK] Chrome encontrado em Program Files.
    ) else if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" (
        echo [OK] Chrome encontrado em Program Files ^(x86^).
    ) else if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" (
        echo [OK] Chrome encontrado em LocalAppData.
    ) else (
        echo [AVISO] Google Chrome nao encontrado.
        echo         O robo Selenium nao conseguira abrir o SEI.
        echo         Instale em: https://www.google.com/chrome/
    )
) else (
    echo [OK] Chrome encontrado no PATH.
)

:: 5. Garante as pastas operacionais
if not exist "dados" mkdir "dados"
if not exist "pdfs_processos" mkdir "pdfs_processos"
if not exist "templates" mkdir "templates"

echo.
echo [INFO] Iniciando o painel em segundo plano...
echo.

:: 6. Reutiliza painel saudavel ou escolhe uma porta local livre
set "APP_PORT=8501"

:verificar_painel_existente
netstat -ano | findstr /R /C:":%APP_PORT% .*LISTENING" > nul
if errorlevel 1 goto iniciar_painel
curl.exe --silent --fail --max-time 2 "http://127.0.0.1:%APP_PORT%/_stcore/health" -o nul
if not errorlevel 1 goto abrir_navegadores
set /a APP_PORT+=1
if %APP_PORT% LEQ 8510 goto verificar_painel_existente
echo [ERRO] Nenhuma porta local disponivel entre 8501 e 8510.
exit /b 1

:iniciar_painel
start "Painel SEI-RN COADI-SPI-GAEB" /min "%PYTHON_EXE%" -m streamlit run app.py --server.headless=true --server.address=127.0.0.1 --server.port=%APP_PORT% --browser.gatherUsageStats=false

:: Aguarda o servidor responder antes de abrir os dois sistemas
for /L %%i in (1,1,30) do (
    curl.exe --silent --fail --max-time 2 "http://127.0.0.1:%APP_PORT%/_stcore/health" -o nul
    if not errorlevel 1 goto abrir_navegadores
    ping.exe -n 2 127.0.0.1 > nul
)

echo [ERRO] O painel nao respondeu em http://localhost:%APP_PORT%.
echo Verifique a janela minimizada do Streamlit para consultar o erro.
exit /b 1

:abrir_navegadores
echo [OK] Painel disponivel em http://localhost:%APP_PORT%
echo [INFO] Abrindo somente o painel. A conexao unica fica na area "Robo e leitura SEI".
start "" "http://localhost:%APP_PORT%"
exit /b 0