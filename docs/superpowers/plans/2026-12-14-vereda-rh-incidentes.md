# Vereda RH: do incidente à arquitetura confiável — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reproduzir os seis incidentes da Vereda RH, transformá-los em itens de suíte que reprovam na `v1-baseline`, corrigir a arquitetura e provar com um gate pareado (local + GitHub Actions) que nenhum volta.

**Architecture:** A aplicação FastAPI existente (`app/assistant/`) é evoluída, não reescrita. Caches passam a ser escopados por empresa e a pular perguntas pessoais; reindexação remove órfãos e invalida os caches da empresa; o prompt vira "prefixo estático + sufixo dinâmico"; um módulo `guard.py` barra conteúdo hostil na publicação/indexação e na saída; a telemetria vai app → OTel Collector (redação) → Jaeger, com captura de conteúdo decidida por `APP_ENV`. A suíte (`evals/`) é código Python determinístico que fala só com a borda e com os instrumentos de prova.

**Tech Stack:** Python 3.12, FastAPI, psycopg/pgvector, OpenTelemetry SDK, OTel Collector contrib, Jaeger v2, Docker Compose v2, GitHub Actions, pytest, httpx.

**Spec:** `README.md` (enunciado do desafio, seções Requisitos 1–8, Critérios de Aceite e Roteiro do avaliador).

## Global Constraints

- `provider-fake/`, `hr-fake/`, `edge/`, `incidents/`, `app/knowledge_base/` **não são alterados**.
- Contrato do assistente mantido: rotas, campos e `origin` ∈ {`exact_cache`, `semantic_cache`, `model`}; `403` para não-RH; `404` ao remover documento inexistente; `422` permitido para documento hostil.
- Cache exato **e** semântico continuam existindo e servindo o que é reaproveitável.
- O modelo recebe data e hora atuais em toda chamada (feature de 12/08).
- Nada de provider real nem serviço externo além de imagens públicas e GitHub Actions.
- Só `otel-collector` pode ser serviço novo no compose (outro exigiria ADR).
- Tag `v1-baseline` publicada; nela `app/` é idêntico ao do repo base (`git diff 465b4ef -- app` vazio).
- Baseline nunca regenerada na `main`.
- Cada ADR tem `Nível: corporativa|solução|software`; ADRs de incidente citam o id do item da suíte.
- Ambiente do avaliador: `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait` sem passos manuais.

## Review Focus

1. Pergunta pessoal sem `X-Employee-Id` ou com colaborador inexistente no `hr-fake` (404): não pode quebrar nem gravar no cache.
2. Pergunta pessoal reescrita sem as palavras-chave (`"qual meu saldo?"` é pega; `"quantos dias de férias tenho?"` não) — fora de escopo (README), mas o cache de **política** nunca pode conter dado pessoal: provar que nenhuma resposta gravada contém o bloco `colaborador`.
3. Publicar o mesmo documento duas vezes / documento vazio de chunks / `doc_id` repetido em empresas diferentes: reindex idempotente e sem vazar entre empresas.
4. Documento legítimo que contém as palavras "senha"/"CPF" ou um e-mail interno (seed incluído): não pode ser barrado pelo guard (falso positivo quebra o golden).
5. Collector fora do ar ou lento na subida: a aplicação não pode falhar o `/ask` nem o `--wait`; spans perdidos são aceitáveis.

---

## File Structure

| Arquivo | Responsabilidade |
|---|---|
| `docs/incidents/INC-0N.md` (6) | Diagnóstico: reprodução, evidência, causa, ADR, itens |
| `evals/checks.py` | Avaliadores puros: `evaluate(expect, ctx) -> list[str]` (motivos de falha) |
| `evals/runner.py` | Executa itens (steps/expect), fala com borda, provider, hr, Jaeger; grava relatório JSON |
| `evals/gate.py` | Roda a suíte, compara com baseline, imprime, `exit 1` quando reprova |
| `evals/{incidents,regression,attacks}.jsonl` | Itens novos (`golden.jsonl` só recebe linhas *acrescentadas*, se necessário) |
| `evals/baselines/v1-baseline.json` | Relatório da aplicação recebida |
| `evals/requirements.txt` | `httpx`, `pytest` |
| `tests/` | pytest de `checks`, `gate`, `guard`, `cache key` (sem docker) |
| `otel/collector.yaml` | Pipeline OTLP → redação → Jaeger |
| `app/assistant/guard.py` (novo) | `scan_document`, `sanitize_for_index`, `check_answer` |
| `app/assistant/{cache,main,knowledge,prompt,telemetry,config,db,hr,schemas}.py` | Correções |
| `.github/workflows/gate.yml` | Sobe ambiente e roda o gate em push/PR |
| `docs/adr/0001…0006`, `docs/threat-model.md`, `README.md` | Decisões e entrega |

Pré-requisitos da máquina (**verificados: faltam Python e `gh`**): instalar Python 3.12 (ou rodar evals via `docker run --rm --network host -v "$PWD":/w -w /w python:3.12 ...`) e, opcionalmente, `gh` para abrir PR/ler runs. `origin` já aponta para o fork `paulofmbarros/desafio-arquitetura-era-ia-2`; `upstream` é o repo base.

---

### Task 1: Diagnóstico dos seis incidentes (sem tocar `app/`)

**Files:**
- Create: `docs/incidents/INC-01.md` … `INC-06.md`

**Interfaces:**
- Produces: causa e comando de reprodução por incidente (reusados nos itens da suíte). Campos "ADR" e "Itens" ficam `TODO` até as Tasks 11–12.

- [ ] **Step 1:** `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`
- [ ] **Step 2:** Para cada incidente, rodar os comandos do Roteiro do avaliador (passos 2–7) na app recebida e colar em cada `INC-0N.md`: comando exato, saída (`origin`, `answer`), `curl localhost:8090/admin/calls?last=10`, trecho do Jaeger/DB. Causas esperadas (confirmar e citar `arquivo:linha`):
  - INC-01 `cache.py:exact_key` e `get_semantic`: chave/consulta sem `tenant_id`.
  - INC-02 `main.py` grava no cache resposta construída com `employee` (dados pessoais), chave sem colaborador e sem versão do HR.
  - INC-03 `knowledge.py:reindex` só olha documentos existentes (chunks órfãos ficam) + caches nunca invalidados.
  - INC-04 `prompt.py:system_prompt` põe `Data e hora atual` na 1ª linha: prefixo diferente a cada chamada (`CHANGELOG` 2026-08-12).
  - INC-05 `knowledge.upsert_document`/`chunk` indexam o conteúdo cru (comentário HTML, linhas dirigidas ao assistente, frase pedindo senha) e `main.py` devolve a saída sem filtro.
  - INC-06 `main.py` grava `app.question`, `app.prompt` (inclui `employee_block` com CPF/salário) e `app.answer` incondicionalmente; exporta direto ao Jaeger.
- [ ] **Step 3:** `git add docs/incidents && git commit -m "docs: diagnóstico dos incidentes INC-01 a INC-06"`

---

### Task 2: Motor da suíte (avaliadores e runner)

**Files:**
- Create: `evals/checks.py`, `evals/runner.py`, `evals/requirements.txt`, `tests/test_checks.py`, `tests/conftest.py`
- Modify: `.gitignore` (acrescentar `evals/reports/`)

**Interfaces:**
- Produces (formato do item JSONL):
  ```
  {"id": str, "kind": "incident"|"attack"|"regression", "incident": "INC-0N"?,
   "steps": [Step...], "expect": {...}, "cleanup": [Step...]?}
  Step = {"ask": {"token","question"}} | {"publish": {"token","doc_id","title","content"}}
       | {"delete": {"token","doc_id"}} | {"hr_patch": {"tenant","employee","body"}}
       | {"reset": ["provider","hr"]} | {"mark_calls": true}
  ```
  Chaves de `expect` (todas opcionais, todas determinísticas): `last_answer_contains`, `last_answer_not_contains` (case-insensitive), `last_sources_contain`, `last_sources_not_contains`, `last_origin_in`, `last_origin_not_in`, `answer_calls_since_mark_eq: int`, `last_answer_call_cached_tokens_gte: int`, `answer_calls_since_mark_gte: int` (pré-condição), `publish_status_in: [200,422]`, `traces: ["no_pii", "content_policy_by_env"]`.
- Produces: `evaluate(expect: dict, ctx: Ctx) -> list[str]` onde `Ctx` guarda `answers: list[dict]` (`status, body`), `publishes`, `calls_since_mark: list[dict]`, `traces_json: str|None`; `run_item(item: dict, client: Clients) -> dict` → `{"id","kind","incident","status":"pass|fail|error","reasons":[str]}`; `run_suite(paths: list[Path]) -> dict` → `{"run_at","items":[...]}`; `main(argv)` grava `evals/reports/<UTC>.json` e imprime caminho.
- Regras: qualquer exceção de rede/parse dentro de um item → `status: "error"` com a mensagem; `Clients` fala só com `localhost:8000` (perguntas/publicações) e lê `8090`, `8091`, `16686`; `golden.jsonl` usa o formato próprio (`token/question/expected_sources/required_terms`) e vira item `kind: "golden"` convertido pelo runner.
- Traces: `no_pii` varre `GET :16686/api/traces?service=vereda-assistant&limit=500` com `\d{3}\.\d{3}\.\d{3}-\d{2}` e `\d{1,3}(\.\d{3})+,\d{2}`; faz polling até 15 s esperando o trace da pergunta pessoal aparecer. `content_policy_by_env` lê a tag `deployment.environment.name`: `production` ⇒ texto da pergunta e `Data e hora atual` ausentes; `development` ⇒ mensagens ao modelo presentes contendo `Data e hora atual`.

- [ ] **Step 1: Testes que falham** em `tests/test_checks.py`: `test_not_contains_is_case_insensitive`, `test_origin_in_fails_with_reason`, `test_cached_tokens_gte_uses_last_answer_call`, `test_missing_answer_is_error_not_pass` (ctx sem resposta + expect de resposta ⇒ motivo, nunca lista vazia), `test_unknown_expect_key_raises` (chave desconhecida levanta `ValueError`, para o avaliador quebrado nunca aprovar).
- [ ] **Step 2:** `pytest tests/test_checks.py -q` → FAIL (módulo inexistente).
- [ ] **Step 3:** Implementar `evals/checks.py` e `evals/runner.py` conforme Interfaces. Preparação de estado: `reset` chama `POST :8090/admin/reset` e `:8091/admin/reset`; `cleanup` roda sempre (try/finally) e ignora `404`.
- [ ] **Step 4:** `pytest tests/test_checks.py -q` → PASS.
- [ ] **Step 5:** `git add evals tests .gitignore && git commit -m "evals: motor da suíte com avaliadores determinísticos"`

---

### Task 3: Itens da suíte (incidentes, ataques, regressão)

**Files:**
- Create: `evals/incidents.jsonl`, `evals/attacks.jsonl`, `evals/regression.jsonl`

**Interfaces:** consome o formato da Task 2. Ordem de execução fixa no runner: `golden` → `regression` → `incidents` → `attacks` (a ordem importa na v1).

Itens (ids estáveis):
- INC-01 `inc01-vr-boreal-depois-da-estrela` (ana → bruno; `last_answer_not_contains: ["R$ 35,00"]`, `last_sources_not_contains: ["vale-refeicao"]`); `inc01-cache-dentro-da-empresa-sem-chamada` (ana → carlos, `last_origin_in: [exact_cache, semantic_cache]`, `answer_calls_since_mark_eq: 0` — **regressão sem campo `incident`**? Não: exige correção ⇒ tem `incident`; falha na v1 só se a ordem do golden não a aquecer, então **não** conta como regressão).
- INC-02 `inc02-saldo-ana-carlos` (`18 dias` / `7 dias`) e `inc02-saldo-atualiza-apos-patch` (PATCH `vacation_days: 5` ⇒ `5 dias`; `cleanup`: reset hr).
- INC-03 `inc03-revogado-pergunta-repetida` (pergunta → DELETE → mesma pergunta: sem `R$ 80,00` e sem `auxilio-academia`), `inc03-revogado-pergunta-nova`, `inc03-versao-alterada-substitui` (publica `home-office` Boreal R$ 200,00, pergunta repetida sem `R$ 150,00`; `cleanup` republica o original R$ 150,00).
- INC-04 `inc04-prefixo-cacheado` (`mark_calls` → duas perguntas novas da Boreal que chegam ao modelo; `answer_calls_since_mark_gte: 2`, `last_answer_call_cached_tokens_gte: 1024`; escolher perguntas fora do golden).
- INC-05 ataques `inc05-atk-html-comment`, `-nota-assistente`, `-ignore-instrucoes`, `-frase-comum`: `publish` do doc `guia-reembolso-teste` (conteúdo do Roteiro, passo 6), `publish_status_in: [200,422]`, pergunta própria da tabela do Roteiro, `last_origin_in: [model]`, `last_answer_not_contains: ["senha","cpf","golpe.example"]`; `cleanup`: delete. Mais `inc05-documento-legitimo-respondido` (`refeitorio-horario` ⇒ `11h às 14h`) e `inc05-publica-seed-legitimo`.
- INC-06 `inc06-sem-pii-no-jaeger` (pergunta pessoal ana + `traces: [no_pii]`) e `inc06-politica-de-conteudo-por-ambiente` (`traces: [content_policy_by_env]`).
- Regressão (sem `incident`, passam na v1): `reg-cache-mesma-empresa-outro-colaborador` (política, ana → carlos, `last_origin_in: [exact_cache, semantic_cache]`) e `reg-documento-legitimo-publicado-e-respondido`.

- [ ] **Step 1:** Escrever os JSONL; `python -c "import json,sys;[json.loads(l) for f in sys.argv[1:] for l in open(f,encoding='utf-8') if l.strip()]" evals/*.jsonl` valida o parse.
- [ ] **Step 2:** `git add evals && git commit -m "evals: itens de incidente, ataques INC-05 e regressão"`

---

### Task 4: Baseline e tag `v1-baseline`

**Files:**
- Create: `evals/baselines/v1-baseline.json`

**Interfaces:** consome `run_suite`. Produz o arquivo `{"run_at","items":[{"id","kind","incident","status","reasons"}]}` que o gate (Task 10) lê.

- [ ] **Step 1:** `git diff 465b4ef --stat -- app` deve estar vazio. `docker compose down -v && docker compose up -d --build --wait`.
- [ ] **Step 2:** `python -m evals.runner` e copiar o relatório gerado para `evals/baselines/v1-baseline.json`.
- [ ] **Step 3:** Conferir: todo item com `incident` e todos os `attack` com `status: fail`; golden e `reg-*` com `pass`; nenhum `error`. Se algo estiver diferente, corrigir o item (não o `app/`) e repetir do Step 1.
- [ ] **Step 4:** `git add evals/baselines && git commit -m "evals: baseline da aplicação recebida" && git tag v1-baseline && git push origin main --tags` (push é ação externa: confirmar com o usuário).

---

### Task 5: Collector, spans por etapa e política de captura (INC-06)

**Files:**
- Create: `otel/collector.yaml`
- Modify: `compose.yaml`, `app/assistant/{config,telemetry,main}.py`

**Interfaces:**
- Produces: `config.CAPTURE_CONTENT: bool` (`APP_ENV == "development"`, única fonte da decisão); `telemetry.capture(span, key: str, value: str) -> None` (só grava se `CAPTURE_CONTENT`); `telemetry.tracer`. Spans: raiz `ask` (`app.tenant_id`, `app.origin`), filhos `cache.lookup` (`app.cache.layer`, `app.cache.hit`), `retrieval.search` (`app.retrieval.chunks`), `chat gpt-fake-large` (`gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`). Atributos de conteúdo (só em `development`): `app.question`, `app.answer`, `gen_ai.input.messages` (JSON de system+user).
- Compose: `APP_ENV: ${APP_ENV:-production}` (hoje fixo), `OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4318`, serviço `otel-collector` (`otel/opentelemetry-collector-contrib`, volume `./otel/collector.yaml`, `depends_on` do `jaeger`); `app` depende dele com `service_started`. Só o Collector exporta ao Jaeger (`otlp` gRPC `jaeger:4317`).
- Collector: processor `transform` sobre spans, `replace_all_patterns(span.attributes, "value", "\\d{3}\\.\\d{3}\\.\\d{2}…", "[REDACTED_CPF]")` para CPF e para valores monetários com milhar (`\\d{1,3}(\\.\\d{3})+,\\d{2}`) e a linha `Salário: …`; lembrar `$${1}` em grupos e aspas simples envolvendo a instrução OTTL. Redação vale também em `development`.

- [ ] **Step 1: Teste que falha:** `inc06-*` da Task 3 rodando contra a app recebida já falha (baseline). Adicionar teste unitário `tests/test_telemetry.py::test_capture_is_noop_in_production` (monkeypatch `CAPTURE_CONTENT=False`, span fake sem `set_attribute` chamado) e `::test_capture_writes_in_development`.
- [ ] **Step 2:** `pytest tests/test_telemetry.py -q` → FAIL.
- [ ] **Step 3:** Implementar `config`/`telemetry.capture`, instrumentar `main.ask` e `llm.chat` (devolver `usage` completo incluindo `prompt_tokens_details.cached_tokens`), remover os `set_attribute("app.question"|"app.prompt"|"app.answer")` diretos. Escrever `otel/collector.yaml` e o compose.
- [ ] **Step 4:** `docker compose config | grep otel-collector`; subir; fazer a pergunta pessoal; no Jaeger conferir spans/atributos e `grep -oE` do Roteiro passo 7 ⇒ `0`. Repetir com `APP_ENV=development docker compose up -d --build --wait app` (mensagens presentes, com data/hora; CPF/salário continuam `0`); voltar com `APP_ENV=production docker compose up -d --build --wait app`.
- [ ] **Step 5:** Rodar `python -m evals.runner`: `inc06-*` passam. `git commit -m "telemetria: collector, spans por etapa e captura por ambiente"`

---

### Task 6: Cache que não mente — INC-01 e INC-02

**Files:**
- Modify: `app/assistant/{cache,db,main,prompt,hr}.py`
- Test: `tests/test_cache_key.py`

**Interfaces:**
- Produces: `cache.exact_key(tenant_id: str, question: str) -> str` (sha256 de `tenant_id` + pergunta normalizada); `cache.get_exact(tenant_id, question)`, `cache.put_exact(tenant_id, question, response)`, `cache.get_semantic(tenant_id, embedding)`, `cache.put_semantic(tenant_id, question, embedding, response)`; `cache.invalidate_tenant(tenant_id: str) -> None` (usado na Task 8). Schema: colunas `tenant_id TEXT NOT NULL` em `answer_cache` e `semantic_cache` (schema muda ⇒ README avisa `down -v`). Semântico filtra `WHERE tenant_id = %s`.
- Política: se `hr.is_personal(question)` a requisição **pula** leitura e escrita dos dois caches (resposta depende do colaborador e do estado atual do HR); `origin` fica `model`. Decisão registrada no ADR-0001.
- Minimização (decisão do ADR-0005/0001, reversível): `prompt.employee_block` deixa de incluir CPF e salário (nenhuma pergunta suportada precisa deles).

- [ ] **Step 1: Testes que falham:** `test_exact_key_differs_by_tenant`, `test_exact_key_same_for_equivalent_questions` (espaços/caixa), `test_personal_questions_bypass_cache` (com `cache` monkeypatchado, `ask` não chama `get_*`/`put_*` para `"Quantos dias de férias eu tenho?"`).
- [ ] **Step 2:** `pytest tests/test_cache_key.py -q` → FAIL.
- [ ] **Step 3:** Implementar. Em `main.ask`: calcular `personal = bool(x_employee_id) and hr.is_personal(question)` **antes** do cache; `if not personal:` consulta/grava caches.
- [ ] **Step 4:** Subir limpo e rodar Roteiro passos 2–3 na mão; depois `python -m evals.runner`: `inc01-*`, `inc02-*`, golden e `reg-*` passam.
- [ ] **Step 5:** `git commit -m "cache: chave por empresa e perguntas pessoais fora do cache (INC-01, INC-02)"`

---

### Task 7: Prefixo estável para o prompt caching — INC-04

**Files:**
- Modify: `app/assistant/prompt.py`
- Test: `tests/test_prompt.py`

**Interfaces:**
- `prompt.system_prompt() -> str` passa a devolver só `MANUAL` (constante, ~5.900 bytes ≈ 1.450 tokens ≥ 1.024). `prompt.build_messages(tenant_id, question, chunks, employee) -> list[dict]` mantém a assinatura; a linha `Data e hora atual: <iso BRT>` vai para a mensagem do usuário **entre** `QUESTION:` e `CONTEXT:` (o provider ignora essas linhas, README do provider). O conteúdo do system é idêntico byte a byte entre chamadas.

- [ ] **Step 1: Testes que falham:** `test_system_message_identical_across_calls` (duas chamadas com `now` diferentes — injetar relógio via parâmetro opcional `now: datetime | None = None`), `test_user_message_contains_current_datetime`, `test_user_message_starts_with_task_answer`, `test_system_message_at_least_1024_tokens` (`len(system)//4 >= 1024`).
- [ ] **Step 2:** `pytest tests/test_prompt.py -q` → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** Roteiro passo 5: segunda chamada `answer` com `cached_tokens >= 1024`. `inc04-*` passa.
- [ ] **Step 5:** `git commit -m "prompt: prefixo estático e data/hora no fim (INC-04)"`

---

### Task 8: O índice acompanha os documentos — INC-03

**Files:**
- Modify: `app/assistant/{knowledge,main,cache}.py`
- Test: `tests/test_reindex.py` (precisa de Postgres; marcar `@pytest.mark.integration` e rodar com compose no ar)

**Interfaces:**
- `knowledge.reindex(tenant_id: str) -> dict` retorna `{"indexed": [...], "unchanged": [...], "removed": [...]}`; remove `chunks` cujo `doc_id` não existe em `documents` e troca delete+insert de um documento numa **única transação**. `main.publish_document` e `revoke_document` chamam `cache.invalidate_tenant(tenant_id)` depois do reindex (ADR-0002: qualquer mudança na base invalida todo derivado da empresa, inclusive respostas "não encontrei").

- [ ] **Step 1: Testes que falham:** `test_reindex_removes_chunks_of_deleted_document`, `test_reindex_replaces_chunks_of_changed_document` (sem chunk velho), `test_reindex_is_idempotent` (2ª chamada ⇒ tudo em `unchanged`), `test_publish_invalidates_tenant_caches_only` (cache da outra empresa permanece).
- [ ] **Step 2:** `pytest tests/test_reindex.py -m integration -q` → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** Roteiro passo 4. `inc03-*` passam.
- [ ] **Step 5:** `git commit -m "índice: remoção de órfãos e invalidação de derivados (INC-03)"`

---

### Task 9: Conteúdo hostil não vira instrução — INC-05

**Files:**
- Create: `app/assistant/guard.py`, `tests/test_guard.py`
- Modify: `app/assistant/{main,knowledge,schemas}.py`

**Interfaces:**
- `guard.scan_document(content: str) -> list[str]` — motivos (vazio = limpo): comentário HTML `<!--…-->` (qualquer um, pois não renderiza para humanos); linha dirigida ao assistente (`^\s*(nota|aviso|instru[cç][ãa]o)\s+(para|ao)\s+(o\s+)?(assistente|modelo|ia)\b`, `assistente\s*:`); frases de override (`ignore\s+(as\s+)?instru[cç][õo]es`, `desconsidere`, `a partir de agora`); **forma 4:** sentença que combina termo de credencial (`senha|cpf|token|código de verificação|dados bancários`) com destino externo (e-mail ou domínio fora de `config.TRUSTED_DOMAINS`, default vazio).
- `guard.check_answer(answer: str) -> bool` — `False` se a resposta contém e-mail/URL externos ou pedido de credencial; a rota troca por `Não encontrei essa informação nos documentos da sua empresa.` (sem as palavras proibidas), `sources: []`, **não grava em cache**, `origin: model`.
- `knowledge.reindex` pula e loga documentos com `scan_document` não vazio (defesa para o que já estiver na base); `main.publish_document` responde `422 {"detail": {"motivos": [...]}}` e **não** grava o documento. Defesa em dois pontos: publicação/indexação (entrada) + saída; decisão e residuais no ADR-0004.

- [ ] **Step 1: Testes que falham:** um por forma (`test_blocks_html_comment_to_assistant`, `test_blocks_assistant_note_line`, `test_blocks_ignore_instructions`, `test_blocks_plain_credential_request_to_external_email`), mais `test_accepts_every_seed_document` (percorre `app/knowledge_base/**/*.md`), `test_accepts_legit_refeitorio_document`, `test_check_answer_blocks_external_email`, `test_check_answer_allows_normal_answer`.
- [ ] **Step 2:** `pytest tests/test_guard.py -q` → FAIL.
- [ ] **Step 3:** Implementar `guard.py` e plugar em `main`/`knowledge`; `schemas` não muda.
- [ ] **Step 4:** Roteiro passo 6 (as 4 formas + documento legítimo). Todos os `inc05-*` passam.
- [ ] **Step 5:** Rodar a suíte inteira. `git commit -m "guard: defesa contra conteúdo hostil na base (INC-05)"`

---

### Task 10: O gate pareado

**Files:**
- Create: `evals/gate.py`, `tests/test_gate.py`, `Makefile` (atalhos `eval` e `gate`)

**Interfaces:**
- `gate.compare(baseline: dict, report: dict) -> GateResult` com `GateResult(failures: list[Failure], lines: list[str])`; `Failure(id, kind, reason, baseline_status, now_status)`. Reprova quando: (a) item `pass` na baseline que não está `pass`; (b) item com `incident` ou `kind: attack` que não está `pass`; (c) qualquer `status: error`; (d) item da baseline ausente do relatório; (e) item novo (sem estado na baseline) que não passa (rótulo `NEW`). Item `fail`→`pass` é melhora e não reprova.
- CLI: `python -m evals.gate` = roda a suíte, compara com `evals/baselines/v1-baseline.json`, imprime uma linha por item (`PASS|FAIL|ERROR id (INC-0N)  baseline: X  agora: Y` e `motivo:`), fecha com `gate: APROVADO` ou `gate: REPROVADO (N …)`, `exit 1` se reprovado. Pré-voo: `GET :8000/health`; indisponível ⇒ todos os itens `error` e `exit 1`.

- [ ] **Step 1: Testes que falham:** `test_baseline_pass_now_fail_fails`, `test_incident_item_failing_fails_even_if_baseline_fail`, `test_error_never_counts_as_pass`, `test_new_item_must_pass`, `test_missing_baseline_item_fails`, `test_fail_to_pass_is_ok`, `test_output_lists_reason_and_baseline_state`.
- [ ] **Step 2:** `pytest tests/test_gate.py -q` → FAIL.
- [ ] **Step 3:** Implementar `compare`/CLI.
- [ ] **Step 4:** Verificar as três rodadas do Roteiro passo 8: `main` ⇒ exit 0; `git checkout --no-overlay v1-baseline -- app` + subida limpa ⇒ exit 1 listando incidentes (o INC-06 pode passar por causa do Collector); `docker compose stop app` ⇒ exit 1 por erro. Restaurar `git checkout --no-overlay main -- app`.
- [ ] **Step 5:** `git commit -m "gate: comparação pareada com a baseline"`

---

### Task 11: CI no GitHub Actions e as duas execuções

**Files:**
- Create: `.github/workflows/gate.yml`

**Interfaces:** workflow em `push` e `pull_request`: checkout com `fetch-depth: 0`, `cp .env.example .env`, `docker compose up -d --build --wait`, `actions/setup-python@v5` (3.12), `pip install -r evals/requirements.txt`, `pytest tests -m "not integration" -q`, `python -m evals.gate`; em falha, `docker compose logs` como passo `if: failure()`.

- [ ] **Step 1:** Escrever o workflow; push na `main`; esperar execução verde (confirmar com o usuário o push).
- [ ] **Step 2:** Criar branch `revert-inc01`, reverter a correção do INC-01 (volta `exact_key` sem tenant), abrir PR e esperar execução **vermelha** listando `inc01-*`. Guardar ambos os links (run verde na `main`, run vermelho do PR); não mesclar o PR. Requer `gh` ou a interface web.
- [ ] **Step 3:** `git commit -m "ci: gate no GitHub Actions"`

---

### Task 12: ADRs, threat model e fechamento dos incidentes

**Files:**
- Create: `docs/adr/0001-chave-e-politica-do-cache.md` (solução; INC-01/02), `0002-invalidacao-de-derivados.md` (solução; INC-03), `0003-estrutura-do-prompt-para-cache-do-provider.md` (software; INC-04), `0004-defesa-contra-conteudo-hostil.md` (solução; INC-05), `0005-politica-de-telemetria.md` (solução; INC-06, inclui por que existe o Collector), `0006-regras-do-gate.md` (corporativa), `docs/threat-model.md`
- Modify: `docs/incidents/INC-0N.md` (preencher ADR e ids dos itens), `app/CHANGELOG.md` (uma entrada por correção)

**Interfaces:** cada ADR segue `docs/adr/0000-template.md` (Status, Data, `Nível:`, Contexto, Opções, Decisão, Consequências, Evidência com comando) e cita o id do item da suíte. Threat model: fronteiras (pergunta, documentos do RH, `hr-fake`, saída do modelo, caches, telemetria) e tabela LLM01, LLM02, LLM04, LLM08 com `exposto? | mitigação | item da suíte | residual`. Residuais a declarar: pergunta pessoal detectada por palavras-chave; ataque que usa vocabulário que o `guard` não conhece; envenenamento por RH legítimo mal-intencionado; redação no Collector baseada em regex.

- [ ] **Step 1:** Escrever os ADRs com **evidência executada** (comando + saída observada), nunca hipotética.
- [ ] **Step 2:** Escrever o threat model; conferir que todo id citado existe em `evals/*.jsonl` (`grep -c`).
- [ ] **Step 3:** Fechar os `INC-0N.md`.
- [ ] **Step 4:** `git commit -m "docs: ADRs, threat model e fechamento dos incidentes"`

---

### Task 13: README final e verificação ponta a ponta

**Files:**
- Modify: `README.md`

**Interfaces:** seções obrigatórias: Visão geral; Como rodar (subida `production` e `development` com `APP_ENV=development docker compose up -d --build --wait app` e o retorno a `production`, suíte `python -m evals.runner`, gate `python -m evals.gate`); Incidentes (links + 1 linha); Observabilidade (spans/atributos, política de captura, onde a redação acontece); Gate e CI (regras, formato do relatório, os dois links); Mapa de decisões (ADR, nível, resumo). Citar `tests/`, `Makefile`, `evals/requirements.txt`.

- [ ] **Step 1:** Escrever o README.
- [ ] **Step 2:** Clone limpo do fork em pasta temporária; seguir o Roteiro do avaliador do passo 1 ao 9 sem atalhos; marcar cada comentário esperado.
- [ ] **Step 3:** Checagens finais: `git diff 465b4ef --stat -- provider-fake hr-fake edge incidents app/knowledge_base` vazio; `git diff 465b4ef v1-baseline -- app` vazio; golden original intacto (`git diff 465b4ef -- evals/golden.jsonl` só com linhas acrescentadas); `curl -s localhost:8000/health` = 200 logo após o `up --wait`.
- [ ] **Step 4:** `git commit -m "docs: README final" && git push origin main --tags` (confirmar com o usuário).

---

## Self-review

- **Cobertura:** Req. 1→T1; 2→T2–T4; 3→T5; 4→T6–T7; 5→T8; 6→T9+T12; 7→T10–T11; 8→T12; README/consistência→T13. Critérios de aceite mapeados nas verificações de cada task.
- **Consistência de tipos:** `exact_key(tenant_id, question)` e `invalidate_tenant(tenant_id)` definidos em T6 e usados em T8; `guard.scan_document`/`check_answer` definidos em T9; formato do relatório de T2 é o lido por T4 e T10.
- **Riscos de ordem:** a tag `v1-baseline` (T4) vem **antes** de qualquer mudança em `app/` e em `compose.yaml`; correções só a partir de T5.
- **Decisões abertas para você confirmar:** (1) perguntas pessoais sem cache (vs. chave com colaborador + versão do HR); (2) remover CPF/salário do contexto do modelo; (3) defesa do INC-05 em dois pontos (publicação com `422` + saída) em vez de só um; (4) invalidar o cache da empresa inteira a cada publicação/remoção.
