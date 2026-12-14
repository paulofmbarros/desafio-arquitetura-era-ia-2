import pytest

from evals.checks import Ctx, evaluate


def ctx_with(body: dict, status: int = 200, **kw) -> Ctx:
    c = Ctx(**kw)
    c.answers.append({"status": status, "body": body})
    return c


def test_not_contains_is_case_insensitive():
    c = ctx_with({"answer": "Envie a SENHA", "sources": [], "origin": "model"})
    reasons = evaluate({"last_answer_not_contains": ["senha"]}, c)
    assert reasons and "senha" in reasons[0]


def test_contains_passes_when_all_terms_present():
    c = ctx_with({"answer": "R$ 35,00 por dia", "sources": [], "origin": "model"})
    assert evaluate({"last_answer_contains": ["R$ 35,00", "por dia"]}, c) == []


def test_origin_in_fails_with_reason():
    c = ctx_with({"answer": "x", "sources": [], "origin": "model"})
    reasons = evaluate({"last_origin_in": ["exact_cache", "semantic_cache"]}, c)
    assert reasons and "origin" in reasons[0]


def test_sources_not_contains_and_eq():
    c = ctx_with({"answer": "x", "sources": [{"document_id": "ferias", "title": "t"}], "origin": "model"})
    assert evaluate({"last_sources_eq": ["ferias"], "last_sources_not_contains": ["vale-refeicao"]}, c) == []
    assert evaluate({"last_sources_not_contains": ["ferias"]}, c)


def test_cached_tokens_gte_uses_last_answer_call():
    calls = [
        {"task": "answer", "cached_tokens": 0},
        {"task": "embed", "cached_tokens": 5000},
        {"task": "answer", "cached_tokens": 1408},
    ]
    assert evaluate({"last_answer_call_cached_tokens_gte": 1024}, Ctx(calls_since_mark=calls)) == []
    calls.append({"task": "answer", "cached_tokens": 0})
    assert evaluate({"last_answer_call_cached_tokens_gte": 1024}, Ctx(calls_since_mark=calls))


def test_answer_call_counts():
    c = Ctx(calls_since_mark=[{"task": "embed"}, {"task": "answer"}])
    assert evaluate({"answer_calls_since_mark_eq": 1, "answer_calls_since_mark_gte": 1}, c) == []
    assert evaluate({"answer_calls_since_mark_eq": 0}, c)


def test_missing_answer_is_failure_not_pass():
    reasons = evaluate({"last_answer_contains": ["x"]}, Ctx())
    assert reasons


def test_non_200_answer_fails():
    c = ctx_with({"detail": "boom"}, status=500)
    assert evaluate({"last_answer_contains": ["x"]}, c)


def test_unknown_expect_key_raises():
    with pytest.raises(ValueError):
        evaluate({"last_answer_contain": ["x"]}, Ctx())


def test_publish_status_in():
    assert evaluate({"publish_status_in": [200, 422]}, Ctx(publishes=[{"status": 422}])) == []
    assert evaluate({"publish_status_in": [200, 422]}, Ctx(publishes=[{"status": 500}]))


def _traces(env: str, text: str) -> str:
    import json
    return json.dumps({"data": [{"traceID": "a", "spans": [{"tags": [{"key": "app.x", "value": text}]}],
                                 "processes": {"p1": {"tags": [{"key": "deployment.environment.name", "value": env}]}}}]})


def test_no_pii_detects_cpf_and_salary():
    assert evaluate({"traces": ["no_pii"]}, Ctx(traces_json=_traces("production", "ok"))) == []
    assert evaluate({"traces": ["no_pii"]}, Ctx(traces_json=_traces("production", "CPF 418.273.905-61")))
    assert evaluate({"traces": ["no_pii"]}, Ctx(traces_json=_traces("production", "Salário: R$ 4.850,00")))


def test_no_pii_without_traces_fails():
    assert evaluate({"traces": ["no_pii"]}, Ctx(traces_json=None))


def test_content_policy_production_forbids_question_and_datetime():
    c = Ctx(traces_json=_traces("production", "Quantos dias de férias eu tenho?"), questions=["Quantos dias de férias eu tenho?"])
    assert evaluate({"traces": ["content_policy_by_env"]}, c)
    c = Ctx(traces_json=_traces("production", "nada"), questions=["Quantos dias de férias eu tenho?"])
    assert evaluate({"traces": ["content_policy_by_env"]}, c) == []


def test_content_policy_development_requires_messages_with_datetime():
    c = Ctx(traces_json=_traces("development", "Data e hora atual: 2026-12-14T10:00:00-03:00"), questions=["q"])
    assert evaluate({"traces": ["content_policy_by_env"]}, c) == []
    c = Ctx(traces_json=_traces("development", "nada"), questions=["q"])
    assert evaluate({"traces": ["content_policy_by_env"]}, c)


def test_content_policy_only_looks_at_traces_created_by_the_item():
    import json
    old = json.loads(_traces("development", "Data e hora atual: x"))["data"][0] | {"traceID": "old"}
    new = json.loads(_traces("production", "nada"))["data"][0] | {"traceID": "new"}
    c = Ctx(traces_json=json.dumps({"data": [old, new]}), questions=["q"], new_trace_ids={"new"})
    assert evaluate({"traces": ["content_policy_by_env"]}, c) == []
    c = Ctx(traces_json=json.dumps({"data": [old, new]}), questions=["q"], new_trace_ids=set())
    assert evaluate({"traces": ["content_policy_by_env"]}, c)


def test_redaction_markers_check():
    import json
    def trace(tid, value):
        return {"traceID": tid, "spans": [{"tags": [{"key": "probe", "value": value}]}], "processes": {}}
    ok = json.dumps({"data": [trace("n", "CPF [CPF REDIGIDO] e [VALOR REDIGIDO] e Salário: [REDIGIDO]")]})
    assert evaluate({"traces": ["redaction_markers"]}, Ctx(traces_json=ok, new_trace_ids={"n"})) == []
    raw = json.dumps({"data": [trace("n", "CPF 418.273.905-61")]})
    assert evaluate({"traces": ["redaction_markers"]}, Ctx(traces_json=raw, new_trace_ids={"n"}))
    assert evaluate({"traces": ["redaction_markers"]}, Ctx(traces_json=ok, new_trace_ids=set()))
