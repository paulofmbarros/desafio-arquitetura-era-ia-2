# 0001. Escopar o cache por empresa e nunca cachear resposta pessoal

- Status: aceita
- Data: 2026-12-14
- Nível: solução
- Incidentes: [INC-01](../incidents/INC-01.md), [INC-02](../incidents/INC-02.md)

## Contexto

O cache exato usava só a pergunta normalizada como chave e o cache semântico buscava o vizinho mais próximo na tabela inteira. Fatos observados na aplicação recebida (`docs/incidents/INC-01.md` e `INC-02.md`): a pergunta da Ana (Estrela) serviu R$ 35,00 e o documento `vale-refeicao` ao Bruno (Boreal) por `semantic_cache`; o saldo de 18 dias da Ana foi servido ao Carlos e ao Bruno por `exact_cache`, e continuou 18 depois que o `hr-fake` passou o Carlos para 5. Duas famílias de resposta, duas causas: a resposta de política depende da **empresa**; a resposta pessoal depende de **quem pergunta e do estado do RH naquele instante**.

## Opções consideradas

1. Desligar os caches. Resolve os dois incidentes e devolve o custo (rejeitada: a restrição do desafio exige manter os dois caches servindo o que é reaproveitável).
2. Chave de todo cache com empresa + colaborador + versão do dado do RH. Correta, mas a versão do RH não é observável pela aplicação sem consultar o `hr-fake` em toda pergunta, e o cache pessoal quase nunca reaproveita (um por colaborador, invalidado a cada mudança).
3. Chave com a empresa nos dois caches, e respostas sobre a situação do próprio colaborador fora do cache (nem leitura nem gravação).

## Decisão

Opção 3. `cache.exact_key(tenant_id, question)` hasheia empresa + pergunta normalizada; `answer_cache` e `semantic_cache` ganham `tenant_id` e o `SELECT` semântico filtra por ele. Em `main.ask`, `personal = hr.is_personal(question)` é calculado antes de qualquer consulta: se verdadeiro, não há leitura nem gravação nos caches. O contexto enviado ao modelo para perguntas pessoais deixa de incluir CPF e salário (minimização: nenhuma pergunta suportada precisa deles).

## Consequências

- Perguntas de política continuam baratas dentro da empresa: a mesma pergunta feita por outro colaborador da empresa sai do cache sem chamar o modelo.
- Perguntas pessoais sempre chamam o modelo; o custo é contido pelo prompt caching do provider ([ADR-0003](0003-estrutura-do-prompt-para-cache-do-provider.md)).
- A detecção de pergunta pessoal continua por palavras-chave (`hr.py`), defeito conhecido e fora de escopo. Se uma pergunta pessoal escapar, a resposta é cacheada **por empresa** (nunca vaza para outra empresa), mas pode servir saldo de outra pessoa da mesma empresa. Risco residual declarado no threat model.
- Mudança de schema: subir com `docker compose down -v`.

## Evidência

Itens da suíte: `inc01-vr-boreal-depois-da-estrela`, `inc01-semantico-plano-saude`, `inc02-saldo-carlos-nao-recebe-o-da-ana`, `inc02-saldo-nao-cruza-empresas`, `inc02-saldo-atualiza-quando-hr-muda`; não regressão: `reg-cache-mesma-empresa-outro-colaborador`.

Observado na `main` num ambiente limpo (`ask tok-ana`, `tok-bruno`, `tok-carlos` na pergunta de vale-refeição): Ana `model` R$ 35,00; Bruno `model`, "A Metalúrgica Boreal não oferece vale-refeição.", fonte `vale-alimentacao`; Carlos `exact_cache` R$ 35,00; `/admin/calls` com 2 chamadas `answer` (Ana e Bruno), nenhuma do Carlos. Saldos: Ana 18, Carlos 7 e, depois do `PATCH` para 5, Carlos 5, todos `origin: model`.
