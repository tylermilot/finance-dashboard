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


ACTIVITY = TWO_ACCOUNTS + """Account # X00-000001
Deposits
Date Reference Description Amount
01/10 Eft Funds Received Er00000001 /web $700.00
Sample Bank ******0000
Total Deposits $700.00
Account # 000-000002
Contributions
Date Reference Description Amount
01/06 Cash Contrib Prior Y Er00000002 /web $1,100.00
Sample Bank ******0000
2 of 4
INVESTMENT REPORT
January 1, 2030 - January 31, 2030
Account # 000-000002
Contributions (continued)
Date Reference Description Amount
01/13 Cash Contrb Curr Yr Er00000003 50.00
Total Contributions $1,150.00
"""


def test_reads_money_moved_into_each_account_across_pages():
    assert [(t.account_id, t.date, t.description, t.amount) for t in parse_text(ACTIVITY).data.transactions] == [
        ("fidelity-brokerage-0001", date(2030, 1, 10), "Fidelity deposit", 700.0),
        ("fidelity-retirement-0002", date(2030, 1, 6), "Fidelity contribution", 1100.0),
        ("fidelity-retirement-0002", date(2030, 1, 13), "Fidelity contribution", 50.0),
    ]


def test_rejects_contributions_that_do_not_add_up():
    with pytest.raises(StatementParseError, match="contributions"):
        parse_text(ACTIVITY.replace("Total Contributions $1,150.00", "Total Contributions $1,200.00"))


def test_warns_about_withdrawals():
    assert parse_text(ACTIVITY).warnings == []
    assert "withdrawals" in parse_text(ACTIVITY + "Subtractions -100.00 -100.00\n").warnings[0]
