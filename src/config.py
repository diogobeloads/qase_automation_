"""Leitura de variáveis de ambiente (.env) com validação clara."""

import os
from pathlib import Path

# Raiz do projeto (a pasta que contém main.py), independente de onde o terminal foi aberto.
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:  # python-dotenv é opcional se as variáveis já estão no ambiente
    pass


class ConfigError(RuntimeError):
    pass


def require_env(*names):
    """Retorna os valores das variáveis ou falha listando TODAS as que faltam."""
    missing = [n for n in names if not os.getenv(n)]
    if missing:
        raise ConfigError(
            "Variáveis de ambiente ausentes: "
            + ", ".join(missing)
            + ". Copie .env.example para .env e preencha."
        )
    values = [os.getenv(n) for n in names]
    return values[0] if len(values) == 1 else values
