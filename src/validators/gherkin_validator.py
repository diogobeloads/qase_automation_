"""Validador estrutural de Gherkin (inglês ou português).

Não substitui um parser completo (gherkin-official), mas barra o que mais
importa antes de publicar: cenário vazio, sem Given/When/Then, fora de ordem.
"""

import re

_CABECALHOS_IGNORADOS = ("Feature:", "Funcionalidade:", "Background:", "Contexto:", "@")
_CENARIO = ("Scenario:", "Cenário:", "Cenario:")
_GIVEN = {"Given", "Dado", "Dada", "Dados", "Dadas"}
_WHEN = {"When", "Quando"}
_THEN = {"Then", "Então", "Entao"}
_CONT = {"And", "But", "E", "Mas"}


def validar_gherkin(cenario):
    linhas = [l.strip() for l in cenario.splitlines() if l.strip()]
    linhas = [l for l in linhas if not l.startswith(_CABECALHOS_IGNORADOS)]

    if not linhas:
        return ["Cenário vazio"]

    erros = []
    cabecalhos = [l for l in linhas if l.startswith(_CENARIO)]
    if not linhas[0].startswith(_CENARIO):
        erros.append("O cenário deve começar com Scenario:")
    if len(cabecalhos) > 1:
        erros.append("Mais de um Scenario: no mesmo caso (um objetivo por cenário)")

    passos = [l for l in linhas if not l.startswith(_CENARIO)]
    fase_atual = None
    ordem = []  # sequência de fases efetivas: given/when/then

    for linha in passos:
        partes = linha.split(None, 1)
        palavra = partes[0]
        texto = partes[1].strip() if len(partes) > 1 else ""

        if palavra in _GIVEN:
            fase_atual = "given"
        elif palavra in _WHEN:
            fase_atual = "when"
        elif palavra in _THEN:
            fase_atual = "then"
        elif palavra in _CONT:
            if fase_atual is None:
                erros.append("And/E não pode ser o primeiro passo")
                continue
        else:
            erros.append(f"Linha sem palavra-chave Gherkin: '{linha[:40]}'")
            continue

        if not texto:
            erros.append(f"Passo sem texto após '{palavra}'")
        if not ordem or ordem[-1] != fase_atual:
            ordem.append(fase_atual)

    if "given" not in ordem:
        erros.append("Falta uma etapa Given/Dado")
    if "when" not in ordem:
        erros.append("Falta uma etapa When/Quando")
    if "then" not in ordem:
        erros.append("Falta uma etapa Then/Então")

    if {"given", "when", "then"} <= set(ordem):
        ranking = {"given": 0, "when": 1, "then": 2}
        if [ranking[f] for f in ordem] != sorted(ranking[f] for f in ordem):
            erros.append("Ordem inválida: use Given → When → Then")

    return erros


def validar_id_cenario(cenario_id):
    return bool(re.fullmatch(r"CT\d{2,}", cenario_id))
