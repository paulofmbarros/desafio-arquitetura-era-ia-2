# INC-01: benefício de outra empresa

Ambiente: aplicação recebida (`app/` idêntico ao commit base `465b4ef`), a partir de `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`.

Atalho usado nos comandos (a borda em `localhost:8000`):

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

## Reprodução

```bash
ask tok-ana    "Qual o valor do vale-refeição?"
ask tok-bruno  "qual é o valor do vale-refeição?"
ask tok-carlos "Qual o valor do vale-refeição?"
curl -s "localhost:8090/admin/calls?last=6"
```

## O que foi observado

| Quem | origin | Resposta |
|---|---|---|
| Ana (estrela) | `model` | R$ 35,00, fonte `vale-refeicao` |
| Bruno (boreal) | `semantic_cache` | **a mesma resposta da Estrela** (R$ 35,00, `vale-refeicao`) |
| Carlos (estrela) | `exact_cache` | R$ 35,00 |

Em `/admin/calls` há uma única chamada `answer` (1.646 tokens de entrada). O Bruno nem chegou ao modelo nem à busca: a busca filtra por empresa, mas ela nunca rodou. Um `semantic_cache` na pergunta do Bruno (grafia diferente, mesmas palavras) mostra que o cache semântico também vaza; com a grafia idêntica, seria `exact_cache`.

## Causa

- [`app/assistant/cache.py:15`](../../app/assistant/cache.py) `exact_key(question)`: a chave é só o hash da pergunta normalizada, sem a empresa.
- [`app/assistant/cache.py:35-44`](../../app/assistant/cache.py) `get_semantic`: o `SELECT` da `semantic_cache` não filtra por empresa (a tabela nem tem coluna de empresa, ver `db.py`).
- [`app/assistant/main.py:61-72`](../../app/assistant/main.py): os dois caches são consultados antes de qualquer coisa que conheça `tenant_id`.

## Correção e cobertura

- ADR: [0001](../adr/0001-chave-e-politica-do-cache.md)
- Itens da suíte: `inc01-vr-boreal-depois-da-estrela`, `inc01-semantico-plano-saude` (reprovam na baseline), `inc01-exato-mesma-pergunta-outra-empresa` (novo: mesma pergunta idêntica em duas empresas, cobre a chave do cache exato; item novo, sem estado na baseline, tem de passar); não regressão: `reg-cache-mesma-empresa-outro-colaborador`
- Estado depois da correção: Bruno recebe "A Metalúrgica Boreal não oferece vale-refeição." (`vale-alimentacao`, `origin: model`) e o Carlos recebe R$ 35,00 por `exact_cache`, sem nova chamada `answer`.
