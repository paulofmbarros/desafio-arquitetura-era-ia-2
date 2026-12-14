from assistant import prompt


def test_employee_block_has_no_cpf_or_salary():
    block = prompt.employee_block({"name": "Ana Souza", "cpf": "418.273.905-61", "salary": "R$ 4.850,00",
                                   "vacation_days": 18, "benefits": ["vale-refeição"]})
    assert "418.273.905-61" not in block and "4.850,00" not in block
    assert "18 dias" in block and "vale-refeição" in block


from datetime import datetime

from assistant.prompt import BRT, build_messages

NOW_A = datetime(2026, 12, 14, 10, 0, 0, tzinfo=BRT)
NOW_B = datetime(2026, 12, 14, 10, 7, 33, tzinfo=BRT)


def test_system_message_identical_across_calls():
    a = build_messages("estrela", "Pergunta um?", [], None, now=NOW_A)
    b = build_messages("boreal", "Outra pergunta?", [{"doc_id": "x", "title": "t", "content": "c"}], None, now=NOW_B)
    assert a[0] == b[0]


def test_user_message_contains_current_datetime():
    msgs = build_messages("estrela", "Pergunta?", [], None, now=NOW_B)
    assert "Data e hora atual: 2026-12-14T10:07:33-03:00" in msgs[1]["content"]
    assert "Data e hora atual" not in msgs[0]["content"]


def test_user_message_keeps_provider_task_format():
    user = build_messages("estrela", "Pergunta?", [], None, now=NOW_A)[1]["content"]
    assert user.startswith("TASK: answer\nQUESTION: Pergunta?\n")
    assert user.index("Data e hora atual") < user.index("CONTEXT:")


def test_system_message_is_long_enough_to_be_cached():
    system = build_messages("estrela", "q", [], None, now=NOW_A)[0]["content"]
    assert len(system) // 4 >= 1024
