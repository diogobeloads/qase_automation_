import json
import os
from pathlib import Path

from src.config import DATA_DIR
from src.generators.criteria_generator import gerar_criterios
from src.generators.manual_prompt import montar_prompt_manual
from src.generators.test_case_generator import gerar_cenarios
from src.models.schemas import AIResponse, Reference, ReviewDocument, ValidationIssue
from src.services.registry import Registry
from src.utils.json_extract import extrair_json
from src.validators.gherkin_validator import validar_gherkin, validar_id_cenario
from src.validators.requirement_validator import (
    validar_criterios,
    validar_rastreabilidade,
)


SUITE_AC = "AC – Critérios de Aceitação"
SUITE_TC = "TC – Casos de Teste"


class AutomationService:
    def __init__(
        self,
        jira=None,
        qase=None,
        registry=None,
        output_dir=None,
        criteria_fn=gerar_criterios,
        scenarios_fn=gerar_cenarios,
    ):
        self._jira = jira
        self._qase = qase
        self.registry = registry or Registry()
        self.output_dir = Path(output_dir) if output_dir else DATA_DIR / "output"
        self.criteria_fn = criteria_fn
        self.scenarios_fn = scenarios_fn

    # clientes criados sob demanda: review não precisa de Qase, publish não precisa de Jira
    @property
    def jira(self):
        if self._jira is None:
            from src.integrations.jira_client import JiraClient

            self._jira = JiraClient()
        return self._jira

    @property
    def qase(self):
        if self._qase is None:
            from src.integrations.qase_client import QaseClient

            self._qase = QaseClient()
        return self._qase

    def caminho_documento(self, story_key):
        return self.output_dir / f"{story_key}.json"

    def caminho_prompt(self, story_key):
        return self.output_dir / f"{story_key}.prompt.txt"

    def caminho_contexto(self, story_key):
        return self.output_dir / f"{story_key}.contexto.json"

    def caminho_resposta(self, story_key):
        return self.output_dir / f"{story_key}.resposta.json"

    # ------------------------------------------------------------- helpers
    def _buscar_story_e_epico(self, story_key, epic_key=None):
        story = self.jira.buscar_issue(story_key)
        if not epic_key:
            parent = story["fields"].get("parent")
            if not parent:
                raise ValueError(
                    f"{story_key} não tem épico pai no Jira. "
                    "Informe o épico com --epic CHAVE-DO-EPICO."
                )
            epic_key = parent["key"]
        epic = self.jira.buscar_issue(epic_key)
        return (
            story,
            Reference(key=story["key"], summary=story["fields"]["summary"]),
            Reference(key=epic["key"], summary=epic["fields"]["summary"]),
        )

    def _construir_documento(self, epic, story, criterios, cenarios):
        """Valida, monta e grava o documento de revisão (usado pelos dois fluxos)."""
        issues = validar_criterios(criterios)
        validos, rejeitados, vistos = [], [], set()

        for cenario in cenarios:
            problemas = list(validar_gherkin(cenario.gherkin))
            if not validar_id_cenario(cenario.id):
                problemas.append("ID de cenário fora do padrão CTxx")
            if cenario.id in vistos:
                problemas.append("ID de cenário duplicado")
            vistos.add(cenario.id)

            if problemas:
                rejeitados.append(cenario)
                issues += [
                    ValidationIssue(level="error", ref=cenario.id, message=p)
                    for p in problemas
                ]
                continue
            if cenario.needs_confirmation:
                issues.append(ValidationIssue(
                    level="warning", ref=cenario.id,
                    message="Cenário precisa de confirmação funcional "
                            "(ajuste needs_confirmation para false após validar)",
                ))
            validos.append(cenario)

        issues += validar_rastreabilidade(criterios, validos)

        doc = ReviewDocument(
            epic=epic,
            story=story,
            acceptance_criteria=criterios,
            scenarios=validos,
            rejected_scenarios=rejeitados,
            issues=issues,
            approved=False,
        )

        self.output_dir.mkdir(parents=True, exist_ok=True)
        destino = self.caminho_documento(story.key)
        destino.write_text(doc.model_dump_json(indent=2), encoding="utf-8")

        erros = sum(i.level == "error" for i in issues)
        avisos = sum(i.level == "warning" for i in issues)
        print(f"Documento gerado: {destino}")
        print(f"Critérios: {len(criterios)} | Cenários válidos: {len(validos)} "
              f"| Rejeitados: {len(rejeitados)} | Erros: {erros} | Avisos: {avisos}")
        return doc

    # ------------------------------------------------- review (com API de IA)
    def gerar_documentacao(self, story_key, epic_key=None):
        story_raw, story, epic = self._buscar_story_e_epico(story_key, epic_key)
        criterios = self.criteria_fn(story_raw)
        cenarios = self.scenarios_fn(story_raw, criterios)
        return self._construir_documento(epic, story, criterios, cenarios)

    # ----------------------------------------------------- modo sem API (manual)
    def preparar_prompt(self, story_key, epic_key=None):
        """Busca o card no Jira e grava o prompt para colar em um chat."""
        story_raw, story, epic = self._buscar_story_e_epico(story_key, epic_key)

        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.caminho_contexto(story_key).write_text(
            json.dumps({"epic": epic.model_dump(), "story": story.model_dump()},
                       ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        prompt_path = self.caminho_prompt(story_key)
        prompt_path.write_text(montar_prompt_manual(story_raw), encoding="utf-8")

        resposta = self.caminho_resposta(story_key)
        print(f"Prompt gerado: {prompt_path}")
        print("\nPróximos passos:")
        print("  1. Abra o arquivo acima, copie TODO o texto e cole em um chat de IA.")
        print(f"  2. Copie a resposta (o JSON) e salve em: {resposta}")
        print(f"  3. Rode: python main.py --story {story_key} --mode import")
        return prompt_path

    def importar_resposta(self, story_key, arquivo=None):
        """Lê o JSON colado do chat e gera o documento de revisão."""
        contexto_path = self.caminho_contexto(story_key)
        if not contexto_path.exists():
            raise FileNotFoundError(
                f"{contexto_path} não existe. Rode --mode prompt primeiro."
            )
        arquivo = Path(arquivo) if arquivo else self.caminho_resposta(story_key)
        if not arquivo.exists():
            raise FileNotFoundError(
                f"{arquivo} não existe. Salve ali a resposta JSON do chat."
            )

        contexto = json.loads(contexto_path.read_text(encoding="utf-8"))
        epic = Reference.model_validate(contexto["epic"])
        story = Reference.model_validate(contexto["story"])

        # utf-8-sig tolera o BOM que alguns editores do Windows adicionam
        dados = extrair_json(arquivo.read_text(encoding="utf-8-sig"))
        resposta = AIResponse.model_validate(dados)
        return self._construir_documento(epic, story, resposta.criteria, resposta.scenarios)

    # ----------------------------------------------------------------- publish
    def carregar_documento(self, story_key):
        caminho = self.caminho_documento(story_key)
        if not caminho.exists():
            raise FileNotFoundError(f"{caminho} não existe. Rode --mode review ou --mode import primeiro.")
        return ReviewDocument.model_validate(
            json.loads(caminho.read_text(encoding="utf-8-sig"))
        )

    @staticmethod
    def _link_jira(chave):
        base = os.getenv("JIRA_URL", "").rstrip("/")
        return f"{base}/browse/{chave}" if base else ""

    def _achar_ou_criar(self, descricao, achadas, criar):
        """Reaproveita a suíte existente no Qase; cria só se não houver nenhuma."""
        if len(achadas) == 1:
            print(f"  ↺ reutilizando suíte existente: {achadas[0]['title']} (#{achadas[0]['id']})")
            return achadas[0]["id"]
        if len(achadas) > 1:
            lista = "; ".join(f"#{s['id']} {s['title']}" for s in achadas)
            raise ValueError(
                f"Há mais de uma suíte para {descricao} no Qase ({lista}). "
                "Informe a correta com --epic-suite-id ID."
            )
        return criar()

    def _garantir_suites(self, epic, story, epic_suite_id=None):
        """Épico → História → (AC, TC). Reaproveita registro local e suítes já existentes no Qase."""
        from src.integrations.qase_client import titulo_suite_epico, titulo_suite_story

        epic_suite = epic_suite_id or self.registry.epic_suite(epic.key)
        if epic_suite is None:
            epic_suite = self._achar_ou_criar(
                f"o épico {epic.key}",
                self.qase.buscar_suite_por_chave(epic.key),
                lambda: self.qase.criar_suite(titulo_suite_epico(epic), self._link_jira(epic.key)),
            )
        if self.registry.epic_suite(epic.key) != epic_suite:
            self.registry.set_epic_suite(epic.key, epic_suite)
            self.registry.save()

        story_suite = self.registry.story_suite(story.key)
        if story_suite is None:
            story_suite = self._achar_ou_criar(
                f"a história {story.key}",
                self.qase.buscar_suite_da_historia(story.key, parent_id=epic_suite),
                lambda: self.qase.criar_suite(titulo_suite_story(story), self._link_jira(story.key), parent_id=epic_suite),
            )
            self.registry.set_story_suite(story.key, story_suite)
            self.registry.save()

        ids = []
        for nome in (SUITE_AC, SUITE_TC):
            sub = self.registry.sub_suite(story.key, nome)
            if sub is None:
                sub = self._achar_ou_criar(
                    f"{nome} em {story.key}",
                    self.qase.buscar_suite_por_titulo(nome, story_suite),
                    lambda nome=nome: self.qase.criar_suite(nome, parent_id=story_suite),
                )
                self.registry.set_sub_suite(story.key, nome, sub)
                self.registry.save()
            ids.append(sub)
        return ids[0], ids[1]

    def publicar_no_qase(self, doc, dry_run=False, epic_suite_id=None):
        """Publica cenários aprovados. Retorna dict com contadores."""
        if not doc.approved:
            raise ValueError('Documentação não aprovada: defina "approved": true após a revisão.')

        story, epic = doc.story, doc.epic
        resultado = {"criados": 0, "ja_publicados": 0, "alterados": 0,
                     "pendentes_confirmacao": 0, "falhas": 0,
                     "criterios_criados": 0, "criterios_ja_publicados": 0,
                     "criterios_pendentes": 0}

        criterios_pend = [c for c in doc.acceptance_criteria if c.needs_confirmation]
        resultado["criterios_pendentes"] = len(criterios_pend)
        for c in criterios_pend:
            print(f"  ⏸  {c.id} (critério) ignorado: needs_confirmation=true")
        criterios_pub = [c for c in doc.acceptance_criteria if not c.needs_confirmation]

        pendentes = [s for s in doc.scenarios if s.needs_confirmation]
        resultado["pendentes_confirmacao"] = len(pendentes)
        for s in pendentes:
            print(f"  ⏸  {s.id} ignorado: needs_confirmation=true")
        publicaveis = [s for s in doc.scenarios if not s.needs_confirmation]

        if dry_run:
            for c in criterios_pub:
                print(f"  [dry-run] {c.id} (critério): {self.registry.estado_criterio(story.key, c)}")
            for s in publicaveis:
                estado = self.registry.estado_caso(story.key, s)
                print(f"  [dry-run] {s.id}: {estado}")
            return resultado

        try:
            ac_suite, tc_suite = self._garantir_suites(epic, story, epic_suite_id)
        except Exception as exc:
            print(f"  ✖ falha ao criar suítes: {exc}")
            resultado["falhas"] += 1
            return resultado

        for c in criterios_pub:
            estado = self.registry.estado_criterio(story.key, c)
            if estado != "new":
                resultado["criterios_ja_publicados"] += 1
                print(f"  = {c.id} (critério) já publicado, ignorado")
                continue
            try:
                case_id = self.qase.criar_caso_criterio(c, story, epic, ac_suite)
            except Exception as exc:
                resultado["falhas"] += 1
                print(f"  ✖ {c.id} (critério): {exc}")
                continue
            self.registry.registrar_criterio(story.key, c, case_id)
            self.registry.save()
            resultado["criterios_criados"] += 1
            print(f"  ✔ {c.id} (critério) criado (Qase #{case_id})")

        for s in publicaveis:
            estado = self.registry.estado_caso(story.key, s)
            if estado == "published":
                resultado["ja_publicados"] += 1
                print(f"  = {s.id} já publicado, ignorado")
                continue
            if estado == "changed":
                resultado["alterados"] += 1
                print(f"  ≠ {s.id} mudou desde a publicação; atualização ainda não "
                      "implementada, edite no Qase")
                continue
            try:
                case_id = self.qase.criar_caso(s, story, epic, tc_suite)
            except Exception as exc:
                resultado["falhas"] += 1
                print(f"  ✖ {s.id}: {exc}")
                continue
            self.registry.registrar_caso(story.key, s, case_id)
            self.registry.save()  # salva a cada caso: falha no meio não duplica
            resultado["criados"] += 1
            print(f"  ✔ {s.id} criado (Qase #{case_id})")

        return resultado
