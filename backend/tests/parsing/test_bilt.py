"""Bilt (Cardless) parser tests. All statement text is made up; this repo is public."""

from datetime import date

import pytest

from app.models import AccountType
from app.parsing.base import StatementParseError
from app.parsing.bilt import parse_text

STATEMENT = """Jane Sample Bilt Sample Card
jane@example.com Jan 5 - Feb 4, 2030
New balance as of Feb 4, 2030 Balance breakdown
$20.00 Previous balance $500.00
Payments and credits -$505.00
Purchases (Including New Card Purchases) $25.00
Payment due by Account summary
Mar 1, 2030 Credit limit $9,000.00
Available credit $8,980.00
Page 1 of 3
Jane Sample Bilt Sample Card
Payments and credits
Date Description Amount
Jan 20, 2030 AUTOPAY PAYMENT -$500.00
Jan 22, 2030 MERCHANDISE RETURN -$5.00
Total payments and credits in this period -$505.00
Transactions
Date Description Amount
Jan 10, 2030 SAMPLE GROCERY 1 MAIN ST $20.00
SAMPLETOWN 00000 ZZ USA
Jan 11, 2030 example.app Some Road London AB1 2CD GBRGBR $5.00
Sample servicer footer text, not a bank. Page 2 of 3
Total new charges in this period $25.00
Fees
Date Description Amount
- $0.00
Total fees charged in this period $0.00
"""


def test_parses_card_balance_and_flips_signs():
    data = parse_text(STATEMENT).data

    [account] = data.accounts
    assert account.id == "bilt-cc-sample-card"
    assert account.name == "Bilt Sample Card"
    assert account.type is AccountType.CREDIT_CARD
    assert (data.balances[0].date, data.balances[0].balance) == (date(2030, 2, 4), 20.00)
    assert [t.amount for t in data.transactions] == [500.00, 5.00, -20.00, -5.00]


def test_ignores_summary_lines_that_start_with_a_date():
    descriptions = [t.description for t in parse_text(STATEMENT).data.transactions]
    assert not any("Credit limit" in d for d in descriptions)


def test_joins_address_line_but_not_footer():
    _, _, grocery, app_charge = parse_text(STATEMENT).data.transactions
    assert grocery.description == "SAMPLE GROCERY 1 MAIN ST SAMPLETOWN 00000 ZZ USA"
    assert grocery.date == date(2030, 1, 10)
    assert app_charge.description == "example.app Some Road London AB1 2CD GBRGBR"


def test_rejects_rows_that_do_not_match_balance_change():
    broken = STATEMENT.replace("$20.00 Previous balance", "$99.00 Previous balance")
    with pytest.raises(StatementParseError, match="balance moved"):
        parse_text(broken)


def test_rejects_non_bilt_text():
    with pytest.raises(StatementParseError):
        parse_text("Statement of Account\nSample Checking - 123456789")
