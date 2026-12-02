from src.utils.adf import adf_to_text


def test_none_e_string():
    assert adf_to_text(None) == ""
    assert adf_to_text("  texto  ") == "texto"


def test_paragrafos_e_listas():
    adf = {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "Como admin, quero cadastrar."}]},
            {"type": "bulletList", "content": [
                {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "nome"}]}]},
                {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "e-mail"}]}]},
            ]},
            {"type": "orderedList", "content": [
                {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "passo um"}]}]},
            ]},
        ],
    }
    texto = adf_to_text(adf)
    assert "Como admin, quero cadastrar." in texto
    assert "- nome" in texto and "- e-mail" in texto
    assert "1. passo um" in texto


def test_hardbreak_mention_tabela():
    adf = {"type": "doc", "content": [
        {"type": "paragraph", "content": [
            {"type": "text", "text": "a"}, {"type": "hardBreak"},
            {"type": "text", "text": "b "}, {"type": "mention", "attrs": {"text": "@ana"}}]},
        {"type": "table", "content": [{"type": "tableRow", "content": [
            {"type": "tableCell", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "c1"}]}]},
            {"type": "tableCell", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "c2"}]}]},
        ]}]},
    ]}
    texto = adf_to_text(adf)
    assert "a\nb @ana" in texto
    assert "c1 | c2" in texto
