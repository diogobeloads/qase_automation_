import json

import pytest

from src.generators.manual_prompt import montar_prompt_manual
from src.services.automation_service import AutomationService
from src.services.registry import Registry
from src.utils.json_extract import extrair_json

RESPOSTA = {
    "criteria": [
        {"id": "CA01", "description": "Permite cadastrar", "needs_confirmation": False},
        {"id": "CA02", "description": "Bloqueia duplicado", "needs_confirmation": True},
    ],
    "scenarios": [
        {"id": "CT01", "title": "Cadastro ok", "criterion_id": "CA01",
         "scenario_type": "positive",
         "gherkin": "Scenario: Cadastro ok\nGiven que estou logado\nWhen cadastro\nThen vejo sucesso",
         "needs_confirmation": False},
        {"id": "CT02", "title": "Quebrado", "criterion_id": "CA02",
         "scenario_type": "negative", "gherkin": "Scenario: Quebrado\nGiven x",
         "needs_confirmation": False},
    ],
}

ADF = {"type": "doc", "content": [
    {"type": "paragraph", "content": [{"type": "text", "text": "Como admin quero cadastrar"}]}]}


class FakeJira:
    def buscar_issue(self, key):
        if key == "PROJ-153":
            return {"key": key, "fields": {"summary": "Cadastro", "description": ADF,
                                           "parent": {"key": "PROJ-100"}}}
        return {"key": key, "fields": {"summary": "Usuários"}}


def servico(tmp_path):
    return AutomationService(jira=FakeJira(), registry=Registry(tmp_path / "reg.json"),
                             output_dir=tmp_path / "out")


def test_extrair_json_com_bloco_de_codigo():
    texto = "Claro! Aqui está:\n```json\n" + json.dumps(RESPOSTA) + "\n```\nQualquer dúvida..."
    assert extrair_json(texto)["criteria"][0]["id"] == "CA01"


def test_extrair_json_erros():
    with pytest.raises(ValueError, match="Não encontrei"):
        extrair_json("sem json aqui")
    with pytest.raises(ValueError, match="cortado"):
        extrair_json('{"criteria": [ {"id": "CA01", ')
    with pytest.raises(ValueError, match="inválido"):
        extrair_json('{"criteria": [ {"id": "CA01", ] }')


def test_prompt_traz_card_e_formato():
    story = FakeJira().buscar_issue("PROJ-153")
    prompt = montar_prompt_manual(story)
    assert "PROJ-153" in prompt and "Como admin quero cadastrar" in prompt
    assert "scenario_type" in prompt and "needs_confirmation" in prompt


def test_fluxo_prompt_e_import(tmp_path):
    svc = servico(tmp_path)
    svc.preparar_prompt("PROJ-153")
    assert (tmp_path / "out" / "PROJ-153.prompt.txt").exists()

    # QA cola a resposta do chat (com BOM e texto em volta, como acontece no Windows)
    texto = "Segue:\n```json\n" + json.dumps(RESPOSTA, ensure_ascii=False) + "\n```"
    (tmp_path / "out" / "PROJ-153.resposta.json").write_text(texto, encoding="utf-8-sig")

    doc = svc.importar_resposta("PROJ-153")
    assert doc.epic.key == "PROJ-100" and doc.story.key == "PROJ-153"
    assert [s.id for s in doc.scenarios] == ["CT01"]
    assert [s.id for s in doc.rejected_scenarios] == ["CT02"]
    assert doc.approved is False
    assert svc.carregar_documento("PROJ-153").story.summary == "Cadastro"


def test_import_sem_prompt_ou_sem_resposta(tmp_path):
    svc = servico(tmp_path)
    with pytest.raises(FileNotFoundError, match="--mode prompt"):
        svc.importar_resposta("PROJ-153")
    svc.preparar_prompt("PROJ-153")
    with pytest.raises(FileNotFoundError, match="resposta"):
        svc.importar_resposta("PROJ-153")


def test_import_formato_errado(tmp_path):
    svc = servico(tmp_path)
    svc.preparar_prompt("PROJ-153")
    (tmp_path / "out" / "PROJ-153.resposta.json").write_text('{"criteria": []}', encoding="utf-8")
    with pytest.raises(ValueError):
        svc.importar_resposta("PROJ-153")
