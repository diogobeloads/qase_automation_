"""Fluxo completo com Jira, IA e Qase falsos (sem rede, sem credenciais)."""

import pytest

from src.integrations.qase_client import montar_payload_caso
from src.models.schemas import Criterion, Reference, Scenario
from src.services.automation_service import AutomationService
from src.services.registry import Registry

GHERKIN_OK = "Scenario: {t}\nGiven que a\nWhen b\nThen c"


class FakeJira:
    ISSUES = {
        "US-101": {"key": "US-101", "fields": {"summary": "Cadastro", "description": None,
                                               "parent": {"key": "EPIC-100"}}},
        "US-102": {"key": "US-102", "fields": {"summary": "Edição", "description": None,
                                               "parent": {"key": "EPIC-100"}}},
        "EPIC-100": {"key": "EPIC-100", "fields": {"summary": "Usuários"}},
    }

    def buscar_issue(self, key):
        return self.ISSUES[key]


class FakeQase:
    def __init__(self, falhar_em=None):
        self.suites, self.casos, self.falhar_em = [], [], falhar_em
        self.criterios, self.criterio_suites = [], []
        self.existentes = []  # suítes que já existem no Qase: {"id","title","parent_id"}

    def buscar_suite_por_chave(self, chave, parent_id=None):
        from src.integrations.qase_client import suite_tem_chave
        return [s for s in self.existentes if suite_tem_chave(s, chave)
                and (parent_id is None or s["parent_id"] == parent_id)]

    def buscar_suite_da_historia(self, chave, parent_id=None):
        from src.integrations.qase_client import suite_e_da_historia
        return [s for s in self.existentes if suite_e_da_historia(s, chave)
                and (parent_id is None or s["parent_id"] == parent_id)]

    def buscar_suite_por_titulo(self, titulo, parent_id):
        return [s for s in self.existentes if s["title"] == titulo and s["parent_id"] == parent_id]

    def criar_caso_criterio(self, criterion, story, epic, suite_id):
        self.criterios.append(criterion.id)
        self.criterio_suites.append(suite_id)
        return 900 + len(self.criterios)

    def criar_suite(self, titulo, descricao="", parent_id=None):
        self.suites.append((titulo, parent_id))
        return len(self.suites) + 100

    def criar_caso(self, scenario, story, epic, suite_id):
        if scenario.id == self.falhar_em:
            raise RuntimeError("boom")
        self.casos.append(scenario.id)
        return 500 + len(self.casos)


def fake_criterios(story):
    return [Criterion(id="CA01", description="permite cadastrar"),
            Criterion(id="CA02", description="bloqueia duplicado", needs_confirmation=True)]


def fake_cenarios(story, criterios):
    return [
        Scenario(id="CT01", title="ok", criterion_id="CA01", scenario_type="positive",
                 gherkin=GHERKIN_OK.format(t="ok")),
        Scenario(id="CT02", title="dup", criterion_id="CA02", scenario_type="negative",
                 gherkin=GHERKIN_OK.format(t="dup")),
        Scenario(id="CT03", title="ruim", criterion_id="CA01", scenario_type="validation",
                 gherkin="Scenario: ruim\nGiven so isso"),
        Scenario(id="CT04", title="pendente", criterion_id="CA02", scenario_type="alternative",
                 gherkin=GHERKIN_OK.format(t="pendente"), needs_confirmation=True),
    ]


def novo_servico(tmp_path, qase=None):
    return AutomationService(
        jira=FakeJira(), qase=qase or FakeQase(),
        registry=Registry(tmp_path / "reg.json"),
        output_dir=tmp_path / "out",
        criteria_fn=fake_criterios, scenarios_fn=fake_cenarios,
    )


def test_review_separa_validos_e_rejeitados(tmp_path):
    doc = novo_servico(tmp_path).gerar_documentacao("US-101")
    assert [s.id for s in doc.scenarios] == ["CT01", "CT02", "CT04"]
    assert [s.id for s in doc.rejected_scenarios] == ["CT03"]
    assert doc.approved is False
    assert any(i.level == "error" and i.ref == "CT03" for i in doc.issues)
    assert (tmp_path / "out" / "US-101.json").exists()


def test_review_exige_epico(tmp_path):
    svc = novo_servico(tmp_path)
    svc._jira.ISSUES = dict(FakeJira.ISSUES)
    svc._jira.ISSUES["US-101"] = {"key": "US-101", "fields": {"summary": "x", "parent": None}}
    with pytest.raises(ValueError, match="--epic"):
        svc.gerar_documentacao("US-101")
    assert svc.gerar_documentacao("US-101", epic_key="EPIC-100").epic.key == "EPIC-100"


def test_publish_bloqueado_sem_aprovacao(tmp_path):
    svc = novo_servico(tmp_path)
    doc = svc.gerar_documentacao("US-101")
    with pytest.raises(ValueError, match="não aprovada"):
        svc.publicar_no_qase(doc)


def test_publish_idempotente(tmp_path):
    qase = FakeQase()
    svc = novo_servico(tmp_path, qase)
    doc = svc.gerar_documentacao("US-101")
    doc.approved = True
    # QA confirma CT02; CT04 segue pendente
    for s in doc.scenarios:
        if s.id == "CT02":
            s.needs_confirmation = False

    r1 = svc.publicar_no_qase(doc)
    assert r1["criados"] == 2 and r1["pendentes_confirmacao"] == 1
    assert qase.casos == ["CT01", "CT02"]
    # hierarquia: épico (101) → história (102) → AC (103) e TC (104)
    assert qase.suites == [
        ("[EPIC-100] Usuários", None),
        ("[US - 101] Cadastro", 101),
        ("AC – Critérios de Aceitação", 102),
        ("TC – Casos de Teste", 102),
    ]
    assert qase.criterios == ["CA01"] and qase.criterio_suites == [103]  # CA02 precisa de confirmação
    assert r1["criterios_criados"] == 1 and r1["criterios_pendentes"] == 1

    # segunda execução, novo processo (registry recarregado do disco)
    svc2 = AutomationService(jira=FakeJira(), qase=qase,
                             registry=Registry(tmp_path / "reg.json"),
                             output_dir=tmp_path / "out")
    r2 = svc2.publicar_no_qase(doc)
    assert r2["criados"] == 0 and r2["ja_publicados"] == 2
    assert qase.casos == ["CT01", "CT02"] and len(qase.suites) == 4
    assert qase.criterios == ["CA01"] and r2["criterios_ja_publicados"] == 1


def test_publish_retoma_apos_falha_sem_duplicar(tmp_path):
    qase = FakeQase(falhar_em="CT02")
    svc = novo_servico(tmp_path, qase)
    doc = svc.gerar_documentacao("US-101")
    doc.approved = True
    for s in doc.scenarios:
        s.needs_confirmation = False

    r1 = svc.publicar_no_qase(doc)
    assert r1["criados"] == 2 and r1["falhas"] == 1  # CT01 e CT04 criados, CT02 falhou
    qase.falhar_em = None
    r2 = svc.publicar_no_qase(doc)
    assert r2["criados"] == 1 and r2["ja_publicados"] == 2
    assert sorted(qase.casos) == ["CT01", "CT02", "CT04"]


def test_cenario_alterado_nao_duplica(tmp_path):
    qase = FakeQase()
    svc = novo_servico(tmp_path, qase)
    doc = svc.gerar_documentacao("US-101")
    doc.approved = True
    doc.scenarios = [doc.scenarios[0]]
    svc.publicar_no_qase(doc)
    doc.scenarios[0].gherkin = GHERKIN_OK.format(t="editado")
    r = svc.publicar_no_qase(doc)
    assert r["alterados"] == 1 and r["criados"] == 0 and qase.casos == ["CT01"]


def test_epico_compartilhado_reusa_suite(tmp_path):
    qase = FakeQase()
    svc = novo_servico(tmp_path, qase)
    for key in ("US-101", "US-102"):
        doc = svc.gerar_documentacao(key)
        doc.approved = True
        doc.scenarios = [doc.scenarios[0]]
        svc.publicar_no_qase(doc)
    titulos = [t for t, _ in qase.suites]
    # 1 suíte de épico compartilhada + (história, AC, TC) para cada uma das 2 histórias
    assert titulos.count("[EPIC-100] Usuários") == 1 and len(titulos) == 7


def test_dry_run_nao_chama_qase(tmp_path):
    qase = FakeQase()
    svc = novo_servico(tmp_path, qase)
    doc = svc.gerar_documentacao("US-101")
    doc.approved = True
    svc.publicar_no_qase(doc, dry_run=True)
    assert qase.suites == [] and qase.casos == []


def test_payload_do_caso():
    sc = Scenario(id="CT01", title="ok", criterion_id="CA01", scenario_type="positive",
                  gherkin=GHERKIN_OK.format(t="ok"))
    p = montar_payload_caso(sc, Reference(key="US-101", summary="Cadastro"),
                            Reference(key="EPIC-100", summary="Usuários"), 7)
    assert p["suite_id"] == 7 and p["steps_type"] == "gherkin"
    assert p["steps"] == [{"action": sc.gherkin, "position": 1}]
    assert sc.gherkin in p["description"]
    assert p["tags"] == ["EPIC-100", "US-101", "CA01", "positive"]
    assert p["title"] == "CT01 – ok"


def test_payload_do_criterio():
    from src.integrations.qase_client import montar_payload_criterio
    c = Criterion(id="CA01", description="x" * 300)
    p = montar_payload_criterio(c, Reference(key="US-101", summary="Cadastro"),
                                Reference(key="EPIC-100", summary="Usuários"), 9)
    assert p["suite_id"] == 9 and "steps" not in p
    assert p["title"].startswith("CA01 – ") and len(p["title"]) <= 130
    assert "x" * 300 in p["description"]
    assert "criterio-de-aceitacao" in p["tags"]


def test_reutiliza_epico_existente_no_qase(tmp_path):
    qase = FakeQase()
    qase.existentes = [
        {"id": 7, "title": "EP1 - EPIC-100 Usuários", "parent_id": None},
        {"id": 8, "title": "EPIC-1000 outro épico", "parent_id": None},  # não pode casar
    ]
    svc = novo_servico(tmp_path, qase)
    doc = svc.gerar_documentacao("US-101")
    doc.approved = True
    doc.scenarios = [doc.scenarios[0]]
    svc.publicar_no_qase(doc)
    assert svc.registry.epic_suite("EPIC-100") == 7
    titulos = [t for t, _ in qase.suites]
    assert not any("EPIC-100" in t for t in titulos)          # épico NÃO foi recriado
    assert qase.suites[0] == ("[US - 101] Cadastro", 7)        # história criada dentro da pasta existente


def test_epico_ambiguo_exige_id(tmp_path):
    qase = FakeQase()
    qase.existentes = [{"id": 7, "title": "EPIC-100 a", "parent_id": None},
                       {"id": 9, "title": "EPIC-100 b", "parent_id": None}]
    svc = novo_servico(tmp_path, qase)
    doc = svc.gerar_documentacao("US-101")
    doc.approved = True
    r = svc.publicar_no_qase(doc)
    assert r["falhas"] == 1 and qase.suites == []
    r = svc.publicar_no_qase(doc, epic_suite_id=9)
    assert r["falhas"] == 0 and svc.registry.epic_suite("EPIC-100") == 9


def test_passos_classicos_a_partir_do_gherkin():
    from src.integrations.qase_client import gherkin_para_passos_classicos
    g = "Scenario: x\nGiven que a\nAnd b\nWhen c\nThen d\nAnd e"
    assert gherkin_para_passos_classicos(g) == [
        {"action": "Given que a", "position": 1},
        {"action": "And b", "position": 2},
        {"action": "When c", "position": 3, "expected_result": "Then d\nAnd e"},
    ]


def test_qase_cai_para_passos_classicos_quando_gherkin_e_recusado():
    from src.integrations.qase_client import QaseClient

    class Resp:
        def __init__(self, status, corpo):
            self.status_code, self._c, self.text, self.headers = status, corpo, str(corpo), {}
        def json(self):
            return self._c

    class Sessao:
        def __init__(self):
            self.headers, self.enviados = {}, []
        def post(self, url, json=None, timeout=None):
            self.enviados.append(json)
            if json.get("steps_type") == "gherkin":
                return Resp(500, {"status": False})
            return Resp(200, {"result": {"id": 77}})

    sessao = Sessao()
    cli = QaseClient(token="t", project="P", session=sessao)
    sc = Scenario(id="CT01", title="ok", criterion_id="CA01", scenario_type="positive",
                  gherkin=GHERKIN_OK.format(t="ok"))
    ref = Reference(key="US-1", summary="s")
    assert cli.criar_caso(sc, ref, ref, 5) == 77
    assert [e["steps_type"] for e in sessao.enviados] == ["gherkin", "classic"]
    cli.criar_caso(sc, ref, ref, 5)  # próximos casos já vão direto como classic
    assert [e["steps_type"] for e in sessao.enviados][-1] == "classic" and len(sessao.enviados) == 3


def test_acha_epico_pela_descricao_e_historia_pelo_numero(tmp_path):
    qase = FakeQase()
    qase.existentes = [
        {"id": 7, "title": "EP1 - Épico de exemplo",
         "description": "https://x.atlassian.net/browse/EPIC-100", "parent_id": None},
        {"id": 21, "title": "[US - 101] Cadastro", "description": "", "parent_id": 7},
        {"id": 22, "title": "[US - 1010] Outra história", "description": "", "parent_id": 7},
    ]
    svc = novo_servico(tmp_path, qase)
    doc = svc.gerar_documentacao("US-101")
    doc.approved = True
    doc.scenarios = [doc.scenarios[0]]
    svc.publicar_no_qase(doc)
    assert svc.registry.epic_suite("EPIC-100") == 7
    assert svc.registry.story_suite("US-101") == 21          # não casou com US - 1010
    assert qase.suites == [("AC – Critérios de Aceitação", 21), ("TC – Casos de Teste", 21)]


def test_titulo_da_historia_segue_padrao_do_time():
    from src.integrations.qase_client import titulo_suite_story
    assert titulo_suite_story(Reference(key="PROJ-153", summary="Formulário")) == "[US - 153] Formulário"
