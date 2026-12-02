"""Prompt único (critérios + cenários) para colar em qualquer chat de IA."""

from src.utils.adf import adf_to_text

FORMATO = """FORMATO DA RESPOSTA
Responda SOMENTE com um JSON válido, sem texto antes ou depois (pode estar dentro de um bloco de código), exatamente neste formato:

{
  "criteria": [
    {"id": "CA01", "description": "O sistema deve ...", "needs_confirmation": false}
  ],
  "scenarios": [
    {
      "id": "CT01",
      "title": "Título curto do cenário",
      "criterion_id": "CA01",
      "scenario_type": "positive",
      "gherkin": "Scenario: Título curto do cenário\\nGiven que ...\\nWhen ...\\nThen ...",
      "needs_confirmation": false
    }
  ]
}

Regras do JSON:
- scenario_type é um destes: positive, negative, validation, alternative.
- O campo gherkin é UMA string, com as linhas separadas por \\n, começando com "Scenario: ".
- Use Given, When, Then e And (em inglês), com o texto dos passos em português.
- Cada cenário tem um único Scenario e um objetivo principal.
- criterion_id deve ser o id de um critério existente em "criteria"."""


def montar_prompt_manual(story):
    campos = story["fields"]
    descricao = adf_to_text(campos.get("description")) or "(sem descrição)"
    return f"""Você é especialista em QA, requisitos, BDD e Gherkin.

USER STORY {story["key"]}: {campos["summary"]}
Descrição:
{descricao}

TAREFA
1. Gere critérios de aceite: ids CA01, CA02..., objetivos e verificáveis.
2. Para cada critério, gere cenários de teste em Gherkin: ids CT01, CT02..., cobrindo casos positivos, negativos e de validação.
3. NÃO invente regras de negócio ausentes na história. Quando o comportamento não estiver claro, marque needs_confirmation como true.

{FORMATO}
"""
