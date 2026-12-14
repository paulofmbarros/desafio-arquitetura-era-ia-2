# Changelog do assistente

## 2026-12-14
- Cache de respostas por empresa (exato e semântico) e perguntas sobre a situação do próprio colaborador fora do cache (INC-01, INC-02). O contexto do modelo deixa de receber CPF e salário.
- Publicar ou remover um documento reindexa a empresa, remove trechos de documentos que deixaram de existir e invalida os caches da empresa (INC-03).
- Prompt reordenado para o cache do provider: manual estático no system e data/hora atual na mensagem do usuário; o modelo continua recebendo data e hora em toda chamada (INC-04).
- Defesa contra conteúdo hostil na base: publicação recusada com `422`, quarentena na indexação e filtro da resposta (INC-05).
- Telemetria via OpenTelemetry Collector, com spans por etapa, atributos GenAI e captura de conteúdo só em `development`; CPF e salário são redigidos no Collector (INC-06).

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
