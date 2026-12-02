"""Registro local do que já foi publicado no Qase (idempotência).

Estrutura:
{
  "epics":   {"EPIC-100": {"suite_id": 10}},
  "stories": {"US-101": {"suite_id": 11, "cases": {"CT01": {"qase_case_id": 5, "hash": "...", "status": "published"}}}}
}
"""

import hashlib
import json
import os
from pathlib import Path

from src.config import DATA_DIR


def hash_cenario(scenario):
    base = json.dumps(
        [scenario.title, scenario.criterion_id, scenario.scenario_type, scenario.gherkin],
        ensure_ascii=False,
    )
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


def hash_criterio(criterion):
    return hashlib.sha256(criterion.description.encode("utf-8")).hexdigest()[:16]


class Registry:
    def __init__(self, path=None):
        self.path = Path(path) if path else DATA_DIR / "registry" / "published_cases.json"
        self.data = {"epics": {}, "stories": {}}
        if self.path.exists():
            with open(self.path, "r", encoding="utf-8") as f:
                self.data = json.load(f)

    def save(self):
        """Gravação atômica: nunca deixa o arquivo pela metade."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def epic_suite(self, epic_key):
        return self.data["epics"].get(epic_key, {}).get("suite_id")

    def set_epic_suite(self, epic_key, suite_id):
        self.data["epics"][epic_key] = {"suite_id": suite_id}

    def story_suite(self, story_key):
        return self.data["stories"].get(story_key, {}).get("suite_id")

    def set_story_suite(self, story_key, suite_id):
        self.data["stories"].setdefault(story_key, {"cases": {}})["suite_id"] = suite_id

    def sub_suite(self, story_key, nome):
        return self.data["stories"].get(story_key, {}).get("suites", {}).get(nome)

    def set_sub_suite(self, story_key, nome, suite_id):
        story = self.data["stories"].setdefault(story_key, {"cases": {}})
        story.setdefault("suites", {})[nome] = suite_id

    def estado_criterio(self, story_key, criterion):
        """'new' | 'published' | 'changed' para critérios de aceitação."""
        registro = self.data["stories"].get(story_key, {}).get("criteria", {}).get(criterion.id)
        if not registro:
            return "new"
        return "published" if registro["hash"] == hash_criterio(criterion) else "changed"

    def registrar_criterio(self, story_key, criterion, qase_case_id):
        story = self.data["stories"].setdefault(story_key, {"cases": {}})
        story.setdefault("criteria", {})[criterion.id] = {
            "qase_case_id": qase_case_id,
            "hash": hash_criterio(criterion),
            "status": "published",
        }

    def estado_caso(self, story_key, scenario):
        """'new' | 'published' | 'changed' (publicado, mas o conteúdo mudou)."""
        registro = self.data["stories"].get(story_key, {}).get("cases", {}).get(scenario.id)
        if not registro:
            return "new"
        return "published" if registro["hash"] == hash_cenario(scenario) else "changed"

    def registrar_caso(self, story_key, scenario, qase_case_id):
        story = self.data["stories"].setdefault(story_key, {"cases": {}})
        story.setdefault("cases", {})[scenario.id] = {
            "qase_case_id": qase_case_id,
            "hash": hash_cenario(scenario),
            "status": "published",
        }
