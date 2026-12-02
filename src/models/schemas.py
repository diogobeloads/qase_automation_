"""Contratos de dados entre Jira, IA, validadores e Qase."""

from typing import List, Literal

from pydantic import BaseModel, Field

ScenarioType = Literal["positive", "negative", "validation", "alternative"]


class Criterion(BaseModel):
    id: str
    description: str
    needs_confirmation: bool = False


class CriteriaResponse(BaseModel):
    criteria: List[Criterion]


class Scenario(BaseModel):
    id: str
    title: str
    criterion_id: str
    scenario_type: ScenarioType
    gherkin: str
    needs_confirmation: bool = False


class ScenariosResponse(BaseModel):
    scenarios: List[Scenario]


class AIResponse(BaseModel):
    """Resposta combinada usada no modo sem API (prompt/import)."""

    criteria: List[Criterion]
    scenarios: List[Scenario]


class Reference(BaseModel):
    key: str
    summary: str


class ValidationIssue(BaseModel):
    level: Literal["error", "warning"]
    ref: str
    message: str


class ReviewDocument(BaseModel):
    """Arquivo JSON que o QA revisa antes de publicar no Qase."""

    epic: Reference
    story: Reference
    acceptance_criteria: List[Criterion]
    scenarios: List[Scenario]
    rejected_scenarios: List[Scenario] = Field(default_factory=list)
    issues: List[ValidationIssue] = Field(default_factory=list)
    approved: bool = False
