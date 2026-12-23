@echo off
rem O comando do estudio no Windows: acha o Python 3.11 ou mais novo e chama painel\comando.py. A lista dos comandos esta em bin\estudio.
setlocal
set "PYTHONUTF8=1"
set "CORPO=%~dp0..\painel\comando.py"
if defined ESTUDIO_PYTHON goto escolhido
python -c "import tomllib" >nul 2>nul
if not errorlevel 1 goto python
py -3 -c "import tomllib" >nul 2>nul
if not errorlevel 1 goto py
echo estudio: instale o Python 3.11 ou mais novo, de python.org, e abra o terminal de novo. 1>&2
exit /b 1

:escolhido
"%ESTUDIO_PYTHON%" "%CORPO%" %*
exit /b %errorlevel%

:python
python "%CORPO%" %*
exit /b %errorlevel%

:py
py -3 "%CORPO%" %*
exit /b %errorlevel%
