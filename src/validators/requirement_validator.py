"""Validações de rastreabilidade: critério ↔ cenário."""

import re
from collections import Counter

from src.models.schemas import ValidationIssue


def validar_criterios(criterios):
    issues = []
    contagem = Counter(c.id for c in criterios)
    for c in criterios:
        if not re.fullmatch(r"CA\d{2,}", c.id):
            issues.append(ValidationIssue(level="error", ref=c.id, message="ID de critério fora do padrão CAxx"))
        if contagem[c.id] > 1:
            issues.append(ValidationIssue(level="error", ref=c.id, message="ID de critério duplicado"))
        if not c.description.strip():
            issues.append(ValidationIssue(level="error", ref=c.id, message="Critério sem descrição"))
        if c.needs_confirmation:
            issues.append(ValidationIssue(level="warning", ref=c.id, message="Critério precisa de confirmação com o time de produto"))
    return issues


def validar_rastreabilidade(criterios, cenarios):
    """Todo cenário aponta para um critério existente; todo critério tem cenário."""
    issues = []
    ids_criterios = {c.id for c in criterios}
    cobertos = {s.criterion_id for s in cenarios}

    for s in cenarios:
        if s.criterion_id not in ids_criterios:
            issues.append(ValidationIssue(level="error", ref=s.id, message=f"Critério {s.criterion_id} não existe"))
    for c in criterios:
        if c.id not in cobertos:
            issues.append(ValidationIssue(level="warning", ref=c.id, message="Critério sem nenhum cenário de teste"))
    return issues
