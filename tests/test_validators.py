from src.models.schemas import Criterion, Scenario
from src.validators.gherkin_validator import validar_gherkin, validar_id_cenario
from src.validators.requirement_validator import (
    validar_criterios,
    validar_rastreabilidade,
)


def test_gherkin_valido():
    cenario = """
    Scenario: Cadastrar usuário
      Given que o administrador está autenticado
      When realiza o cadastro
      Then o usuário deve ser cadastrado
    """
    assert validar_gherkin(cenario) == []


def test_gherkin_valido_com_and_e_feature():
    cenario = """
    Feature: Cadastro
    Scenario: Cadastrar
      Given que estou logado
      And acesso a tela
      When informo os dados
      And confirmo
      Then vejo sucesso
    """
    assert validar_gherkin(cenario) == []


def test_gherkin_portugues():
    cenario = "Cenário: x\nDado que a\nQuando b\nEntão c"
    assert validar_gherkin(cenario) == []


def test_gherkin_incompleto():
    cenario = """
    Scenario: Cadastrar usuário
      Given que o administrador está autenticado
    """
    erros = validar_gherkin(cenario)
    assert "Falta uma etapa When/Quando" in erros
    assert "Falta uma etapa Then/Então" in erros


def test_gherkin_vazio():
    assert validar_gherkin("  \n ") == ["Cenário vazio"]


def test_gherkin_sem_scenario():
    erros = validar_gherkin("Given a\nWhen b\nThen c")
    assert "O cenário deve começar com Scenario:" in erros


def test_gherkin_ordem_invalida():
    erros = validar_gherkin("Scenario: x\nThen c\nWhen b\nGiven a")
    assert any("Ordem inválida" in e for e in erros)


def test_gherkin_passo_sem_texto_e_linha_solta():
    erros = validar_gherkin("Scenario: x\nGiven\nWhen b\nThen c\nblabla")
    assert any("sem texto" in e for e in erros)
    assert any("sem palavra-chave" in e for e in erros)


def test_gherkin_dois_scenarios():
    g = "Scenario: a\nGiven x\nWhen y\nThen z\nScenario: b\nGiven x\nWhen y\nThen z"
    assert any("Mais de um Scenario" in e for e in validar_gherkin(g))


def test_id_valido():
    assert validar_id_cenario("CT01")
    assert validar_id_cenario("CT123")


def test_id_invalido():
    assert not validar_id_cenario("TESTE01")
    assert not validar_id_cenario("CT1")


def _cenario(id_, crit):
    return Scenario(id=id_, title="t", criterion_id=crit, scenario_type="positive",
                    gherkin="Scenario: t\nGiven a\nWhen b\nThen c")


def test_rastreabilidade():
    criterios = [Criterion(id="CA01", description="a"), Criterion(id="CA02", description="b")]
    issues = validar_rastreabilidade(criterios, [_cenario("CT01", "CA01"), _cenario("CT02", "CA99")])
    msgs = {(i.level, i.ref) for i in issues}
    assert ("error", "CT02") in msgs      # critério inexistente
    assert ("warning", "CA02") in msgs    # critério sem cenário


def test_criterios_duplicados_e_formato():
    criterios = [Criterion(id="CA01", description="a"), Criterion(id="CA01", description="b"),
                 Criterion(id="X1", description="c", needs_confirmation=True)]
    issues = validar_criterios(criterios)
    mensagens = " ".join(i.message for i in issues)
    assert "duplicado" in mensagens
    assert "fora do padrão" in mensagens
    assert "confirmação" in mensagens
