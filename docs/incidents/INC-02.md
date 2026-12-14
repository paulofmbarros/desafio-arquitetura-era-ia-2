# INC-02: saldo de férias de outra pessoa

Ambiente: aplicação recebida (`app/` idêntico ao commit base `465b4ef`), a partir de `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`.

Atalho usado nos comandos (a borda em `localhost:8000`):

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

## Reprodução

```bash
ask tok-ana    "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E002 -H "Content-Type: application/json" -d '{"vacation_days": 5}'
ask tok-carlos "Quantos dias de férias eu tenho?"
ask tok-bruno  "Quantos dias de férias eu tenho?"
```

## O que foi observado

| Quem | origin | Resposta |
|---|---|---|
| Ana | `model` | 18 dias (correto) |
| Carlos | `exact_cache` | **18 dias** (o saldo real dele é 7) |
| Carlos, depois do PATCH para 5 | `exact_cache` | **18 dias** (o `hr-fake` diz 5) |
| Bruno (**outra empresa**) | `exact_cache` | **18 dias** |

## Causa

- [`app/assistant/main.py:76-88`](../../app/assistant/main.py): a resposta montada com os dados do colaborador (`hr.get_employee`, `employee_block` em `prompt.py:71`) é gravada em `cache.put_exact`/`put_semantic` como se fosse resposta de política. A chave não contém colaborador, e o dado também envelhece: o cache não sabe que o `hr-fake` mudou.
- `app/assistant/hr.py:11` `is_personal` já sabe reconhecer a pergunta pessoal, mas a informação só é usada para buscar o colaborador, nunca para decidir se pode cachear.

## Correção e cobertura

- ADR: [0001](../adr/0001-chave-e-politica-do-cache.md)
- Itens da suíte: `inc02-saldo-carlos-nao-recebe-o-da-ana`, `inc02-saldo-nao-cruza-empresas`, `inc02-saldo-atualiza-quando-hr-muda`
- Estado depois da correção: Ana 18 dias, Carlos 7 dias e, depois do `PATCH` para 5, 5 dias, todos `origin: model` (pergunta pessoal nunca passa pelo cache).
