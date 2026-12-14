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
