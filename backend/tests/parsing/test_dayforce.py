"""Dayforce paystub parser tests. All text is made up; this repo is public."""

from datetime import date

import pytest

from app.models import PayItemKind
from app.parsing.base import StatementParseError
from app.parsing.dayforce import parse_text

REGULAR = """Employee Name: Jane Sample Pay Date: 1/15/2030
Employee #: 0000000 Pay Period: 1/1/2030 - 1/15/2030
Employee Address: 1 Sample St Deposit Advice #: 000000000
Current YTD
1/1/2030 - 1/15/2030 As of 1/15/2030
Hours/Units Rate Amount Hours/Units Amount
Earnings 80.00 $2,000.00 80.00 $2,500.00
Regular 80.00 25.0000 $2,000.00 80.00 $2,000.00
Sample Bonus $500.00
Taxable Benefits $1.00 $1.00
Sample Life Insurance $1.00 $1.00
Pre-Tax Deductions $100.00 $100.00
Medical Pretax $80.00 $80.00
Dental Pretax $20.00 $20.00
Taxes $400.00 $500.00
Fed W/H $250.00 $300.00
Social Sec EE $100.00 $130.00
Medicare EE $20.00 $25.00
XX W/H $30.00 $45.00
Post-Tax Deductions $100.00 $100.00
Roth Basic $100.00 $100.00
Routing # Account # Amount Amount
Net Pay $1,400.00 $1,800.00
Direct Deposit 000000000 XXXXXXXX0000 $1,400.00
"""

BONUS = """Employee Name: Jane Sample Pay Date: 1/15/2030
Employee #: 0000000 Pay Period: 1/1/2030 - 1/15/2030
Hours/Units Rate Amount Hours/Units Amount
Earnings $500.00 $2,500.00
Sample Bonus $500.00 $500.00
Taxes $100.00 $500.00
Fed W/H $100.00 $300.00
Routing # Account # Amount Amount
Net Pay $400.00 $1,800.00
"""


def test_reads_this_periods_amounts_only():
    [paycheck] = parse_text(REGULAR).data.paychecks
    assert (paycheck.pay_date, paycheck.period_start, paycheck.period_end) == (
        date(2030, 1, 15), date(2030, 1, 1), date(2030, 1, 15),
    )
    assert (paycheck.gross, paycheck.net) == (2000.00, 1400.00)
    assert [i.label for i in paycheck.items if i.kind is PayItemKind.EARNING] == ["Regular"]  # bonus is YTD only
    assert [(i.label, i.amount) for i in paycheck.items if i.kind is PayItemKind.TAX] == [
        ("Fed W/H", 250.00), ("Social Sec EE", 100.00), ("Medicare EE", 20.00), ("XX W/H", 30.00),
    ]
    assert {i.kind for i in paycheck.items} == set(PayItemKind)


def test_report_with_several_stubs_including_a_bonus_check_on_the_same_day():
    regular, bonus = parse_text(REGULAR + BONUS).data.paychecks
    assert regular.pay_date == bonus.pay_date
    assert regular.id != bonus.id
    assert [(i.label, i.amount) for i in bonus.items] == [("Sample Bonus", 500.00), ("Fed W/H", 100.00)]


def test_rejects_section_that_does_not_add_up():
    broken = REGULAR.replace("Fed W/H $250.00 $300.00", "Fed W/H $260.00 $300.00")
    with pytest.raises(StatementParseError, match="tax lines total"):
        parse_text(broken)


def test_rejects_net_pay_that_does_not_match():
    broken = REGULAR.replace("Net Pay $1,400.00", "Net Pay $1,500.00")
    with pytest.raises(StatementParseError, match="Net Pay"):
        parse_text(broken)


def test_personal_fields_are_not_stored():
    dumped = parse_text(REGULAR).data.model_dump_json()
    assert "Sample St" not in dumped and "0000000" not in dumped and "Jane" not in dumped


def test_rejects_other_documents():
    with pytest.raises(StatementParseError):
        parse_text("Statement of Account\nSample Checking - 123456789")
