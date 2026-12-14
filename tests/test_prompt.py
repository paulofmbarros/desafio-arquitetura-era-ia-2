from assistant import prompt


def test_employee_block_has_no_cpf_or_salary():
    block = prompt.employee_block({"name": "Ana Souza", "cpf": "418.273.905-61", "salary": "R$ 4.850,00",
                                   "vacation_days": 18, "benefits": ["vale-refeição"]})
    assert "418.273.905-61" not in block and "4.850,00" not in block
    assert "18 dias" in block and "vale-refeição" in block
