"""Chase card parser tests. All statement text is made up; this repo is public."""

from datetime import date

import pytest

from app.models import AccountType
from app.parsing.base import StatementParseError
from app.parsing.chase import parse_text

STATEMENT = """Sample Sapphire Preferred rewards text
ACCOUNT SUMMARY
Account Number: XXXX XXXX XXXX 4321
Previous Balance $1,000.00
Payment, Credits -$1,000.00
Purchases +$135.50
New Balance $135.50
Opening/Closing Date 12/22/26 - 01/21/27
Page 1 of 2
ACCOUNT ACTIVITY
Date of
Transaction Merchant Name or Transaction Description $ Amount
PAYMENTS AND OTHER CREDITS
01/18 AUTOMATIC PAYMENT - THANK YOU -1,000.00
PURCHASE
12/20 SAMPLE CAFE TOKYO 4.50
12/22 JAPANESE YEN
675 X 0.006666667 (EXCHG RATE)
01/05 EXAMPLE GYM 555-0100 NC 30.00
ACCOUNT ACTIVITY (CONTINUED)
01/10 SAMPLE GROCERY SAMPLETOWN ZZ 100.00
INTEREST CHARGED
01/21 PURCHASE INTEREST CHARGE 1.00
2027 Totals Year-to-Date
Total interest charged in 2027 $1.00
"""


def test_parses_card_balance_and_flips_signs():
    data = parse_text(STATEMENT).data

    [account] = data.accounts
    assert account.id == "chase-cc-4321"
    assert account.name == "Sapphire Preferred"
    assert account.type is AccountType.CREDIT_CARD
    assert (data.balances[0].date, data.balances[0].balance) == (date(2027, 1, 21), 135.50)

    # Holder's view: payments in (+), purchases and interest out (-).
    assert [t.amount for t in data.transactions] == [1000.00, -4.50, -30.00, -100.00, -1.00]


def test_dates_before_new_year_get_previous_year():
    payment, cafe, *_ = parse_text(STATEMENT).data.transactions
    assert payment.date == date(2027, 1, 18)
    assert cafe.date == date(2026, 12, 20)
    assert cafe.description == "SAMPLE CAFE TOKYO"


def test_accepts_full_card_number_on_older_statements():
    older = STATEMENT.replace("XXXX XXXX XXXX 4321", "1111 2222 3333 4321")
    assert parse_text(older).data.accounts[0].id == "chase-cc-4321"


def test_rejects_rows_that_do_not_match_balance_change():
    broken = STATEMENT.replace("New Balance $135.50", "New Balance $999.00")
    with pytest.raises(StatementParseError, match="balance moved"):
        parse_text(broken)


def test_rejects_non_chase_text():
    with pytest.raises(StatementParseError):
        parse_text("Statement of Account\nEveryDay Checking - 123456789")
