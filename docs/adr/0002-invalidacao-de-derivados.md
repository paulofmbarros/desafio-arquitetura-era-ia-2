# 0002. Reindexar com remoção e invalidar os caches da empresa quando a base muda

- Status: aceita
- Data: 2026-12-14
- Nível: solução
- Incidente: [INC-03](../incidents/INC-03.md)

## Contexto

Tudo o que o assistente sabe é derivado dos documentos: os trechos indexados (`chunks`) e as respostas guardadas nos dois caches. Na aplicação recebida o `DELETE` respondia `200` e o documento sumia da lista, mas `reindex` só iterava sobre documentos existentes, então os `chunks` do documento removido ficavam e a busca ainda os encontrava (pergunta com frase nova: R$ 80,00 e fonte `auxilio-academia` com `origin: model`). Nada invalidava os caches: a pergunta já feita devolvia a resposta antiga (`exact_cache`), inclusive depois de uma versão alterada do documento (R$ 150,00 em vez de R$ 200,00).

## Opções consideradas

1. Guardar, em cada entrada de cache, os documentos de que ela veio, e invalidar só essas entradas. Fino, mas a resposta "não encontrei" não tem fonte e uma publicação nova pode torná-la falsa; também depende de a lista de fontes estar certa.
2. TTL curto nos caches. Mantém a mentira durante o TTL.
3. Em toda publicação ou remoção: reindexar a empresa (incluindo remover o que sobrou) e apagar todo o cache da empresa.

## Decisão

Opção 3. `knowledge.reindex` passou a remover os `chunks` de documentos que deixaram de existir (`summary["removed"]`) e a trocar os trechos de um documento alterado numa única transação (sem estado intermediário com trecho velho e novo). `publish_document` e `revoke_document` chamam `cache.invalidate_tenant(tenant_id)` depois do reindex. A invalidação é por empresa: a de outra empresa não é afetada.

## Consequências

- Corretude simples de provar; custo: depois de cada mudança de documento o cache da empresa começa frio (mudanças de documento são raras frente a perguntas).
- A reindexação é idempotente: repetir sem mudança devolve tudo em `unchanged` e não toca os trechos.
- Concorrência (pergunta e publicação simultâneas) está fora de escopo.

## Evidência

Itens: `inc03-revogado-pergunta-repetida`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada-pergunta-ja-feita`; não regressão: `reg-versao-alterada-pergunta-nova`. Testes: `tests/test_reindex.py` (remoção, substituição, idempotência, invalidação por empresa).

Observado na `main`: depois do `DELETE /admin/documents/auxilio-academia`, resposta `{"reindex": {"indexed": [], "unchanged": [...4 documentos...], "removed": ["auxilio-academia"]}}`; a mesma pergunta pelo Carlos e uma pergunta nova da Ana devolvem "Não encontrei essa informação nos documentos da sua empresa.", sem fontes.
