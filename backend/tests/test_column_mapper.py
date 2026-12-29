from services.column_mapper import map_columns


def test_alias_mapping_indian_payroll():
    headers = [
        "Emp Code", "Staff Name", "DOJ", "Basic Pay", "House Rent Allowance",
        "Proffessional TAX", "EPF", "ESIC NO", "Amount Payable",
    ]
    res = map_columns(headers)
    assert res.mapping["employee_id"] == "Emp Code"
    assert res.mapping["employee_name"] == "Staff Name"
    assert res.mapping["date_of_joining"] == "DOJ"
    assert res.mapping["basic"] == "Basic Pay"
    assert res.mapping["hra"] == "House Rent Allowance"
    assert res.mapping["professional_tax"] == "Proffessional TAX"
    assert res.mapping["provident_fund"] == "EPF"
    assert res.mapping["net_salary"] == "Amount Payable"
    # CRITICAL REGRESSION: ESIC NO must map to esic_no, NEVER to esi deduction!
    assert res.mapping["esic_no"] == "ESIC NO"
    assert res.mapping["esi"] is None


def test_ambiguous_columns_are_never_silently_mapped():
    headers = ["Employee ID", "Employee Name", "Net Pay", "Take Home"]
    res = map_columns(headers)
    assert res.mapping["net_salary"] is None
    assert "net_salary" in res.ambiguous_fields
    entry = next(e for e in res.entries if e.field == "net_salary")
    assert set(entry.candidates) == {"Net Pay", "Take Home"}


def test_template_and_manual_override_priority():
    headers = ["ID", "Name", "Net A", "Net B"]
    res = map_columns(
        headers,
        saved_template_mapping={"employee_id": "ID", "employee_name": "Name", "net_salary": "Net A"},
        manual_mapping={"net_salary": "Net B"},
    )
    assert res.mapping["employee_id"] == "ID"
    assert res.mapping["employee_name"] == "Name"
    assert res.mapping["net_salary"] == "Net B"
    assert res.missing_required_fields == []


def test_require_employee_id_policy_toggle():
    headers = ["Employee Name", "Basic"]
    res_req = map_columns(headers, require_employee_id=True)
    assert "employee_id" in res_req.missing_required_fields

    res_opt = map_columns(headers, require_employee_id=False)
    assert "employee_id" not in res_opt.missing_required_fields
