import re
import time

import requests

from src.config import require_env

BASE_URL = "https://api.qase.io/v1"


class QaseError(RuntimeError):
    def __init__(self, mensagem, status=None):
        super().__init__(mensagem)
        self.status = status


def titulo_tem_chave(titulo, chave):
    """True se a chave do Jira aparece como palavra inteira (EPIC-100 não casa com EPIC-1000)."""
    return bool(re.search(rf"(?<![\w-]){re.escape(chave)}(?![\w-])", titulo, re.IGNORECASE))


def titulo_suite_epico(epic):
    return f"[{epic.key}] {epic.summary}"


def numero_da_chave(chave):
    m = re.search(r"(\d+)$", chave)
    return m.group(1) if m else None


def titulo_suite_story(story):
    """Padrão do time no Qase: [US - 153] Título."""
    numero = numero_da_chave(story.key)
    return f"[US - {numero}] {story.summary}" if numero else f"[{story.key}] {story.summary}"


def suite_tem_chave(suite, chave):
    """A chave do Jira aparece no título OU na descrição (onde costuma ficar o link /browse/CHAVE)."""
    return titulo_tem_chave(suite.get("title") or "", chave) or titulo_tem_chave(
        suite.get("description") or "", chave
    )


def suite_e_da_historia(suite, chave):
    """Casa por chave do Jira ou pelo padrão '[US - 153]' (número da história)."""
    if suite_tem_chave(suite, chave):
        return True
    numero = numero_da_chave(chave)
    if not numero:
        return False
    return bool(re.search(rf"\[\s*US\s*-?\s*{numero}\s*\]", suite.get("title") or "", re.IGNORECASE))


def montar_payload_criterio(criterion, story, epic, suite_id):
    """Critério de aceitação publicado como item na suíte AC."""
    resumo = criterion.description.strip().replace("\n", " ")
    if len(resumo) > 120:
        resumo = resumo[:117].rstrip() + "..."
    return {
        "title": f"{criterion.id} – {resumo}",
        "description": (
            f"Épico: {epic.key} - {epic.summary}\n"
            f"User Story: {story.key} - {story.summary}\n\n"
            f"Critério de aceitação {criterion.id}:\n{criterion.description}"
        ),
        "suite_id": suite_id,
        "is_manual": True,
        "tags": [epic.key, story.key, criterion.id, "criterio-de-aceitacao"],
    }


_THEN = ("Then", "Então", "Entao")
_PASSOS = ("Given", "When", "And", "But", "Dado", "Dada", "Quando", "E", "Mas") + _THEN


def gherkin_para_passos_classicos(gherkin):
    """Given/When/And → ação; Then (e And seguintes) → resultado esperado do último passo."""
    acoes, esperados, em_then = [], [], False
    for linha in (l.strip() for l in gherkin.splitlines()):
        if not linha or linha.startswith(("Scenario:", "Cenário:", "Cenario:", "Feature:", "@")):
            continue
        palavra = linha.split(None, 1)[0]
        if palavra in _THEN:
            em_then = True
        if palavra not in _PASSOS:
            continue
        (esperados if em_then else acoes).append(linha)
    passos = [{"action": a, "position": i} for i, a in enumerate(acoes, start=1)]
    if passos and esperados:
        passos[-1]["expected_result"] = "\n".join(esperados)
    elif esperados:
        passos = [{"action": "Executar o cenário", "expected_result": "\n".join(esperados), "position": 1}]
    return passos


def montar_payload_caso(scenario, story, epic, suite_id, modo="gherkin"):
    """Payload de criação de caso (função pura, fácil de testar)."""
    if modo == "gherkin":
        passos = {"steps_type": "gherkin", "steps": [{"action": scenario.gherkin, "position": 1}]}
    else:
        passos = {"steps_type": "classic", "steps": gherkin_para_passos_classicos(scenario.gherkin)}
    return {
        "title": f"{scenario.id} – {scenario.title}",
        "description": (
            f"Épico: {epic.key} - {epic.summary}\n"
            f"User Story: {story.key} - {story.summary}\n"
            f"Critério: {scenario.criterion_id}\n\n"
            f"{scenario.gherkin}"
        ),
        "suite_id": suite_id,
        **passos,
        "is_manual": True,
        "tags": [epic.key, story.key, scenario.criterion_id, scenario.scenario_type],
    }


class QaseClient:
    def __init__(self, token=None, project=None, session=None):
        if not (token and project):
            token, project = require_env("QASE_API_TOKEN", "QASE_PROJECT_CODE")
        self.project = project
        self.modo_passos = "gherkin"
        self.session = session or requests.Session()
        self.session.headers.update(
            {"Token": token, "accept": "application/json", "content-type": "application/json"}
        )

    def _post(self, caminho, payload, tentativas=3):
        url = f"{BASE_URL}/{caminho}/{self.project}"
        for tentativa in range(1, tentativas + 1):
            response = self.session.post(url, json=payload, timeout=30)
            if response.status_code in (429, 500, 502, 503, 504) and tentativa < tentativas:
                espera = float(response.headers.get("Retry-After", 2 * tentativa))
                time.sleep(espera)
                continue
            if response.status_code not in (200, 201):
                raise QaseError(
                    f"Qase: erro {response.status_code} em POST {caminho}: {response.text[:300]}",
                    status=response.status_code,
                )
            return response.json()["result"]

    def listar_suites(self, search=None):
        url = f"{BASE_URL}/suite/{self.project}"
        encontradas, offset = [], 0
        while True:
            params = {"limit": 100, "offset": offset}
            if search:
                params["search"] = search
            response = self.session.get(url, params=params, timeout=30)
            if response.status_code != 200:
                raise QaseError(
                    f"Qase: erro {response.status_code} ao listar suítes: {response.text[:300]}"
                )
            entidades = response.json()["result"]["entities"]
            encontradas.extend(entidades)
            if len(entidades) < 100:
                return encontradas
            offset += 100

    def buscar_suite_por_chave(self, chave, parent_id=None):
        """Suítes (título ou descrição) que citam a chave do Jira, ex.: PROJ-307."""
        return [
            x for x in self.listar_suites()
            if suite_tem_chave(x, chave)
            and (parent_id is None or x.get("parent_id") == parent_id)
        ]

    def buscar_suite_da_historia(self, chave, parent_id=None):
        return [
            x for x in self.listar_suites()
            if suite_e_da_historia(x, chave)
            and (parent_id is None or x.get("parent_id") == parent_id)
        ]

    def buscar_suite_por_titulo(self, titulo, parent_id):
        return [
            x for x in self.listar_suites()
            if (x.get("title") or "").strip() == titulo and x.get("parent_id") == parent_id
        ]

    def criar_suite(self, titulo, descricao="", parent_id=None):
        payload = {"title": titulo, "description": descricao}
        if parent_id is not None:
            payload["parent_id"] = parent_id
        return self._post("suite", payload)["id"]

    def criar_caso_criterio(self, criterion, story, epic, suite_id):
        return self._post("case", montar_payload_criterio(criterion, story, epic, suite_id))["id"]

    def criar_caso(self, scenario, story, epic, suite_id):
        """Tenta o tipo Gherkin nativo; se o Qase recusar, repete com passos clássicos."""
        if self.modo_passos == "gherkin":
            try:
                return self._post("case", montar_payload_caso(scenario, story, epic, suite_id),
                                  tentativas=1)["id"]
            except QaseError as exc:
                if exc.status not in (400, 422, 500):
                    raise
                self.modo_passos = "classic"
                print("  ℹ O Qase recusou passos Gherkin nativos; usando passos clássicos "
                      "(Dado/Quando como ação, Então como resultado esperado).")
        return self._post("case", montar_payload_caso(scenario, story, epic, suite_id, "classic"))["id"]
