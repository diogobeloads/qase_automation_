from src.integrations.ai_client import chamar_json
from src.models.schemas import CriteriaResponse
from src.utils.adf import adf_to_text

SYSTEM = "Você é especialista em QA, requisitos e critérios de aceite."

SCHEMA = {
    "type": "object",
    "properties": {
        "criteria": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "description": {"type": "string"},
                    "needs_confirmation": {"type": "boolean"},
                },
                "required": ["id", "description", "needs_confirmation"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["criteria"],
    "additionalProperties": False,
}


def montar_prompt(story):
    campos = story["fields"]
    descricao = adf_to_text(campos.get("description")) or "(sem descrição)"
    return f"""Analise a seguinte User Story:

ID: {story["key"]}
Título: {campos["summary"]}
Descrição:
{descricao}

Gere critérios de aceite seguindo estas regras:
1. Cada critério tem um ID no formato CA01, CA02...
2. Cada critério é objetivo e verificável.
3. Não invente regras de negócio ausentes na história.
4. Marque needs_confirmation=true quando a história não deixar o comportamento claro.
5. Considere comportamentos positivos e negativos.
Responda em português."""


def gerar_criterios(story, chamador=chamar_json):
    dados = chamador(SYSTEM, montar_prompt(story), "acceptance_criteria", SCHEMA)
    return CriteriaResponse.model_validate(dados).criteria
