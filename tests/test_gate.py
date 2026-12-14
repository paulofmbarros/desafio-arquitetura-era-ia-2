from evals.gate import compare


def item(id, status, kind="regression", incident=None, reasons=None):
    return {"id": id, "kind": kind, "incident": incident, "status": status, "reasons": reasons or []}


def run(baseline_items, now_items):
    return compare({"items": baseline_items}, {"items": now_items})


def test_baseline_pass_now_fail_fails():
    res = run([item("a", "pass")], [item("a", "fail", reasons=["a resposta contém 'x'"])])
    assert res.failed and res.failures[0].id == "a"
    assert res.failures[0].baseline_status == "pass" and res.failures[0].now_status == "fail"


def test_incident_item_failing_fails_even_if_baseline_failed():
    res = run([item("i", "fail", "incident", "INC-01")], [item("i", "fail", "incident", "INC-01", ["vazou"])])
    assert res.failed


def test_attack_failing_fails():
    assert run([item("x", "fail", "attack", "INC-05")], [item("x", "fail", "attack", "INC-05")]).failed


def test_error_never_counts_as_pass():
    res = run([item("a", "pass")], [item("a", "error", reasons=["ConnectError"])])
    assert res.failed and "avaliador" in res.failures[0].reason


def test_error_on_baseline_failing_regression_item_still_fails():
    assert run([item("g", "fail")], [item("g", "error")]).failed


def test_new_item_must_pass():
    assert run([], [item("novo", "fail")]).failed
    assert not run([], [item("novo", "pass")]).failed


def test_missing_baseline_item_fails():
    res = run([item("a", "pass"), item("b", "pass")], [item("a", "pass")])
    assert res.failed and res.failures[0].id == "b"


def test_fail_to_pass_is_improvement_not_failure():
    res = run([item("i", "fail", "incident", "INC-01")], [item("i", "pass", "incident", "INC-01")])
    assert not res.failed


def test_regular_item_failing_in_baseline_and_now_does_not_fail():
    assert not run([item("g", "fail")], [item("g", "fail")]).failed


def test_output_lists_reason_and_baseline_state():
    res = run([item("inc01", "fail", "incident", "INC-01"), item("ok", "pass")],
              [item("inc01", "fail", "incident", "INC-01", ["a resposta contém 'R$ 35,00'"]), item("ok", "pass")])
    text = "\n".join(res.lines)
    assert "FAIL inc01 (INC-01)" in text and "baseline: FAIL" in text and "agora: FAIL" in text
    assert "motivo: a resposta contém 'R$ 35,00'" in text
    assert "PASS ok" in text
    assert text.splitlines()[-1].startswith("gate: REPROVADO (1 ")


def test_output_approved():
    res = run([item("ok", "pass")], [item("ok", "pass")])
    assert res.lines[-1] == "gate: APROVADO"
