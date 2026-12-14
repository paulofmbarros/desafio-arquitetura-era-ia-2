import httpx
import pytest

from evals import runner


def clients_with(status: int) -> runner.Clients:
    cl = runner.Clients()
    cl.http = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(status, json={"detail": "x"})))
    return cl


@pytest.mark.parametrize("status", [500, 502, 503])
def test_ask_raises_when_service_is_down(status):
    with pytest.raises(RuntimeError):
        clients_with(status).ask("tok-ana", "q")


def test_run_item_reports_error_not_pass_when_service_is_down(monkeypatch):
    cl = clients_with(502)
    monkeypatch.setattr(cl, "calls", lambda: [])
    item = {"id": "x", "kind": "regression", "steps": [{"ask": {"token": "tok-ana", "question": "q"}}], "expect": {}}
    assert runner.run_item(item, cl)["status"] == "error"


def test_run_item_connection_error_is_error(monkeypatch):
    cl = runner.Clients()
    def boom(*a, **k):
        raise httpx.ConnectError("recusada")
    monkeypatch.setattr(cl, "calls", boom)
    assert runner.run_item({"id": "x", "kind": "regression", "steps": [], "expect": {}}, cl)["status"] == "error"


def test_probe_payload_has_requested_attributes_and_service():
    payload = runner.build_probe_payload({"probe.cpf": "418.273.905-61"})
    span = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    assert {"key": "probe.cpf", "value": {"stringValue": "418.273.905-61"}} in span["attributes"]
    res = {a["key"]: a["value"]["stringValue"] for a in payload["resourceSpans"][0]["resource"]["attributes"]}
    assert res["service.name"] == "vereda-assistant"
    assert len(span["traceId"]) == 32 and len(span["spanId"]) == 16


def test_delete_step_raises_on_5xx():
    with pytest.raises(RuntimeError):
        clients_with(503).delete("tok-rh-boreal", "x")
