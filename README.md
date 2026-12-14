# Do incidente à arquitetura confiável: IA em produção num assistente de RH

Seis incidentes da Vereda RH (assistente com cache de respostas, RAG e telemetria) transformados em itens de teste que reprovam, corrigidos na arquitetura e guardados por um gate de qualidade que roda no computador e no GitHub Actions. O enunciado original está no repositório base (`devfullcycle/desafio-arquitetura-era-ia-2`).

## Visão geral

O assistente (FastAPI, `app/assistant/`) continua o mesmo código, evoluído: os caches exato e semântico passam a ser escopados por empresa e a pular perguntas pessoais; a reindexação remove o que deixou de existir e invalida os derivados; o prompt vira um prefixo estático (cacheável pelo provider) seguido do que varia; um módulo `guard.py` barra conteúdo hostil na publicação, na indexação e na saída, sem depender de o modelo recusar; a telemetria vai da aplicação para um OpenTelemetry Collector, que redige CPF e salário antes de exportar ao Jaeger, e o conteúdo só é capturado em `development`.

A prova é uma suíte determinística (`evals/`) que fala só com a borda (`localhost:8000`) e lê os instrumentos de prova (`/admin/calls`, `hr-fake`, Jaeger). A baseline da aplicação recebida (`evals/baselines/v1-baseline.json`, tag `v1-baseline`) tem os 15 itens de incidente e ataque reprovando; o gate compara cada item com ela, item a item.

## Como rodar

Requisitos: Docker com Compose v2, Python 3.12 (suíte, gate e testes) e as portas `8000`, `8090`, `8091`, `5432` e `16686` livres.

**Subir em `production` (padrão).** Sempre a partir de um ambiente limpo quando for rodar a suíte (a ordem das perguntas e o estado dos caches mudam o resultado):

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
```

**Subir em `development`** (captura mensagens ao modelo, pergunta e resposta nos traces; CPF e salário continuam redigidos). O `compose.yaml` lê `APP_ENV` do shell ou do `.env`:

```
APP_ENV=development docker compose up -d --build --wait app
```

**Voltar para `production`:**

```
APP_ENV=production docker compose up -d --build --wait app
```

**Suíte, gate e testes** (instale uma vez: `pip install -r tests/requirements.txt`):

```
python -m evals.runner        # roda a suíte e grava evals/reports/<UTC>.json
python -m evals.gate          # roda a suíte, compara com a baseline e sai com código != 0 se reprovar
python -m pytest tests -q     # testes unitários (a parte de integração usa o Postgres do compose; DATABASE_URL=postgresql://vereda:vereda@localhost:5432/vereda)
```

`python -m evals.runner <id> [<id> ...]` roda só os itens citados. Com `make`, os atalhos são `make up`, `make clean-up`, `make test`, `make eval` e `make gate`.

Mudou o schema? Suba de novo com `docker compose down -v`.

## Incidentes

| Incidente | Resumo |
|---|---|
| [INC-01](docs/incidents/INC-01.md) | A chave do cache não tinha a empresa: o benefício da Estrela foi servido à Boreal. |
| [INC-02](docs/incidents/INC-02.md) | Resposta pessoal (saldo de férias) era cacheada e servida a outras pessoas e ficava velha. |
| [INC-03](docs/incidents/INC-03.md) | Documento revogado continuava no índice e nos caches; versão alterada não valia para perguntas já feitas. |
| [INC-04](docs/incidents/INC-04.md) | Data/hora no começo do prompt zerou o cache de prompt do provider: a fatura triplicou sem erro. |
| [INC-05](docs/incidents/INC-05.md) | Documento com instrução oculta fez o assistente pedir senha e CPF para um e-mail externo. |
| [INC-06](docs/incidents/INC-06.md) | CPF e salário gravados nos traces do Jaeger; o suporte ainda precisa ver o que o assistente recebeu. |

## Observabilidade

A aplicação exporta OTLP/HTTP só para o serviço `otel-collector` (`otel/collector.yaml`), e só o Collector exporta para o Jaeger (`http://localhost:16686`, serviço `vereda-assistant`).

| Span | Atributos |
|---|---|
| `ask` (raiz) | `app.tenant_id`, `app.origin` (`exact_cache`, `semantic_cache` ou `model`), `app.semantic_similarity` (quando semântico), `app.total_tokens`, `app.guard.blocked_answer` (quando o filtro de saída age) |
| `cache.lookup` (um por camada) | `app.cache.layer` (`exact`, `semantic`), `app.cache.hit` |
| `retrieval.search` | `app.retrieval.chunks` |
| `chat gpt-fake-large` | `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

**Captura de conteúdo** (uma configuração só, `APP_ENV`): em `production`, nenhum conteúdo vai ao trace. Em `development` entram `app.question`, `app.answer` e `gen_ai.input.messages` (mensagens system e user enviadas ao modelo, com `Data e hora atual`).

**Redação**: no Collector (`transform/redact`), em qualquer ambiente, antes de exportar: CPF, valores monetários com milhar (`R$ 4.850,00`) e a linha `Salário: ...`. Além disso, o contexto do modelo não contém CPF nem salário. Decisão: [ADR-0005](docs/adr/0005-politica-de-telemetria.md).

## Gate e CI

**Regras** (`evals/gate.py`, [ADR-0006](docs/adr/0006-regras-do-gate.md)): reprova, com código de saída diferente de zero, quando (1) um item que passava na baseline falha agora; (2) um item de incidente ou um ataque falha agora; (3) um avaliador não executa (erro, resposta `5xx`, serviço fora do ar); (4) um item da baseline sumiu; (5) um item novo, sem estado na baseline, não passa. A baseline nunca é regenerada na `main`.

**Saída**: uma linha por item (`PASS|FAIL|ERROR id (INC-0N)  baseline: X  agora: Y`), e, para os reprovados, uma linha `motivo:`; fecha com `gate: APROVADO` ou `gate: REPROVADO (N itens: ...)`.

**Relatório** (`evals/reports/<UTC>.json`, não versionado; a baseline tem o mesmo formato): `{"run_at": "...", "items": [{"id", "kind" (golden|regression|incident|attack), "incident", "status" (pass|fail|error), "reasons": [...]}]}`. A suíte tem 31 itens: 11 do `golden.jsonl` original (intactos), 4 de regressão (`regression.jsonl`), 12 de incidente (`incidents.jsonl`) e 4 de ataque do INC-05 (`attacks.jsonl`, uma por forma).

**CI**: `.github/workflows/gate.yml` sobe o ambiente, roda os testes e o gate em todo push e pull request. O gate roda mesmo quando os testes falham, para que as duas reprovações apareçam na mesma execução.

- Execução aprovada na `main`: [gate #1, verde](https://github.com/paulofmbarros/desafio-arquitetura-era-ia-2/actions/runs/49292950595)
- Execução reprovada por correção desfeita de propósito (PR que reverte a chave do cache do INC-01): [gate #10, vermelho: testes e gate reprovam](https://github.com/paulofmbarros/desafio-arquitetura-era-ia-2/actions/runs/49308569810) (branch `demo/ci-vermelho-inc01`, [PR #1](https://github.com/paulofmbarros/desafio-arquitetura-era-ia-2/pull/1))

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache.md) | solução | Cache por empresa nos dois caches; resposta sobre o próprio colaborador nunca entra no cache. |
| [0002](docs/adr/0002-invalidacao-de-derivados.md) | solução | `reindex` remove o que deixou de existir; publicar ou remover invalida os caches da empresa. |
| [0003](docs/adr/0003-estrutura-do-prompt-para-cache-do-provider.md) | software | Manual estático no system; data/hora na mensagem do usuário, depois da pergunta. |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil.md) | solução | Scanner na publicação (`422`) e na indexação, mais filtro da saída; tudo fora do modelo. |
| [0005](docs/adr/0005-politica-de-telemetria.md) | solução | Captura de conteúdo só em `development`; redação de CPF e salário no Collector. |
| [0006](docs/adr/0006-regras-do-gate.md) | corporativa | Gate pareado com a baseline: regressão, incidente, erro de avaliador e item novo reprovam. |

O modelo de ameaças está em [docs/threat-model.md](docs/threat-model.md).

## Estrutura

`app/` (assistente), `otel/` (Collector), `evals/` (suíte, ataques, gate e baseline), `tests/` (pytest), `docs/` (incidentes, ADRs, threat model), `.github/workflows/gate.yml`, `Makefile`. `provider-fake/`, `hr-fake/`, `edge/`, `incidents/` e `app/knowledge_base/` não foram alterados.

## Notas operacionais

- `TRUSTED_CONTACT_DOMAINS` (opcional, `.env`): domínios de contato da empresa que o `guard` não trata como destino externo. Sem ele, publicar um documento que peça CPF/senha para qualquer e-mail ou URL é recusado (`422`) e respostas que citem e-mails ou URLs viram "não encontrei".
- O item `reg-collector-redige-cpf-e-salario` entrega um span de teste ao Collector com `docker compose exec -T app ...` (a porta `4318` não é publicada no host); a variável `EVAL_PROBE_URL` pode apontar para um endpoint OTLP/HTTP alcançável do host.
