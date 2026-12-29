from decimal import Decimal
from typing import Any, Dict, List

from schemas.payroll import ReconciliationReport, ValidatedEmployeeRecord
from services.payroll_calculator import format_decimal


def reconcile_batch(
    excel_records: List[ValidatedEmployeeRecord],
    generated_items: List[Dict[str, Any]],
    failed_employees: List[Dict[str, Any]],
    tolerance: Decimal = Decimal("0.00"),
    decimal_places: int = 2,
) -> ReconciliationReport:
    """
    Mandatory post-generation reconciliation check comparing:
    - Employee counts (Excel vs processed vs generated valid PDFs)
    - Gross salary totals
    - Total deductions totals
    - Net salary totals
    A batch may ONLY be marked 'completed' when `passed` is True.
    """
    excel_count = len(excel_records)
    processed_count = len(generated_items)
    pdf_count = sum(1 for item in generated_items if item.get("pdf_validated"))

    excel_gross = sum((Decimal(r.calculation.effective_gross) for r in excel_records), Decimal("0"))
    excel_ded = sum((Decimal(r.calculation.effective_deductions) for r in excel_records), Decimal("0"))
    excel_net = sum((Decimal(r.calculation.effective_net) for r in excel_records), Decimal("0"))

    gen_gross = sum((Decimal(str(item.get("gross_amount", "0"))) for item in generated_items if item.get("pdf_validated")), Decimal("0"))
    gen_ded = sum((Decimal(str(item.get("total_deductions", "0"))) for item in generated_items if item.get("pdf_validated")), Decimal("0"))
    gen_net = sum((Decimal(str(item.get("net_amount", "0"))) for item in generated_items if item.get("pdf_validated")), Decimal("0"))

    gross_diff = gen_gross - excel_gross
    ded_diff = gen_ded - excel_ded
    net_diff = gen_net - excel_net

    discrepancies: List[str] = []
    if excel_count != processed_count:
        discrepancies.append(
            f"Employee count mismatch: Excel has {excel_count}, processed {processed_count}."
        )
    if excel_count != pdf_count:
        discrepancies.append(
            f"PDF count mismatch: Expected {excel_count} valid PDF(s), generated {pdf_count}."
        )
    if abs(gross_diff) > tolerance:
        discrepancies.append(
            f"Gross salary total mismatch: Excel={format_decimal(excel_gross, decimal_places)}, "
            f"Generated={format_decimal(gen_gross, decimal_places)}, Diff={format_decimal(gross_diff, decimal_places)}."
        )
    if abs(ded_diff) > tolerance:
        discrepancies.append(
            f"Deduction total mismatch: Excel={format_decimal(excel_ded, decimal_places)}, "
            f"Generated={format_decimal(gen_ded, decimal_places)}, Diff={format_decimal(ded_diff, decimal_places)}."
        )
    if abs(net_diff) > tolerance:
        discrepancies.append(
            f"Net salary total mismatch: Excel={format_decimal(excel_net, decimal_places)}, "
            f"Generated={format_decimal(gen_net, decimal_places)}, Diff={format_decimal(net_diff, decimal_places)}."
        )
    if failed_employees:
        discrepancies.append(f"{len(failed_employees)} employee record(s) failed generation.")

    passed = len(discrepancies) == 0

    return ReconciliationReport(
        passed=passed,
        excel_employee_count=excel_count,
        processed_employee_count=processed_count,
        generated_pdf_count=pdf_count,
        excel_gross_total=format_decimal(excel_gross, decimal_places),
        generated_gross_total=format_decimal(gen_gross, decimal_places),
        gross_diff=format_decimal(gross_diff, decimal_places),
        excel_deduction_total=format_decimal(excel_ded, decimal_places),
        generated_deduction_total=format_decimal(gen_ded, decimal_places),
        deduction_diff=format_decimal(ded_diff, decimal_places),
        excel_net_total=format_decimal(excel_net, decimal_places),
        generated_net_total=format_decimal(gen_net, decimal_places),
        net_diff=format_decimal(net_diff, decimal_places),
        tolerance=format_decimal(tolerance, decimal_places),
        discrepancies=discrepancies,
        failed_employees=failed_employees,
    )
