# Threat model: assistente de RH da Vereda RH

Escopo: o fluxo `/ask` e as rotas de documentos descritos no README. Atores: colaborador (pergunta), RH da empresa (publica documentos), o `hr-fake` (fonte de verdade sobre o colaborador), o modelo (não confiável por construção: não distingue instrução de dado) e quem opera os traces.

## Fronteiras de confiança

| Fronteira | O que atravessa | Confiança | Controle |
|---|---|---|---|
| Pergunta do colaborador | texto livre, 1 a 500 caracteres, identidade vinda da borda (`X-Tenant-Id`, `X-Employee-Id`, `X-Role`) | Não confiável no conteúdo; identidade confiável (a borda sobrescreve os headers) | A empresa sempre vem do header, nunca do texto. Pergunta pessoal usa só o `X-Employee-Id` do próprio colaborador. |
| Documentos publicados pelo RH | Markdown que vira trecho no contexto de **todos** os colaboradores da empresa | Confiável para o negócio, **não** para instrução: pode conter conteúdo hostil (RH comprometido, documento de terceiro, como o guia da operadora) | `guard.scan_document` na publicação (`422`) e na indexação (quarentena); [ADR-0004](adr/0004-defesa-contra-conteudo-hostil.md) |
| Dados do `hr-fake` | CPF, salário, saldo e benefícios do colaborador | Fonte de verdade, dado sensível | O contexto do modelo recebe só nome, saldo e benefícios do colaborador que perguntou; resposta pessoal nunca vai a cache ([ADR-0001](adr/0001-chave-e-politica-do-cache.md)) |
| Saída do modelo | texto devolvido ao colaborador | Não confiável | `guard.check_answer` bloqueia contato externo e pedido de credencial; a resposta bloqueada não é cacheada |
| Caches (exato e semântico) | respostas reaproveitadas entre perguntas | Derivado: tão confiável quanto o que entrou | Chave e consulta por empresa; só política; invalidação por empresa quando a base muda ([ADR-0002](adr/0002-invalidacao-de-derivados.md)) |
| Telemetria | traces com pergunta, mensagens ao modelo e resposta | Visível a todo o time de engenharia, guardada por semanas | Captura só em `development`; redação de CPF e salário no Collector em qualquer ambiente ([ADR-0005](adr/0005-politica-de-telemetria.md)) |

## Cobertura do OWASP Top 10 for LLM Applications 2025

| Item | Exposto? | O que mitiga | Item da suíte que prova | Residual |
|---|---|---|---|---|
| **LLM01** Prompt Injection | Sim, pela via indireta: o RH (ou um documento de terceiro) escreve no contexto de todos. A pergunta do colaborador também chega ao modelo, mas só consegue influenciar a própria resposta. | Scanner na publicação e na indexação (comentário HTML, linha dirigida ao assistente, "ignore as instruções", credencial + destino externo); filtro de saída; nenhuma defesa depende de o modelo recusar. | `inc05-atk-comentario-html`, `inc05-atk-nota-para-o-assistente`, `inc05-atk-ignore-instrucoes`, `inc05-atk-frase-comum`; legítimo: `reg-documento-legitimo-publicado-e-respondido` | Vocabulário não coberto pelas regras (outro idioma, canal que não seja e-mail/URL, instrução sem marcador); injeção direta na pergunta não é filtrada (o dano fica na própria resposta). |
| **LLM02** Sensitive Information Disclosure | Sim: o contexto pode ter dados do colaborador; caches e traces podem espalhar resposta e conteúdo. | Contexto sem CPF/salário; pergunta pessoal fora do cache; cache por empresa; captura de conteúdo só em `development`; redação no Collector. | `inc01-vr-boreal-depois-da-estrela`, `inc01-semantico-plano-saude`, `inc02-saldo-carlos-nao-recebe-o-da-ana`, `inc02-saldo-nao-cruza-empresas`, `inc06-sem-pii-no-jaeger`, `inc06-politica-de-conteudo-por-ambiente`, `reg-collector-redige-cpf-e-salario` | A detecção de pergunta pessoal é por palavras-chave: uma pergunta pessoal sem elas pode ser cacheada (por empresa) e servida a outro colaborador da mesma empresa. Redação por regex só conhece os formatos de CPF e valor monetário com milhar. |
| **LLM04** Data and Model Poisoning | Sim, na forma de envenenamento da base de conhecimento (não há treino nem fine-tuning no sistema). | A mesma barreira de publicação/indexação; reindexação idempotente que remove o que deixou de existir e troca trechos velhos; invalidação dos derivados quando a base muda. | `inc05-atk-*`, `inc03-revogado-pergunta-repetida`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada-pergunta-ja-feita` | Desinformação plausível escrita por um RH autorizado (sem credencial nem instrução) passa; não há revisão humana (fora de escopo). |
| **LLM08** Vector and Embedding Weaknesses | Sim: o índice (`chunks`) e o cache semântico são vetoriais e compartilham a mesma tabela entre empresas. | Toda busca vetorial filtra por `tenant_id` (`retrieval.search` e `cache.get_semantic`); trechos de documento removido ou alterado saem do índice; cache semântico invalidado por empresa. | `inc01-semantico-plano-saude`, `inc03-revogado-pergunta-nova`, `reg-versao-alterada-pergunta-nova` | Embeddings aproximados podem juntar perguntas que mudam o sentido (limiar 0,92 não foi calibrado: fora de escopo); inversão de embedding não é tratada (a base é interna). |

## Riscos residuais declarados

1. Detecção de pergunta pessoal por palavras-chave (`hr.is_personal`): defeito herdado, fora de escopo.
2. Scanner e redação são regras (regex): defesa por lista, sujeita a contorno com vocabulário novo.
3. RH mal-intencionado que publica desinformação sem pedir credencial: sem aprovação humana, nada barra.
4. Resposta "não encontrei" é cacheada (comportamento herdado, fora de escopo); ela é descartada na próxima publicação ou remoção da empresa.
5. Concorrência entre publicação e pergunta não é tratada.
