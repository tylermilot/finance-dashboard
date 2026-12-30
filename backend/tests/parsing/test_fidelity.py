"""Fidelity parser tests. All statement text is made up; this repo is public."""

from datetime import date

import pytest

from app.models import AccountType, HoldingKind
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


HOLDINGS = TWO_ACCOUNTS + """Account # X00-000001
Holdings
JANE SAMPLE - INDIVIDUAL - TOD
Core Account
Description Jan 1, 2030 Jan 31, 2030 Jan 31, 2030 Jan 31, 2030 Cost Basis Jan 31, 2030 EY (%)
SAMPLE GOVERNMENT MONEY $40.00 50.250 $1.0000 $50.25 not applicable not applicable $2.00
MARKET (SMPXX) 4.000%
-- 7-day yield: 4.00%
Total Core Account (0% of account $40.00 $50.25 $2.00
holdings)
Mutual Funds
Stock Funds
SAMPLE TOTAL MARKET INDEX FUND unavailable 2.000 $200.0000 $400.00 $300.00 $100.00 $4.50
(SMPLX) 1.125%
SAMPLE 500 INDEX FUND (SMPFX) 180.00 1.000 150.0000 150.00 175.50 -25.50 -
1.250
Total Mutual Funds (55% of account $580.00 $550.00 $475.50 $74.50 $4.50
2 of 4
INVESTMENT REPORT
January 1, 2030 - January 31, 2030
Account # X00-000001
Holdings
Exchange Traded Products
SAMPLE ETF TR US DIVIDEND $90.00 1.000 $100.0000 $100.00 $80.00 $20.00 $1.00
LEADERS (SMPG) 1.000%
Stocks
Common Stock
ACME ROCKETS CORP COM $250.00 1.500 $200.0000 $300.00 $250.00 $50.00 $3.00
(ACME) 1.000%
Total Holdings $1,000.25 $805.50 $144.50 $7.90
Account # 000-000002
Holdings
JANE SAMPLE - ROTH IRA
Stock Funds
SAMPLE WIDE 87.51% $1,700.00 100.000 $17.5025 $1,750.25 $1,500.00 $250.25 $20.00
INTERNATIONAL INDEX 2.500
(SMPIX)
Short-term Funds
SAMPLE WIDE 12.49% $250.00 250.000 $1.0000 $250.00 not applicable not applicable $9.00
GOVERNMENT MKT 3.600%
(SMPGX)
Total Holdings 100%r $2,000.25 $1,500.00 $250.25 $29.00
"""


def test_reads_holdings_with_wrapped_names_across_pages():
    result = parse_text(HOLDINGS)
    assert result.warnings == []
    assert [(h.symbol, h.name, h.kind, h.quantity, h.value, h.cost) for h in result.data.holdings] == [
        ("SMPXX", "Sample Government Money Market", HoldingKind.CASH, 50.25, 50.25, None),
        ("SMPLX", "Sample Total Market Index Fund", HoldingKind.FUND, 2.0, 400.0, 300.0),
        ("SMPFX", "Sample 500 Index Fund", HoldingKind.FUND, 1.0, 150.0, 175.5),
        ("SMPG", "Sample ETF TR US Dividend Leaders", HoldingKind.ETF, 1.0, 100.0, 80.0),
        ("ACME", "Acme Rockets Corp", HoldingKind.STOCK, 1.5, 300.0, 250.0),
        ("SMPIX", "Sample Wide International Index", HoldingKind.FUND, 100.0, 1750.25, 1500.0),
        ("SMPGX", "Sample Wide Government Mkt", HoldingKind.CASH, 250.0, 250.0, None),
    ]
    first, fund = result.data.holdings[1:3]
    assert (first.price, first.yearly_income, first.date) == (200.0, 4.5, date(2030, 1, 31))
    assert fund.yearly_income == 0.0
    assert {h.account_id for h in result.data.holdings[:5]} == {"fidelity-brokerage-0001"}


def test_leaves_out_holdings_that_do_not_add_up():
    result = parse_text(HOLDINGS.replace("Total Holdings $1,000.25 $805.50", "Total Holdings $1,000.25 $900.00"))
    assert {h.account_id for h in result.data.holdings} == {"fidelity-retirement-0002"}
    assert "do not add up" in result.warnings[0]
    assert len(result.data.balances) == 2
