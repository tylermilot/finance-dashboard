"""Navy Federal parser tests.

All statement text here is made up: fake names, account numbers and amounts.
Never paste real statement text into tests; this repo is public.
"""

from datetime import date

import pytest

from app.models import AccountType
from app.parsing.base import StatementParseError
from app.parsing.navy_federal import parse_text

HEADER = """Page 1 of 3
Statement of Account
Statement Period
{period}
Access No. 1111111
Summary of your deposit accounts
"""

CHECKING = """Page 2 of 3
Statement Period
{period}
Statement of Account
For JANE Q SAMPLE
Checking
EveryDay Checking - 9990001234
Date Transaction Detail Amount($) Balance($)
10-18 Beginning Balance 1,000.00
10-20 Paid To - Example Card Autopay Chk 123 400.00- 600.00
10-21 Deposit - ACH Paid From Sample Bank Tran sfer 01Abc 250.50 850.50
10-22 Paid To - Phone Co Payment Chk 999 50.50 - 800.00
10-30 Dividend 0.01 800.01
11-17 End ing B alance 800.01
Average Daily Balance - Current Cycle: $812.34
Items Paid
Date Item Amount($) Date Item Amount($)
10-20 ACH 400.00 10-22 ACH 50.50
"""

SAVINGS = """Page 3 of 3
Statement Period
{period}
Statement of Account
For JANE Q SAMPLE
Savings
Membership Savings - 9990005678
Date Transaction Detail Amount($) Balance($)
10-18 Beginning Balance 50.00
No Transactions This Period
11-17 Ending Balance 50.00
"""


def statement(*parts: str, period: str = "10/18/26 - 11/17/26") -> str:
    return "\n".join(p.format(period=period) for p in (HEADER, *parts))


def test_parses_accounts_balances_and_signed_transactions():
    result = parse_text(statement(CHECKING, SAVINGS))
    data = result.data

    assert {a.id for a in data.accounts} == {"nfcu-checking-1234", "nfcu-savings-5678"}
    checking = next(a for a in data.accounts if a.type is AccountType.CHECKING)
    assert checking.name == "EveryDay Checking"
    assert checking.institution == "Navy Federal"

    balances = {b.account_id: (b.date, b.balance) for b in data.balances}
    assert balances["nfcu-checking-1234"] == (date(2026, 11, 17), 800.01)
    assert balances["nfcu-savings-5678"] == (date(2026, 11, 17), 50.00)

    assert [t.amount for t in data.transactions] == [-400.00, 250.50, -50.50, 0.01]
    assert data.transactions[0].date == date(2026, 10, 20)
    assert data.transactions[0].description == "Paid To - Example Card Autopay Chk 123"
    assert result.warnings == []


def test_transaction_ids_are_stable_and_unique():
    first = parse_text(statement(CHECKING)).data.transactions
    second = parse_text(statement(CHECKING)).data.transactions
    assert [t.id for t in first] == [t.id for t in second]
    assert len({t.id for t in first}) == len(first)


def test_wrapped_line_and_page_break_inside_section():
    wrapped = """Statement of Account
EveryDay Checking - 9990001234
Date Transaction Detail Amount($) Balance($)
12-18 Beginning Balance 100.00
12-20 POS Debit - Debit Card 1111 Transaction 12-19-26 Grocery Mart #12 345 Sample
Town VA 25.00- 75.00
Page 3 of 4
Statement Period
12/18/26 - 01/17/27
EveryDay Checking - 9990001234 (Continued from previous page)
Date Transaction Detail Amount($) Balance($)
01-05 Deposit - Payroll 1,000.00 1,075.00
01-17 Ending Balance 1,075.00
"""
    data = parse_text(statement(wrapped, period="12/18/26 - 01/17/27")).data
    assert len(data.accounts) == 1
    debit, deposit = data.transactions
    assert debit.amount == -25.00
    assert debit.description.endswith("Sample Town VA")
    # Period spans New Year: December belongs to 2026, January to 2027.
    assert debit.date == date(2026, 12, 20)
    assert deposit.date == date(2027, 1, 5)
    assert data.balances[0].date == date(2027, 1, 17)


def test_rejects_statement_that_does_not_add_up():
    broken = CHECKING.replace("11-17 End ing B alance 800.01", "11-17 Ending Balance 900.00")
    with pytest.raises(StatementParseError, match="sum to"):
        parse_text(statement(broken))


def test_rejects_non_navy_federal_text():
    with pytest.raises(StatementParseError):
        parse_text("Some other bank\nAccount summary")
