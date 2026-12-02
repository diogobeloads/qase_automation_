"""Converte Atlassian Document Format (ADF) em texto simples.

No Jira Cloud (API v3) o campo `description` vem como um dicionário ADF,
não como string. Enviar o dict direto para a IA gera lixo no prompt.
"""

_BLOCOS = {"paragraph", "heading", "codeBlock", "blockquote", "panel", "rule"}


def adf_to_text(node):
    """Aceita None, str ou um nó ADF e devolve texto legível."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node.strip()
    return _render(node).strip()


def _render(node, nivel_lista=0, prefixo=""):
    if isinstance(node, list):
        return "".join(_render(n, nivel_lista, prefixo) for n in node)
    if not isinstance(node, dict):
        return ""

    tipo = node.get("type")
    filhos = node.get("content", [])

    if tipo == "text":
        return node.get("text", "")
    if tipo == "hardBreak":
        return "\n"
    if tipo == "mention":
        return node.get("attrs", {}).get("text", "@alguem")
    if tipo == "emoji":
        return node.get("attrs", {}).get("text", "")
    if tipo == "inlineCard":
        return node.get("attrs", {}).get("url", "")
    if tipo == "rule":
        return "---\n"

    if tipo in ("bulletList", "orderedList"):
        saida = []
        for i, item in enumerate(filhos, start=1):
            marcador = "- " if tipo == "bulletList" else f"{i}. "
            texto = _render(item, nivel_lista + 1).strip()
            recuo = "  " * nivel_lista
            linhas = texto.splitlines() or [""]
            saida.append(recuo + marcador + linhas[0])
            saida.extend(recuo + "  " + linha for linha in linhas[1:])
        return "\n".join(saida) + "\n"

    if tipo == "table":
        linhas = []
        for row in filhos:
            celulas = [_render(c).strip().replace("\n", " ") for c in row.get("content", [])]
            linhas.append(" | ".join(celulas))
        return "\n".join(linhas) + "\n"

    texto = "".join(_render(f, nivel_lista) for f in filhos)

    if tipo == "heading":
        return texto + "\n"
    if tipo in _BLOCOS:
        return texto + "\n"
    if tipo == "listItem":
        # itens de lista: parágrafos internos separados por quebra simples
        return texto
    return texto
