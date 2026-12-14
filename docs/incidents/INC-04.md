# INC-04: a fatura de IA triplicou sem nenhum erro

Ambiente: aplicação recebida (`app/` idêntico ao commit base `465b4ef`), a partir de `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`.

Atalho usado nos comandos (a borda em `localhost:8000`):

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

## Reprodução

```bash
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=6"
```

## O que foi observado

As duas chamadas `answer` seguidas têm `input_tokens` 1.645 e 1.643 e **`cached_tokens: 0`** nas duas, embora ~1.450 tokens (o manual do system prompt) sejam idênticos. Sem o desconto de 90% sobre a entrada repetida, cada chamada custa ~10x mais na parte repetida (US$ 0,0045 por chamada). `app/CHANGELOG.md`, entrada de 2026-08-12: a data e a hora passaram a ir no início das instruções.

## Causa

- [`app/assistant/prompt.py:66-68`](../../app/assistant/prompt.py) `system_prompt()`: devolve `f"Data e hora atual: {now}\n\n{MANUAL}"`. O timestamp muda a cada chamada e está na primeira linha, então o prefixo comum entre chamadas é de poucos caracteres (menos que os 1.024 tokens que o provider exige). Prompt caching é match de prefixo.

## Correção e cobertura

- ADR: [0003](../adr/0003-estrutura-do-prompt-para-cache-do-provider.md)
- Itens da suíte: `inc04-prefixo-cacheado`
- Estado depois da correção: a segunda chamada `answer` tem `cached_tokens: 1408` (de 1.641 tokens de entrada).
