# INC-06: CPF e salário na telemetria

Ambiente: aplicação recebida (`app/` idêntico ao commit base `465b4ef`), a partir de `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`.

Atalho usado nos comandos (a borda em `localhost:8000`):

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

## Reprodução

```bash
ask tok-ana "Quantos dias de férias eu tenho?"
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" > traces.json
grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' traces.json
grep -o 'Quantos dias de férias eu tenho' traces.json | wc -l
```

Também visível na interface: `http://localhost:16686`, serviço `vereda-assistant`, span `ask`, tag `app.prompt`.

## O que foi observado

Depois do roteiro de reprodução dos incidentes anteriores, a busca por CPF/salário encontrou `418.273.905-61` (CPF da Ana) e `4.850,00` (salário da Ana), e a pergunta aparece 5 vezes. Atributos gravados no span `ask`: `app.question`, `app.prompt`, `app.answer`, `app.employee_id`, `app.tenant_id`, `app.origin`, `app.total_tokens`. O app roda com `APP_ENV=production` e mesmo assim grava tudo. Não há spans por etapa: o trace tem só o span `ask`.

## Causa

- [`app/assistant/main.py:59`, `91-92`](../../app/assistant/main.py): `span.set_attribute("app.question"|"app.prompt"|"app.answer", ...)` incondicionais, em qualquer ambiente. `app.prompt` é a mensagem do usuário inteira, que inclui o `employee_block` ([`prompt.py:71-78`](../../app/assistant/prompt.py)) com `CPF:` e `Salário:`.
- [`app/assistant/telemetry.py:16`](../../app/assistant/telemetry.py) e `compose.yaml:44`: a aplicação exporta direto para o Jaeger; não há nenhum ponto onde o dado possa ser redigido antes do backend.

## Correção e cobertura

- ADR: [0005](../adr/0005-politica-de-telemetria.md)
- Itens da suíte: `inc06-sem-pii-no-jaeger`, `inc06-politica-de-conteudo-por-ambiente`
- Estado depois da correção: spans por etapa no Jaeger, nenhum CPF/salário nos traces em `production` nem em `development`, e conteúdo (mensagens com data/hora) só em `development`.
