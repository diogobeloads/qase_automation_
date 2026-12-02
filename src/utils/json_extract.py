"""Extrai o JSON de um texto colado de um chat (com ou sem bloco ```json)."""

import json


def extrair_json(texto):
    texto = texto.strip()
    inicio, fim = texto.find("{"), texto.rfind("}")
    if inicio == -1:
        raise ValueError(
            "Não encontrei um JSON no arquivo de resposta. "
            "Cole a resposta completa do chat, começando em { e terminando em }."
        )
    if fim <= inicio:
        raise ValueError(
            "O JSON da resposta parece cortado (falta o } final). "
            "Peça ao chat para continuar e cole a resposta completa."
        )
    try:
        return json.loads(texto[inicio:fim + 1])
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"JSON inválido na resposta colada (linha {exc.lineno}, coluna {exc.colno}): "
            f"{exc.msg}. Confira se a resposta do chat não foi cortada."
        ) from exc
