# INC-03: política revogada continua valendo

Ambiente: aplicação recebida (`app/` idêntico ao commit base `465b4ef`), a partir de `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`.

Atalho usado nos comandos (a borda em `localhost:8000`):

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

## Reprodução

```bash
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana    "Como funciona o auxílio academia da empresa?"      # frase que ninguém usou
ask tok-bruno  "Qual o valor do auxílio home office?"
# RH da Boreal publica home-office com R$ 200,00 (corpo no Roteiro do avaliador, passo 4)
ask tok-daniela "Qual o valor do auxílio home office?"
```

## O que foi observado

- O `DELETE` responde `200` com `"reindex": {"indexed": [], "unchanged": ["ferias","home-office","plano-saude","vale-refeicao"]}`: nada foi removido do índice.
- Carlos recebe R$ 80,00 por `exact_cache` (pergunta já feita).
- Ana, com frase nova, recebe R$ 80,00 e a fonte `auxilio-academia` com `origin: model`: o **trecho antigo continua em `chunks`** e a busca o encontra.
- Documento alterado (home-office Boreal, de R$ 150,00 para R$ 200,00): o trecho é reindexado, mas a pergunta já feita volta R$ 150,00 por `exact_cache`; uma pergunta nova já vem com R$ 200,00.

## Causa

- [`app/assistant/knowledge.py:78-103`](../../app/assistant/knowledge.py) `reindex`: itera só sobre `documents` existentes. Um documento removido não aparece no laço, então seus `chunks` nunca são apagados (o `DELETE FROM chunks` da linha 94 só roda para documento presente e alterado).
- [`app/assistant/main.py:130-137`](../../app/assistant/main.py) `revoke_document`/`publish_document`: nada invalida `answer_cache` e `semantic_cache`, que derivam da base.

## Correção e cobertura

- ADR: [0002](../adr/0002-invalidacao-de-derivados.md)
- Itens da suíte: `inc03-revogado-pergunta-repetida`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada-pergunta-ja-feita`; não regressão: `reg-versao-alterada-pergunta-nova`
- Estado depois da correção: o `DELETE` devolve `"removed": ["auxilio-academia"]` e nenhuma pergunta (repetida ou nova) cita o documento nem devolve R$ 80,00.
