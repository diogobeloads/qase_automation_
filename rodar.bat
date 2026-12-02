@echo off
REM Roda o programa de qualquer pasta: entra na pasta do projeto, cria o ambiente na primeira vez e executa.
REM Exemplo: rodar.bat --story PROJ-123 --mode prompt
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Criando ambiente virtual e instalando dependencias...
  python -m venv .venv || goto :erro
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :erro
)
".venv\Scripts\python.exe" main.py %*
exit /b %errorlevel%
:erro
echo Falha ao preparar o ambiente. Confira se o Python 3.10+ esta instalado.
exit /b 1
