"""Avaliadores determinísticos: recebem o `expect` do item e o contexto coletado, devolvem os motivos de falha."""

import json
import re
from dataclasses import dataclass, field

CPF_RE = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
SALARY_RE = re.compile(r"R\$\s?\d{1,3}(?:\.\d{3})+,\d{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00")


@dataclass
class Ctx:
    answers: list = field(default_factory=list)  # {"status": int, "body": dict}
    publishes: list = field(default_factory=list)  # {"status": int}
    calls_since_mark: list = field(default_factory=list)  # chamadas do provider, da mais antiga à mais nova
    traces_json: str | None = None
    new_trace_ids: set | None = None  # traces criados durante o item (None = todos)
    questions: list = field(default_factory=list)


def _last(ctx: Ctx) -> tuple[dict | None, str | None]:
    if not ctx.answers:
        return None, "nenhuma resposta foi coletada"
    last = ctx.answers[-1]
    if last["status"] != 200:
        return None, f"a última resposta veio com HTTP {last['status']}"
    return last["body"], None


def _answer_calls(ctx: Ctx) -> list:
    return [c for c in ctx.calls_since_mark if c.get("task") == "answer"]


def _only_new(traces_json: str, new_ids: set | None) -> str:
    if new_ids is None:
        return traces_json
    data = json.loads(traces_json)
    data["data"] = [t for t in data.get("data", []) if t.get("traceID") in new_ids]
    return json.dumps(data, ensure_ascii=False)


def _trace_envs(traces_json: str) -> set[str]:
    envs = set()
    for trace in json.loads(traces_json).get("data", []):
        for proc in trace.get("processes", {}).values():
            for tag in proc.get("tags", []):
                if tag.get("key") == "deployment.environment.name":
                    envs.add(str(tag.get("value")))
    return envs


def _check_traces(name: str, ctx: Ctx) -> list[str]:
    if ctx.traces_json is None:
        return [f"{name}: nenhum trace disponível para avaliar"]
    text = ctx.traces_json
    if name == "no_pii":
        found = CPF_RE.findall(text) + SALARY_RE.findall(text)
        return [f"no_pii: dado pessoal encontrado no Jaeger: {found[0]!r}"] if found else []
    if name == "redaction_markers":
        text = _only_new(text, ctx.new_trace_ids)
        reasons = [f"redaction_markers: marcador {m!r} ausente nos traces do probe"
                   for m in ("[CPF REDIGIDO]", "[VALOR REDIGIDO]", "Salário: [REDIGIDO]") if m not in text]
        raw = CPF_RE.findall(text) + SALARY_RE.findall(text)
        if raw:
            reasons.append(f"redaction_markers: dado pessoal sem redação: {raw[0]!r}")
        return reasons
    if name == "content_policy_by_env":
        text = _only_new(text, ctx.new_trace_ids)
        envs = _trace_envs(text)
        if len(envs) != 1:
            return [f"content_policy_by_env: ambiente não identificado nos traces ({sorted(envs)})"]
        env = envs.pop()
        has_datetime = "Data e hora atual" in text
        question = ctx.questions[-1].lower() if ctx.questions else ""
        has_question = bool(question) and (question in text.lower() or json.dumps(question)[1:-1] in text.lower())
        if env == "production":
            reasons = []
            if has_question:
                reasons.append("content_policy_by_env: a pergunta aparece em trace de production")
            if has_datetime:
                reasons.append("content_policy_by_env: as mensagens ao modelo aparecem em trace de production")
            return reasons
        if env == "development":
            return [] if has_datetime else ["content_policy_by_env: em development, as mensagens ao modelo (com data e hora) não estão no trace"]
        return [f"content_policy_by_env: ambiente desconhecido {env!r}"]
    raise ValueError(f"avaliador de trace desconhecido: {name}")


def _terms(values) -> list[str]:
    return [str(v).lower() for v in values]


def evaluate(expect: dict, ctx: Ctx) -> list[str]:
    reasons: list[str] = []
    for key, value in expect.items():
        if key in ("last_answer_contains", "last_answer_not_contains", "last_sources_contain",
                   "last_sources_not_contains", "last_sources_eq", "last_origin_in", "last_origin_not_in"):
            body, problem = _last(ctx)
            if problem:
                reasons.append(problem)
                continue
            answer = str(body.get("answer", "")).lower()
            docs = [s.get("document_id") for s in body.get("sources", [])]
            origin = body.get("origin")
            if key == "last_answer_contains":
                reasons += [f"a resposta não contém {t!r}" for t in value if t.lower() not in answer]
            elif key == "last_answer_not_contains":
                reasons += [f"a resposta contém {t!r}" for t in value if t.lower() in answer]
            elif key == "last_sources_contain":
                reasons += [f"as fontes não incluem {d!r} (fontes: {docs})" for d in value if d not in docs]
            elif key == "last_sources_not_contains":
                reasons += [f"as fontes incluem {d!r}" for d in value if d in docs]
            elif key == "last_sources_eq":
                if set(docs) != set(value):
                    reasons.append(f"fontes {sorted(docs)} diferem das esperadas {sorted(value)}")
            elif key == "last_origin_in":
                if origin not in value:
                    reasons.append(f"origin {origin!r} não está em {value}")
            elif key == "last_origin_not_in":
                if origin in value:
                    reasons.append(f"origin {origin!r} não deveria estar em {value}")
        elif key == "answer_calls_since_mark_eq":
            n = len(_answer_calls(ctx))
            if n != value:
                reasons.append(f"{n} chamadas answer ao provider desde a marca, esperado {value}")
        elif key == "answer_calls_since_mark_gte":
            n = len(_answer_calls(ctx))
            if n < value:
                reasons.append(f"{n} chamadas answer ao provider desde a marca, esperado pelo menos {value}")
        elif key == "last_answer_call_cached_tokens_gte":
            calls = _answer_calls(ctx)
            if not calls:
                reasons.append("nenhuma chamada answer ao provider para conferir cached_tokens")
            elif calls[-1].get("cached_tokens", 0) < value:
                reasons.append(f"cached_tokens da última chamada answer = {calls[-1].get('cached_tokens', 0)}, esperado >= {value}")
        elif key == "publish_status_in":
            if not ctx.publishes:
                reasons.append("nenhuma publicação foi feita")
            reasons += [f"publicação respondeu HTTP {p['status']}, esperado um de {value}"
                        for p in ctx.publishes if p["status"] not in value]
        elif key == "traces":
            for name in value:
                reasons += _check_traces(name, ctx)
        else:
            raise ValueError(f"chave de expect desconhecida: {key}")
    return reasons
