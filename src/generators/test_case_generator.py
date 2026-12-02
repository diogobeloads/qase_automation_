import json

from src.integrations.ai_client import chamar_json
from src.models.schemas import ScenariosResponse
from src.utils.adf import adf_to_text

SYSTEM = "Você é especialista em testes de software, BDD e Gherkin."

SCHEMA = {
    "type": "object",
    "properties": {
        "scenarios": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "title": {"type": "string"},
                    "criterion_id": {"type": "string"},
                    "scenario_type": {
                        "type": "string",
                        "enum": ["positive", "negative", "validation", "alternative"],
                    },
                    "gherkin": {"type": "string"},
                    "needs_confirmation": {"type": "boolean"},
                },
                "required": [
                    "id", "title", "criterion_id", "scenario_type",
                    "gherkin", "needs_confirmation",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["scenarios"],
    "additionalProperties": False,
}


def montar_prompt(story, criterios):
    campos = story["fields"]
    descricao = adf_to_text(campos.get("description")) or "(sem descrição)"
    criterios_json = json.dumps([c.model_dump() for c in criterios], ensure_ascii=False)
    return f"""USER STORY {story["key"]}: {campos["summary"]}
{descricao}

CRITÉRIOS DE ACEITE:
{criterios_json}

Gere casos de teste em Gherkin. Regras:
1. Cada cenário tem ID CT01, CT02... único.
2. Cada cenário referencia um critério (criterion_id = CAxx).
3. Cubra cenários positivos, negativos e de validação.
4. O campo gherkin começa com "Scenario: <título>" e usa Given, When, Then e And.
5. Um objetivo principal por cenário (um único Scenario por caso).
6. Não invente regras de negócio; se faltar informação, needs_confirmation=true.
Escreva o texto dos passos em português."""


def gerar_cenarios(story, criterios, chamador=chamar_json):
    dados = chamador(SYSTEM, montar_prompt(story, criterios), "test_scenarios", SCHEMA)
    return ScenariosResponse.model_validate(dados).scenarios
