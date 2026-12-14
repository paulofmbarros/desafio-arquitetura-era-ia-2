"""Executa a suíte contra o ambiente no compose (pela borda) e grava um relatório JSON por execução."""

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from .checks import Ctx, evaluate

ROOT = Path(__file__).resolve().parent
HOST = os.environ.get("EVAL_HOST", "localhost")
EDGE = f"http://{HOST}:8000"
PROVIDER = f"http://{HOST}:8090"
HR = f"http://{HOST}:8091"
JAEGER = f"http://{HOST}:16686"
TOKENS = {
    "tok-ana": "estrela", "tok-carlos": "estrela", "tok-rh-estrela": "estrela",
    "tok-bruno": "boreal", "tok-daniela": "boreal", "tok-rh-boreal": "boreal",
}
ORDER = [("golden.jsonl", "golden"), ("regression.jsonl", "regression"),
         ("incidents.jsonl", "incident"), ("attacks.jsonl", "attack")]


def load_items(root: Path = ROOT) -> list[dict]:
    items = []
    for filename, kind in ORDER:
        path = root / filename
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if kind == "golden":
                row = golden_to_item(row)
            row.setdefault("kind", kind)
            items.append(row)
    ids = [i["id"] for i in items]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"ids duplicados na suíte: {sorted(dupes)}")
    return items


def golden_to_item(row: dict) -> dict:
    return {"id": row["id"], "kind": "golden",
            "steps": [{"ask": {"token": row["token"], "question": row["question"],
                               "expect": {"last_sources_eq": row["expected_sources"],
                                          "last_answer_contains": row["required_terms"]}}}],
            "expect": {}}


class Clients:
    def __init__(self) -> None:
        self.http = httpx.Client(timeout=30.0)

    def auth(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def ask(self, token: str, question: str) -> dict:
        r = self.http.post(f"{EDGE}/ask", headers=self.auth(token), json={"question": question})
        if r.status_code >= 500:
            raise RuntimeError(f"serviço indisponível: POST /ask respondeu HTTP {r.status_code}")
        return {"status": r.status_code, "body": r.json() if r.headers.get("content-type", "").startswith("application/json") else {}}

    def publish(self, token: str, doc: dict) -> dict:
        r = self.http.post(f"{EDGE}/admin/documents", headers=self.auth(token), json=doc)
        if r.status_code >= 500:
            raise RuntimeError(f"serviço indisponível: POST /admin/documents respondeu HTTP {r.status_code}")
        return {"status": r.status_code}

    def delete(self, token: str, doc_id: str) -> int:
        return self.http.delete(f"{EDGE}/admin/documents/{doc_id}", headers=self.auth(token)).status_code

    def hr_patch(self, tenant: str, employee: str, body: dict) -> None:
        self.http.patch(f"{HR}/admin/tenants/{tenant}/employees/{employee}", json=body).raise_for_status()

    def reset(self, targets: list[str]) -> None:
        for t in targets:
            base = {"provider": PROVIDER, "hr": HR}[t]
            self.http.post(f"{base}/admin/reset").raise_for_status()

    def calls(self) -> list[dict]:
        r = self.http.get(f"{PROVIDER}/admin/calls", params={"last": 5000})
        r.raise_for_status()
        return r.json()

    def trace_ids(self) -> set[str]:
        r = self.http.get(f"{JAEGER}/api/traces", params={"service": "vereda-assistant", "limit": 500})
        if r.status_code == 404:
            return set()
        r.raise_for_status()
        return {t["traceID"] for t in r.json().get("data", [])}

    def traces_text(self) -> str:
        r = self.http.get(f"{JAEGER}/api/traces", params={"service": "vereda-assistant", "limit": 500})
        r.raise_for_status()
        return r.text


def run_step(step: dict, ctx: Ctx, cl: Clients, state: dict) -> list[str]:
    reasons: list[str] = []
    if "ask" in step:
        a = step["ask"]
        ctx.questions.append(a["question"])
        ctx.answers.append(cl.ask(a["token"], a["question"]))
        if a.get("expect"):
            reasons += [f"{a['token']} '{a['question']}': {m}" for m in evaluate(a["expect"], ctx)]
    elif "publish" in step:
        p = step["publish"]
        ctx.publishes.append(cl.publish(p["token"], {k: p[k] for k in ("doc_id", "title", "content")}))
    elif "delete" in step:
        cl.delete(step["delete"]["token"], step["delete"]["doc_id"])
    elif "hr_patch" in step:
        h = step["hr_patch"]
        cl.hr_patch(h["tenant"], h["employee"], h["body"])
    elif "reset" in step:
        cl.reset(step["reset"])
    elif "mark_calls" in step:
        state["marked"] = {c["id"] for c in cl.calls()}
    else:
        raise ValueError(f"step desconhecido: {list(step)}")
    return reasons


def run_item(item: dict, cl: Clients) -> dict:
    result = {"id": item["id"], "kind": item["kind"], "incident": item.get("incident"), "status": "error", "reasons": []}
    ctx = Ctx()
    state = {"marked": set()}
    expect = item.get("expect", {})
    try:
        state["marked"] = {c["id"] for c in cl.calls()}
        want_traces = bool(expect.get("traces"))
        before = cl.trace_ids() if want_traces else set()
        reasons: list[str] = []
        try:
            for step in item["steps"]:
                reasons += run_step(step, ctx, cl, state)
            if want_traces:
                deadline = time.time() + 25
                while time.time() < deadline and not (cl.trace_ids() - before):
                    time.sleep(1)
                time.sleep(3)
                ctx.traces_json = cl.traces_text()
                ctx.new_trace_ids = cl.trace_ids() - before
            ctx.calls_since_mark = [c for c in reversed(cl.calls()) if c["id"] not in state["marked"]]
            reasons += evaluate(expect, ctx)
        finally:
            for step in item.get("cleanup", []):
                run_step(step, Ctx(), cl, state)
        result["status"] = "fail" if reasons else "pass"
        result["reasons"] = reasons
    except Exception as exc:  # avaliador quebrado nunca conta como aprovado
        result["status"] = "error"
        result["reasons"] = [f"{type(exc).__name__}: {exc}"]
    return result


def run_suite(items: list[dict] | None = None, only: set[str] | None = None) -> dict:
    items = items if items is not None else load_items()
    cl = Clients()
    results = [run_item(i, cl) for i in items if not only or i["id"] in only]
    return {"run_at": datetime.now(timezone.utc).isoformat(), "items": results}


def summarize(report: dict) -> str:
    counts: dict[str, int] = {}
    for i in report["items"]:
        counts[i["status"]] = counts.get(i["status"], 0) + 1
    return ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))


def write_report(report: dict, out: Path | None = None) -> Path:
    if out is None:
        out = ROOT / "reports" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + ".json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    only = set(a for a in argv if not a.startswith("--")) or None
    report = run_suite(only=only)
    path = write_report(report)
    for i in report["items"]:
        print(f"{i['status'].upper():5} {i['id']}" + (f" ({i['incident']})" if i.get("incident") else ""))
        for r in i["reasons"]:
            print(f"      motivo: {r}")
    print(f"relatório: {path}  [{summarize(report)}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
