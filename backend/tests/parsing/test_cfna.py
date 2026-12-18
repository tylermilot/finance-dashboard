"""CFNA parser tests. All statement text is made up; this repo is public."""

from datetime import date

import pytest

from app.models import AccountType
from app.parsing.base import StatementParseError
from app.parsing.cfna import parse_text

STATEMENT = """JANE SAMPLE ACCOUNT ENDING MINIMUM PAYMENT DUE
ACCOUNT SUMMARY PAYMENT INFORMATION
Statement Closing Date 02/04/2030 NEW BALANCE $20.00
Previous Balance $500.00 PAYMENT DUE DATE 03/01/2030
TRANSACTIONS
PAYMENTS & CREDITS
Date Reference# Description Amount
01/20/2030 0000000AA00AAAAA0 WEB ACH PMT - THANK YOU -$500.00
03/01/2030 $20.00 0000 $20.00 $_______.___
JANE SAMPLE ACCOUNT ENDING 0000
TRANSACTIONS - continued
PURCHASES & DEBITS
12/30/2029 0000000BB00BBBBB0 SAMPLE TIRE SHOP SAMPLETOWN ZZ $20.00
FEES
INTEREST CHARGED
Total Fees Charged in 2030 $0.00
INTEREST CHARGE CALCULATION
"""


def test_parses_card_balance_and_flips_signs():
    data = parse_text(STATEMENT).data

    [account] = data.accounts
    assert account.id == "cfna-cc-0000"
    assert account.type is AccountType.CREDIT_CARD
    assert (data.balances[0].date, data.balances[0].balance) == (date(2030, 2, 4), 20.00)

    payment, purchase = data.transactions
    assert (payment.amount, payment.description) == (500.00, "WEB ACH PMT - THANK YOU")
    assert (purchase.amount, purchase.date) == (-20.00, date(2029, 12, 30))
    assert purchase.description == "SAMPLE TIRE SHOP SAMPLETOWN ZZ"


def test_skips_payment_coupon_line():
    assert len(parse_text(STATEMENT).data.transactions) == 2


def test_rejects_rows_that_do_not_match_balance_change():
    broken = STATEMENT.replace("NEW BALANCE $20.00", "NEW BALANCE $99.00")
    with pytest.raises(StatementParseError, match="balance moved"):
        parse_text(broken)


def test_rejects_non_cfna_text():
    with pytest.raises(StatementParseError):
        parse_text("Statement of Account\nEveryDay Checking - 123456789")
