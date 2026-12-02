# Jira → Casos de Teste → Qase

Automação em Python que lê uma **User Story do Jira**, gera **critérios de aceite** e **cenários de teste em Gherkin** com ajuda de uma IA, **valida** o resultado, deixa o QA **revisar e aprovar** e só então **publica no Qase**, na pasta certa da hierarquia.

A IA propõe; uma pessoa revisa. Nada vai para o Qase sem aprovação explícita.

## Como funciona

```
Jira (story) ──► prompt ──► IA (chat ou API) ──► JSON ──► validação ──► revisão do QA ──► Qase
```

1. **Buscar:** lê a história e o épico no Jira. A descrição vem em ADF (formato do Jira Cloud) e é convertida para texto.
2. **Gerar:** a IA devolve critérios (`CA01…`) e cenários (`CT01…`) em JSON. Há dois caminhos: com a API da OpenAI ou sem API, colando o prompt em qualquer chat.
3. **Validar:** estrutura Gherkin (Given → When → Then), IDs no padrão, rastreabilidade critério ↔ cenário.
4. **Revisar:** o programa grava um JSON em `data/output/`. O QA corrige o que precisar e marca `"approved": true`.
5. **Publicar:** cria (ou reaproveita) as pastas no Qase e envia critérios e casos, sem duplicar.

## Requisitos

- Python 3.10 ou superior
- Conta no Jira Cloud com token de API
- Projeto no Qase com token de API
- (Opcional) chave da API da OpenAI, só para o modo `review`

## Instalação

**Windows**

```bat
rodar.bat --help
```

Na primeira execução o `rodar.bat` cria o ambiente virtual (`.venv`) e instala as dependências. Ele funciona de qualquer pasta, inclusive com duplo clique no Explorer.

**Linux / macOS**

```bash
./rodar.sh --help
```

**Manual**

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    |    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python main.py --help
```

Para rodar os testes: `pip install -r requirements-dev.txt` e depois `pytest`.
Para usar a API da OpenAI: `pip install -r requirements-openai.txt`.

## Configuração

Copie `.env.example` para `.env` e preencha:

| Variável | Descrição |
|---|---|
| `JIRA_URL` | Só o domínio, ex.: `https://suaempresa.atlassian.net` (sem `/jira`, sem `/browse`, sem barra final) |
| `JIRA_EMAIL` | E-mail da conta Atlassian |
| `JIRA_API_TOKEN` | Token criado em *id.atlassian.com → Segurança → Tokens de API* |
| `QASE_API_TOKEN` | Token da API do Qase |
| `QASE_PROJECT_CODE` | Apenas o código do projeto (ex.: `DEMO`), não a URL |
| `OPENAI_API_KEY` | Opcional, só para `--mode review` |
| `OPENAI_MODEL` | Opcional, padrão `gpt-4o-mini` |

Use `VARIAVEL=valor`, sem aspas, sem espaços e sem repetir o nome da variável. O `.env` está no `.gitignore` e **nunca deve ser enviado ao GitHub**.

## Uso

Substitua `PROJ-123` pela chave da sua história. Se a história não tiver épico pai no Jira, acrescente `--epic PROJ-10`.

### Fluxo sem API (recomendado para começar)

```bash
# 1. Gera o prompt a partir do card
python main.py --story PROJ-123 --mode prompt
```

2. Abra `data/output/PROJ-123.prompt.txt`, cole o conteúdo em um chat de IA e salve a resposta (o JSON) em `data/output/PROJ-123.resposta.json`. Pode colar com texto em volta ou com bloco ```` ```json ````: o programa extrai só o JSON.

```bash
# 3. Importa a resposta, valida e gera o documento de revisão
python main.py --story PROJ-123 --mode import
```

4. Abra `data/output/PROJ-123.json`, revise e marque `"approved": true`.

```bash
# 5. Simula a publicação (nada é enviado ao Qase)
python main.py --story PROJ-123 --mode publish --dry-run

# 6. Publica de verdade
python main.py --story PROJ-123 --mode publish
```

### Fluxo com API da OpenAI

```bash
python main.py --story PROJ-123 --mode review
```

Gera direto o documento de revisão. Os demais passos são iguais.

### Opções

| Opção | Descrição |
|---|---|
| `--story` | Chave da User Story (obrigatória) |
| `--mode` | `review`, `prompt`, `import` ou `publish` (padrão: `review`) |
| `--epic` | Chave do épico, quando a história não tem épico pai no Jira |
| `--resposta` | No `import`: caminho de outro arquivo com a resposta da IA |
| `--epic-suite-id` | No `publish`: ID da pasta do épico no Qase, quando ela não puder ser localizada sozinha |
| `--dry-run` | No `publish`: mostra o que seria criado, sem chamar o Qase |

## Revisão e aprovação

O arquivo `data/output/<HISTÓRIA>.json` contém:

- `acceptance_criteria` e `scenarios`: o que será publicado.
- `rejected_scenarios`: cenários com Gherkin inválido. Corrija e mova para `scenarios`, ou descarte.
- `issues`: problemas encontrados. `error` precisa de correção; `warning` é uma decisão do time.
- `approved`: precisa ser `true` para publicar.

Itens com `needs_confirmation: true` **não são publicados**. Eles marcam pontos em que a história não deixa o comportamento claro. Depois de confirmar a regra com o time, ajuste o texto e mude o campo para `false`.

## Hierarquia no Qase

```
[Épico já existente no Qase]
└── [US - 123] Título da história
    ├── AC – Critérios de Aceitação   → um caso por critério (CA01, CA02…)
    └── TC – Casos de Teste           → um caso por cenário (CT01, CT02…)
```

- A pasta do épico é localizada pela chave do Jira (ex.: `PROJ-10`) no título **ou na descrição** da pasta. Se não for encontrada, o programa cria uma; também é possível indicá-la com `--epic-suite-id`.
- A pasta da história é localizada pela chave ou pelo padrão `[US - 123]` e criada se não existir.
- Se houver mais de uma pasta candidata, o programa para e avisa, em vez de escolher.
- Os passos Gherkin são enviados no tipo Gherkin do Qase. Se o Qase recusar, o programa repete com passos clássicos (Given/When como ação, Then como resultado esperado) e avisa na tela.
- Cada caso recebe tags: épico, história, critério e tipo do cenário.

## Execução segura

- **Sem duplicar:** `data/registry/published_cases.json` guarda o que já foi publicado, com um hash do conteúdo. Rodar o `publish` de novo cria só o que faltar, inclusive depois de uma falha no meio.
- **Casos alterados:** se você editar um cenário já publicado, o programa avisa e **não** duplica nem sobrescreve. A atualização pela API ainda não está implementada.
- **Apagou algo no Qase?** Apague também `data/registry/` para o programa não achar que o item ainda existe.

## Estrutura do projeto

```
main.py                      # linha de comando
rodar.bat / rodar.sh         # atalhos que funcionam de qualquer pasta
src/
├── config.py                # .env e caminhos
├── integrations/            # jira_client, qase_client, ai_client
├── generators/              # prompts e geração de critérios/cenários
├── validators/              # Gherkin e rastreabilidade
├── models/schemas.py        # contratos de dados (pydantic)
├── services/                # fluxo principal e registro de publicados
└── utils/                   # conversor ADF, extração de JSON
tests/                       # testes automatizados (sem rede, com Jira/Qase falsos)
data/                        # gerado em execução: output/ e registry/
```

## Testes

```bash
pytest
```

Os testes usam clientes falsos de Jira, IA e Qase: não precisam de rede nem de credenciais.

## Solução de problemas

| Mensagem | Causa e solução |
|---|---|
| `can't open file 'main.py'` | O terminal está na pasta errada. Use `rodar.bat` / `rodar.sh` ou entre na pasta que contém `main.py`. |
| `Jira respondeu algo que não é JSON` | `JIRA_URL` com caminho extra. Use só `https://suaempresa.atlassian.net`. |
| `No connection adapters were found for 'JIRA_URL=...'` | Linha duplicada no `.env`: `JIRA_URL=JIRA_URL=...`. Deixe um único `JIRA_URL=`. |
| `Jira: erro 404 ao buscar ...` | Chave inexistente ou sem permissão. Confira a chave do card ou do épico. |
| `Qase: erro 404 ... suite/https:/...` | `QASE_PROJECT_CODE` com a URL. Use só o código do projeto. |
| `ModuleNotFoundError: No module named 'pydantic'` | Dependências não instaladas no ambiente virtual ativo. Rode `pip install -r requirements.txt`. |
| `429 - You have no credits remaining` | Sem créditos na API da OpenAI. Use o fluxo sem API (`--mode prompt` / `import`). |
| `Documentação não aprovada` | Marque `"approved": true` no JSON de revisão. |

## Limitações conhecidas

- A qualidade dos cenários depende da descrição do card. Revise sempre antes de aprovar.
- O texto dos cenários é escrito em português, com as palavras-chave Gherkin em inglês (`Given`, `When`, `Then`, `And`).
- Atualização de casos já publicados não está implementada.
- O programa publica no Qase; não executa os testes.

## Segurança

- Nunca envie o `.env` ao repositório. Se um token vazar, revogue-o e crie outro.
- A pasta `data/` pode conter texto de histórias e critérios da sua empresa. Ela está no `.gitignore`.
- O conteúdo dos cards é enviado à IA que você usar (API ou chat). Confira a política da sua empresa antes de usar com dados sensíveis.
# qase_automation_
# qase_automation_
