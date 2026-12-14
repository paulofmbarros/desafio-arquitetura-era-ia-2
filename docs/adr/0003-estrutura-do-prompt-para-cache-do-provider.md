# 0003. Prefixo do prompt estático e dado variável no fim

- Status: aceita
- Data: 2026-12-14
- Nível: software
- Incidente: [INC-04](../incidents/INC-04.md)

## Contexto

O prompt caching do provider é por prefixo: a partir de 1.024 tokens idênticos com uma chamada dos últimos 5 minutos, o trecho repetido (em blocos de 128 tokens) é cobrado a 10%. Em 12/08 (`app/CHANGELOG.md`) a data e a hora atuais foram colocadas na primeira linha do system prompt, então o prefixo comum entre chamadas passou a ser de poucos caracteres. Observado na aplicação recebida: duas chamadas `answer` seguidas com 1.645 e 1.643 tokens de entrada e `cached_tokens: 0` nas duas, embora o manual do system prompt (~5.900 caracteres, ≈1.450 tokens) seja idêntico. Nenhum erro, só custo (cada chamada paga o preço cheio da parte repetida) e latência (0,4 ms por token não cacheado).

## Opções consideradas

1. Remover a data e a hora. Quebra a feature de 12/08 (o modelo precisa receber data e hora em toda chamada).
2. Manter a data no system prompt, mas arredondada (por dia). Cacheia só dentro do dia e ainda quebra o prefixo na virada; resolve metade.
3. Ordenar o prompt do mais estável ao mais variável: manual idêntico no system, depois pergunta, data e hora, empresa e contexto no user.

## Decisão

Opção 3. `prompt.system_prompt()` devolve só o `MANUAL` (idêntico byte a byte). `build_messages(..., now=None)` coloca `Data e hora atual: <ISO, BRT>` na mensagem do usuário, entre `QUESTION:` e `CONTEXT:` (linhas nesse intervalo são ignoradas pelo parser do provider, que exige `TASK: answer` na primeira linha). O modelo continua recebendo a data e a hora em toda chamada.

## Consequências

- O prefixo comum passa a ser todo o system message (≈1.450 tokens, 1.408 cobrados como cache). Se o manual crescer, o ganho cresce; se for editado, o primeiro pedido depois da edição paga cheio (esperado).
- O manual precisa continuar com pelo menos 1.024 tokens para o cache valer; `tests/test_prompt.py::test_system_message_is_long_enough_to_be_cached` trava isso.
- O cache de prompt vale para perguntas pessoais, que não passam pelo cache de respostas ([ADR-0001](0001-chave-e-politica-do-cache.md)).

## Evidência

Item: `inc04-prefixo-cacheado`. Testes: `tests/test_prompt.py`.

Observado na `main`, ambiente limpo, `POST :8090/admin/reset` e duas perguntas seguidas da Daniela: a chamada `answer` mais recente tem `input_tokens: 1641, cached_tokens: 1408` (a anterior, `cached_tokens: 0`, é a primeira da sequência). O trace em `development` mostra `Data e hora atual: ...` na mensagem enviada ao modelo.
