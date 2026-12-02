"""Camada fina sobre a API da OpenAI com Structured Outputs.

O import do SDK é tardio para o resto do projeto (validadores, testes,
dry-run) funcionar mesmo sem o pacote `openai` instalado.
"""

import json
import os

from src.config import require_env


def chamar_json(system, user, schema_name, schema, client=None):
    """Chama o modelo exigindo JSON que respeite `schema` (strict) e devolve dict."""
    if client is None:
        from openai import OpenAI  # import tardio

        client = OpenAI(api_key=require_env("OPENAI_API_KEY"))

    response = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": schema},
        },
    )
    conteudo = response.choices[0].message.content
    try:
        return json.loads(conteudo)
    except json.JSONDecodeError as exc:
        raise ValueError(f"A IA devolveu um JSON inválido: {exc}") from exc
