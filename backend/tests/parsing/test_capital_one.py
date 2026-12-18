"""Capital One parser tests. All statement text is made up; this repo is public."""

from datetime import date

import pytest

from app.models import AccountType
from app.parsing.base import StatementParseError
from app.parsing.capital_one import parse_text

STATEMENT = """Page 1 of 3
Sample Rewards Credit Card | World Elite Mastercard ending in 0000
Dec 20, 2029 - Jan 19, 2030 | 31 days in Billing Cycle
Payment Information Account Summary
Payment Due Date For online and phone payments, the Previous Balance $500.00
Payments - $500.00
Transactions + $121.50
Interest Charged + $1.50
New Balance = $123.00
Transactions
Visit capitalone.com to see detailed transactions.
JANE SAMPLE #0000: Payments, Credits and Adjustments
Trans Date Post Date Description Amount
Jan 05 Jan 06 CAPITAL ONE AUTOPAY PYMT - $500.00
JANE SAMPLE #0000: Transactions
Trans Date Post Date Description Amount
Dec 28 Dec 29 SAMPLE GROCERY SAMPLETOWN $21.50
Page 2 of 3
Transactions (Continued)
Trans Date Post Date Description Amount
Jan 10 Jan 11 EXAMPLE AIRLINE $100.00
TK#: 0000000000000 PSGR: SAMPLE/JANE
ORIG: AAA, DEST: BBB, CARRIER: XX, SVC: Y
JANE SAMPLE #0000: Total Transactions $121.50
Fees
Trans Date Post Date Description Amount
Total Fees for This Period $0.00
Interest Charged
Interest Charge on Purchases $1.50
Interest Charge on Cash Advances $0.00
Interest Charge on Other Balances $0.00
Total Interest for This Period $1.50
Totals Year-to-Date
"""


def test_parses_card_balance_and_flips_signs():
    data = parse_text(STATEMENT).data

    [account] = data.accounts
    assert account.id == "capitalone-cc-0000"
    assert account.name == "Sample Rewards"
    assert account.type is AccountType.CREDIT_CARD
    assert (data.balances[0].date, data.balances[0].balance) == (date(2030, 1, 19), 123.00)

    # Holder's view: payment in (+); purchases and interest out (-).
    assert [t.amount for t in data.transactions] == [500.00, -21.50, -100.00, -1.50]


def test_dates_roll_back_a_year_and_interest_lands_on_closing_date():
    payment, grocery, airline, interest = parse_text(STATEMENT).data.transactions
    assert payment.date == date(2030, 1, 5)
    assert grocery.date == date(2029, 12, 28)
    assert airline.description == "EXAMPLE AIRLINE"
    assert (interest.date, interest.description) == (date(2030, 1, 19), "Interest Charge on Purchases")


def test_reads_older_product_name():
    older = STATEMENT.replace("Sample Rewards Credit Card", "Sample Cash Credit Card")
    assert parse_text(older).data.accounts[0].name == "Sample Cash"


def test_rejects_rows_that_do_not_match_balance_change():
    broken = STATEMENT.replace("New Balance = $123.00", "New Balance = $999.00")
    with pytest.raises(StatementParseError, match="balance moved"):
        parse_text(broken)


def test_rejects_non_capital_one_text():
    with pytest.raises(StatementParseError):
        parse_text("Statement of Account\nSample Checking - 123456789")
