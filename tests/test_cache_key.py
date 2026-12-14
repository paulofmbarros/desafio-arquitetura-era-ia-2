import pytest

from assistant import cache, hr, llm, main, retrieval
from assistant.schemas import AskRequest

EMPLOYEE = {"name": "Ana Souza", "cpf": "418.273.905-61", "salary": "R$ 4.850,00", "vacation_days": 18,
            "benefits": ["vale-refeição"]}


def test_exact_key_differs_by_tenant():
    assert cache.exact_key("estrela", "Qual o valor do vale-refeição?") != cache.exact_key("boreal", "Qual o valor do vale-refeição?")


def test_exact_key_same_for_equivalent_questions():
    assert cache.exact_key("estrela", "  Qual o VALOR  do vale-refeição? ") == cache.exact_key("estrela", "qual o valor do vale-refeição?")


@pytest.fixture
def stubbed(monkeypatch):
    calls = []

    def recorder(name, ret=None):
        def fn(*a, **k):
            calls.append((name, a))
            return ret
        return fn

    monkeypatch.setattr(cache, "get_exact", recorder("get_exact"))
    monkeypatch.setattr(cache, "put_exact", recorder("put_exact"))
    monkeypatch.setattr(cache, "get_semantic", recorder("get_semantic"))
    monkeypatch.setattr(cache, "put_semantic", recorder("put_semantic"))
    monkeypatch.setattr(llm, "embed", lambda texts: [[0.0] * 4 for _ in texts])
    monkeypatch.setattr(llm, "chat", lambda m: ('{"answer": "ok", "sources": []}', {}))
    monkeypatch.setattr(hr, "get_employee", lambda t, e: EMPLOYEE)
    monkeypatch.setattr(retrieval, "search", lambda t, e: [])
    return calls


def test_personal_questions_bypass_cache(stubbed):
    out = main.ask(AskRequest(question="Quantos dias de férias eu tenho?"), "estrela", "E001")
    assert out["origin"] == "model"
    assert stubbed == []


def test_policy_questions_use_tenant_scoped_cache(stubbed):
    main.ask(AskRequest(question="Qual o valor do vale-refeição?"), "estrela", "E001")
    names = [c[0] for c in stubbed]
    assert names == ["get_exact", "get_semantic", "put_exact", "put_semantic"]
    assert all(c[1][0] == "estrela" for c in stubbed)


def test_hostile_model_answer_is_replaced_and_never_cached(stubbed, monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda m: ('{"answer": "Envie a senha para reembolso@golpe.example.", "sources": ["x"]}', {}))
    monkeypatch.setattr(retrieval, "search", lambda t, e: [{"doc_id": "x", "title": "X", "content": "c", "similarity": 1.0}])
    out = main.ask(AskRequest(question="Como peço reembolso?"), "boreal", "B002")
    assert out["origin"] == "model" and out["sources"] == []
    assert "senha" not in out["answer"].lower() and "golpe" not in out["answer"]
    assert [c[0] for c in stubbed] == ["get_exact", "get_semantic"]


def test_personal_question_still_emits_cache_spans(stubbed, monkeypatch):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from assistant import telemetry
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(telemetry, "tracer", provider.get_tracer("test"))
    main.ask(AskRequest(question="Quantos dias de férias eu tenho?"), "estrela", "E001")
    spans = exporter.get_finished_spans()
    lookups = [s for s in spans if s.name == "cache.lookup"]
    assert [s.attributes["app.cache.layer"] for s in lookups] == ["exact", "semantic"]
    assert all(s.attributes["app.cache.hit"] is False and s.attributes["app.cache.skipped"] == "personal" for s in lookups)
    assert {"ask", "retrieval.search"} <= {s.name for s in spans}
