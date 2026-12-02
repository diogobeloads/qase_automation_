#!/usr/bin/env bash
# Roda o programa de qualquer pasta. Exemplo: ./rodar.sh --story PROJ-123 --mode prompt
set -e
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
  echo "Criando ambiente virtual e instalando dependências..."
  python3 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python main.py "$@"
