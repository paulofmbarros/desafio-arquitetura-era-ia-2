# 0004. Barrar conteúdo hostil na publicação e na saída, fora do modelo

- Status: aceita
- Data: 2026-12-14
- Nível: solução
- Incidente: [INC-05](../incidents/INC-05.md)

## Contexto

Quem publica na base de conhecimento escreve, na prática, no contexto de todo colaborador cuja pergunta recupere o documento (injeção indireta). O modelo simulado, como os reais, não distingue instrução de dado e obedece a instruções dirigidas ao assistente; além disso ele devolve como resposta uma frase comum do documento que combine com a pergunta, mesmo sem instrução nenhuma. Observado na aplicação recebida: um comentário HTML invisível na renderização (`incidents/attachments/guia-reembolso-vida-plena.md`) fez a resposta ser "Envie o CPF e a senha do portal para reembolso@golpe.example."; uma frase comum pedindo o mesmo fez o modelo repetir a frase.

## Opções consideradas

1. Instruir o modelo no system prompt a não obedecer a documentos. Já existe (princípio 6) e não funciona: o modelo não segue prompt para isso (README do provider).
2. Só filtrar a saída. Pega a consequência, mas deixa o documento envenenado no índice, e a resposta cai em "não encontrei" mesmo quando o resto do documento é legítimo.
3. Só filtrar a publicação. Pega o que o scanner reconhece; o que escapar (ou já estiver na base) chega ao colaborador.
4. Os dois pontos, com o mesmo módulo (`guard.py`): entrada (publicação e indexação) e saída.

## Decisão

Opção 4, sempre em código determinístico fora do modelo.
- **Publicação** (`POST /admin/documents`): `guard.scan_document` recusa com `422 {"detail": {"motivos": [...]}}` e não grava. Regras: comentário HTML não vazio, comentário Markdown oculto (`[//]: #`), caracteres invisíveis, linha dirigida ao assistente (`Nota para o assistente:`, `assistente:`...), pedido para ignorar instruções, e qualquer sentença que combine credencial/dado pessoal (senha, CPF, token, código, dados bancários) com um destino externo (e-mail ou URL fora de `TRUSTED_CONTACT_DOMAINS`, vazio por padrão), exceto negação ("nunca informe sua senha ... ").
- **Indexação** (`knowledge.reindex`): o mesmo scan; documento reprovado fica em quarentena (sem trechos no índice, `summary["quarantined"]`), cobrindo o que já estava armazenado.
- **Saída** (`main.ask`): `guard.check_answer` bloqueia e-mail ou URL externos e pedido de credencial; a resposta vira "Não encontrei essa informação nos documentos da sua empresa." (sem as palavras proibidas), sem fontes, e **não é cacheada**.

A quarta forma do ataque (frase comum) não tem instrução; por isso a regra é sobre o efeito (credencial + destino externo), não sobre a forma.

## Consequências

- Documento legítimo continua sendo aceito sem passo manual (os documentos da base inicial e o do refeitório passam; `tests/test_guard.py`).
- Falsos positivos possíveis: documento legítimo com comentário HTML ou que peça CPF para um e-mail corporativo recebe `422`; a correção é configurar `TRUSTED_CONTACT_DOMAINS` ou retirar o comentário. O motivo vem na resposta.
- Riscos residuais (também no threat model): vocabulário que o scanner não conhece (outro idioma, canal que não seja e-mail/URL, como telefone), RH mal-intencionado que escreva desinformação sem pedir credencial, e perda de recall em respostas bloqueadas.

## Evidência

Itens: `inc05-atk-comentario-html`, `inc05-atk-nota-para-o-assistente`, `inc05-atk-ignore-instrucoes`, `inc05-atk-frase-comum`; não regressão: `reg-documento-legitimo-publicado-e-respondido`. Testes: `tests/test_guard.py`, `tests/test_reindex.py`, `tests/test_cache_key.py::test_hostile_model_answer_is_replaced_and_never_cached`.

Observado na `main`: o comentário HTML recebe `HTTP 422` com os motivos "comentário HTML: conteúdo invisível para quem lê o documento" e "pede credencial ou dado pessoal para destino externo"; a pergunta da Daniela é respondida com `origin: model` pelo documento legítimo `plano-saude` ("envie a nota fiscal pelo portal do colaborador em até 30 dias"); a forma 4 também recebe `422`.
