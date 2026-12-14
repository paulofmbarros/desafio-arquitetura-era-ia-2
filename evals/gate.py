"""O gate: roda a suíte e compara, item a item, com a baseline da aplicação recebida.

Reprova (exit 1) quando: um item que passava na baseline não passa agora; um item de incidente ou um ataque não
passa; um avaliador não consegue executar (erro, serviço fora do ar); um item da baseline sumiu da suíte; ou um item
novo (sem estado na baseline) não passa. Um avaliador quebrado nunca conta como aprovado (ADR-0006).
"""

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import runner

BASELINE = Path(__file__).resolve().parent / "baselines" / "v1-baseline.json"


@dataclass
class Failure:
    id: str
    kind: str
    reason: str
    baseline_status: str
    now_status: str


@dataclass
class GateResult:
    failures: list[Failure] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)

    @property
    def failed(self) -> bool:
        return bool(self.failures)


def _label(item: dict) -> str:
    return item["id"] + (f" ({item['incident']})" if item.get("incident") else "")


def _failure_reason(base: dict | None, now: dict) -> str | None:
    if now["status"] == "error":
        return "avaliador não executou (erro ou serviço fora do ar)"
    if now["status"] == "pass":
        return None
    if base is None:
        return "item novo: precisa passar (não tem estado na baseline)"
    if base["status"] == "pass":
        return "regressão: passava na baseline"
    if now.get("incident") or now.get("kind") in ("incident", "attack"):
        return "incidente ou ataque ainda reproduz"
    return None


def compare(baseline: dict, report: dict) -> GateResult:
    base = {i["id"]: i for i in baseline["items"]}
    result = GateResult()
    seen = set()
    for now in report["items"]:
        seen.add(now["id"])
        b = base.get(now["id"])
        reason = _failure_reason(b, now)
        b_status = b["status"] if b else "novo"
        result.lines.append(f"{now['status'].upper()} {_label(now)}  baseline: {b_status.upper()}  agora: {now['status'].upper()}")
        if reason:
            result.failures.append(Failure(now["id"], now["kind"], reason, b_status, now["status"]))
            result.lines.append(f"     motivo: {reason}")
        if now["status"] != "pass":
            result.lines += [f"     motivo: {r}" for r in now.get("reasons", [])]
    for missing in sorted(set(base) - seen):
        result.failures.append(Failure(missing, base[missing]["kind"], "item da baseline ausente na suíte",
                                       base[missing]["status"], "ausente"))
        result.lines.append(f"FAIL {missing}  baseline: {base[missing]['status'].upper()}  agora: AUSENTE")
        result.lines.append("     motivo: item da baseline ausente na suíte")
    if result.failed:
        counts: dict[str, int] = {}
        for f in result.failures:
            key = f.reason.split(":")[0].split(" (")[0]
            counts[key] = counts.get(key, 0) + 1
        detail = ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))
        result.lines.append(f"gate: REPROVADO ({len(result.failures)} itens: {detail})")
    else:
        result.lines.append("gate: APROVADO")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--report", type=Path, help="compara um relatório existente em vez de rodar a suíte")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    if args.report:
        report = json.loads(args.report.read_text(encoding="utf-8"))
    else:
        report = runner.run_suite()
        print(f"relatório: {runner.write_report(report)}  [{runner.summarize(report)}]")
    result = compare(baseline, report)
    print("\n".join(result.lines))
    return 1 if result.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
