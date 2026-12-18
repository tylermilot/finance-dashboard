"""Citi card parser tests. All statement text is made up; this repo is public."""

from datetime import date

import pytest

from app.models import AccountType
from app.parsing.base import StatementParseError
from app.parsing.citi import parse_text

STATEMENT = """Billing Inquiries and Customer Service
1-800-000-0000 Costco Anywhere Visa\ufffd Card by Citi
www.example.com Member Since 2029. Account number ending in: 0000
JANUARY STATEMENT
New balance as of 01/04/30: $20.00
Account Summary
Previous balance $500.00
Payments -$500.00
Purchases +$20.00
New balance $20.00
JANE SAMPLE Card ending in 0000
Sale Post
Date Date Description Amount
Payments, Credits and Adjustments
01/02 AUTOPAY 0000000000AUTOPAY AUTO-PMT -$500.00
JANE SAMPLE
Standard Purchases
12/28 12/28 SAMPLE GROCERY SAMPLETOWN ZZ $10.00
01/02 SAMPLE GAS #1 SAMPLETOWN ZZ $4.00 last statement ............ $1.00
01/03 Sample Museum Tokyo JP
1,000 JAPANESE YEN $6.00
Fees Charged
TOTAL FEES FOR THIS PERIOD $0.00
Interest Charged
TOTAL INTEREST FOR THIS PERIOD $0.00
2030 totals year-to-date
01/03 01/03 IGNORED AFTER TOTALS $99.00
"""


def test_parses_card_balance_and_flips_signs():
    data = parse_text(STATEMENT).data

    [account] = data.accounts
    assert account.id == "citi-cc-0000"
    assert account.name == "Costco Anywhere Visa"
    assert account.type is AccountType.CREDIT_CARD
    assert (data.balances[0].date, data.balances[0].balance) == (date(2030, 1, 4), 20.00)
    assert [t.amount for t in data.transactions] == [500.00, -10.00, -4.00, -6.00]


def test_handles_single_date_rows_rewards_box_and_foreign_amounts():
    payment, grocery, gas, museum = parse_text(STATEMENT).data.transactions
    assert payment.date == date(2030, 1, 2)
    assert grocery.date == date(2029, 12, 28)
    assert gas.description == "SAMPLE GAS #1 SAMPLETOWN ZZ"
    assert (museum.description, museum.amount) == ("Sample Museum Tokyo JP", -6.00)


def test_rejects_rows_that_do_not_match_balance_change():
    broken = STATEMENT.replace("New balance $20.00", "New balance $99.00")
    with pytest.raises(StatementParseError, match="balance moved"):
        parse_text(broken)


def test_rejects_non_citi_text():
    with pytest.raises(StatementParseError):
        parse_text("Statement of Account\nEveryDay Checking - 123456789")
