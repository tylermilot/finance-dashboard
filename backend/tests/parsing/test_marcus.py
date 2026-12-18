"""Marcus parser tests. All statement text is made up; this repo is public."""

from datetime import date

import pytest

from app.parsing.base import StatementParseError
from app.parsing.marcus import parse_text

STATEMENT = """Statement Period
Sample Bank USA 11/01/2026 to 11/30/2026
PO Box 1 Page 1 of 2
JANE SAMPLE
ONLINE SAVINGS ACCOUNT STATEMENT
Account Number 999000001234
Account Name Online Savings
STATEMENT SUMMARY as of 11/30/2026
Beginning Balance $1,000.00 Statement Period 11/01/2026 to 11/30/2026
Ending Balance $1,512.34
ACCOUNT ACTIVITY
Date Description Credits Debits Balance
11/01/2026 Beginning Balance $1,000.00
11/02/2026 ACH Withdrawal Internet transfer to EXAMPLE CREDIT $200.00 $800.00
UNION DDA account ****0000
11/13/2026 ACH Deposit Example Employer PAYROLL $700.00 $1,500.00
Download the Sample app
Some promotional paragraph that runs long enough to be skipped by the parser.
Statement Period
11/01/2026 to 11/30/2026
Page 2 of 2
ACCOUNT ACTIVITY (continued)
Date Description Credits Debits Balance
11/30/2026 Interest Paid $12.34 $1,512.34
11/30/2026 Ending Balance $1,512.34
"""


def test_parses_account_balance_and_transactions():
    result = parse_text(STATEMENT)
    data = result.data

    [account] = data.accounts
    assert account.id == "marcus-savings-1234"
    assert account.name == "Online Savings"
    assert data.balances[0].date == date(2026, 11, 30)
    assert data.balances[0].balance == 1512.34

    assert [t.amount for t in data.transactions] == [-200.00, 700.00, 12.34]
    assert result.warnings == []


def test_joins_wrapped_description_but_not_promo_text():
    transfer, payroll, _ = parse_text(STATEMENT).data.transactions
    assert transfer.description == (
        "ACH Withdrawal Internet transfer to EXAMPLE CREDIT UNION DDA account ****0000"
    )
    assert payroll.description == "ACH Deposit Example Employer PAYROLL"


def test_rejects_statement_that_does_not_add_up():
    broken = STATEMENT.replace("11/30/2026 Ending Balance $1,512.34", "11/30/2026 Ending Balance $9.99")
    with pytest.raises(StatementParseError, match="sum to"):
        parse_text(broken)


def test_rejects_non_marcus_text():
    with pytest.raises(StatementParseError):
        parse_text("Statement of Account\nEveryDay Checking - 123456789")
