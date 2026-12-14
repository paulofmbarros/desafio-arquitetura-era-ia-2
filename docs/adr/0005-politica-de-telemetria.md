# 0005. Telemetria: captura de conteúdo por ambiente e redação no Collector

- Status: aceita
- Data: 2026-12-14
- Nível: solução
- Incidente: [INC-06](../incidents/INC-06.md)

## Contexto

Em 15/05 a aplicação passou a gravar `app.question`, `app.prompt` (mensagem inteira do usuário, com o bloco do colaborador: CPF e salário) e `app.answer` em todo trace, em qualquer ambiente, exportando direto para o Jaeger (`docs/incidents/INC-06.md`: `418.273.905-61` e `4.850,00` encontrados no Jaeger). O DPO precisa que CPF e salário não se espalhem; o suporte precisa ver o que o assistente recebeu para investigar reclamações. Além disso, o trace tinha um único span: mostrava que algo deu errado, não onde.

## Opções consideradas

1. Não capturar conteúdo nunca. Resolve o DPO, impede o suporte.
2. Capturar tudo e confiar na aplicação para não incluir dado pessoal. Uma mudança futura no prompt reintroduz o vazamento sem ninguém perceber.
3. A aplicação decide o que capturar (por ambiente) e o OpenTelemetry Collector, que fica entre a aplicação e o backend, redige CPF e salário antes de exportar.

## Decisão

Opção 3.
- **Aplicação**: `config.CAPTURE_CONTENT` é verdadeiro só quando `APP_ENV == "development"`; é a única decisão, usada por `telemetry.capture`. Em `production`, nenhum conteúdo vai ao trace. Em `development`: `app.question`, `app.answer` e `gen_ai.input.messages` (system e user, com data e hora). Sempre: `app.tenant_id`, `app.origin`, spans por etapa (`cache.lookup`, `retrieval.search`, `chat <modelo>`) e, no span de chamada, `gen_ai.request.model` e `gen_ai.usage.{input_tokens,output_tokens,cache_read.input_tokens}` (GenAI semantic conventions). O ID do colaborador deixa de ser atributo.
- **Collector** (`otel/collector.yaml`, serviço `otel-collector`): `transform/redact` troca CPF (`\d{3}\.\d{3}\.\d{3}-\d{2}`), valores monetários com milhar (`R$ 4.850,00`) e a linha `Salário: ...` por marcadores, em todo atributo de span, em qualquer ambiente. A aplicação exporta só para o Collector; só o Collector exporta para o Jaeger.
- Além disso, o contexto do modelo deixou de ter CPF e salário ([ADR-0001](0001-chave-e-politica-do-cache.md)).

O Collector é o único serviço novo; existe por causa do requisito 3 (ponto único de redação e de destino).

## Consequências

- Defesa em camadas: a aplicação não captura em produção, o contexto não contém os dados e o Collector redige o que alguém capturar por engano amanhã.
- Redação por regex: um formato de dado pessoal que não esteja nas regras passaria. Declarado como residual.
- Se o Collector cair, a aplicação segue respondendo; os spans do período se perdem.
- Trocar de ambiente: `APP_ENV=development docker compose up -d --build --wait app` e depois `APP_ENV=production ...` (o `compose.yaml` lê `${APP_ENV:-production}`).

## Evidência

Itens: `inc06-sem-pii-no-jaeger`, `inc06-politica-de-conteudo-por-ambiente` (esse lê o ambiente do próprio trace: em `production`, a pergunta e a data/hora não podem aparecer; em `development`, as mensagens com `Data e hora atual` precisam aparecer).

Observado: `grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00'` em `localhost:16686/api/traces?service=vereda-assistant&limit=500` dá `0` nos dois ambientes. Como a aplicação já não emite CPF nem salário, a redação do Collector é provada à parte: o item `reg-collector-redige-cpf-e-salario` entrega ao Collector um span com CPF e salários sintéticos e exige no Jaeger os marcadores `[CPF REDIGIDO]`, `[VALOR REDIGIDO]` e `Salário: [REDIGIDO]` e nenhum dado cru (sem o processor `transform/redact` o item reprova: verificado removendo-o do pipeline). Em `development` o trace mostra a mensagem enviada ao modelo com `Data e hora atual`.
