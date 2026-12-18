"""Fidelity parser tests. All statement text is made up; this repo is public."""

from datetime import date

import pytest

from app.models import AccountType
from app.parsing.base import StatementParseError
from app.parsing.fidelity import parse_text

TWO_ACCOUNTS = """INVESTMENT REPORT
January 1, 2030 - January 31, 2030
JANE SAMPLE
Your Portfolio Value: $3,000.50
Accounts Included in This Report
Ending Portfolio Value $2,900.00 $3,000.50
INVESTMENT REPORT
January 1, 2030 - January 31, 2030
Account # X00-000001
Account Summary
JANE SAMPLE - INDIVIDUAL - TOD
Account Value: $1,000.25 Account Holdings
Account # X00-000001
Holdings
Account # 000-000002
Account Summary
JANE SAMPLE - ROTH IRA
Account Value: $2,000.25 Account Holdings
"""

ONE_ACCOUNT = """INVESTMENT REPORT
June 11, 2029 - June 30, 2029
SAMPLE GO JANE SAMPLE - ROTH INDIVIDUAL RETIREMENT
ACCOUNT
Your Account Value: $500.00
Account # 000-000002
Account Summary
JANE SAMPLE - ROTH IRA
Account Value: $500.00 Account Holdings
"""


def test_reads_each_account_value_on_the_closing_date():
    data = parse_text(TWO_ACCOUNTS).data

    assert [(a.id, a.name, a.type) for a in data.accounts] == [
        ("fidelity-brokerage-0001", "Individual TOD", AccountType.BROKERAGE),
        ("fidelity-retirement-0002", "Roth IRA", AccountType.RETIREMENT),
    ]
    assert [(b.date, b.balance) for b in data.balances] == [
        (date(2030, 1, 31), 1000.25),
        (date(2030, 1, 31), 2000.25),
    ]
    assert data.transactions == []


def test_single_account_report():
    data = parse_text(ONE_ACCOUNT).data
    assert [(a.id, b.balance) for a, b in zip(data.accounts, data.balances)] == [("fidelity-retirement-0002", 500.00)]


def test_owner_name_is_not_part_of_the_account_name():
    assert all("SAMPLE" not in a.name.upper() for a in parse_text(TWO_ACCOUNTS).data.accounts)


def test_rejects_accounts_that_do_not_add_up():
    broken = TWO_ACCOUNTS.replace("Your Portfolio Value: $3,000.50", "Your Portfolio Value: $9,000.00")
    with pytest.raises(StatementParseError, match="portfolio value"):
        parse_text(broken)


def test_rejects_non_fidelity_text():
    with pytest.raises(StatementParseError):
        parse_text("Statement of Account\nSample Checking - 123456789")
