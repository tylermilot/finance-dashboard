"""Wells Fargo card parser tests. All statement text is made up; this repo is public."""

from datetime import date

import pytest

from app.parsing.base import StatementParseError
from app.parsing.wells_fargo import parse_text

CLASSIC = """Account Number Ending in 1111 24-Hour Customer Service: 1-800-000-0000
Billing Cycle 12/05/2029 to 01/04/2030
Summary of Account Activity Payment Information
Previous Balance $ 500.00 New Balance $ 1,020.00
Payments -$ 500.00 Minimum Payment Due $ 25.00
New Balance $1,020.00
Statement Closing Date 01/04/2030
Sample Bilt rewards notice
Transaction Summary
Trans Date Post Date Reference Number Description of Transaction or Credit Amount
12/20 12/20 1111111 22222AAAA0000BBBB SAMPLE RENT SAMPLETOWN ZZ $1,000.00
01/02 01/02 3333333 44444CCCC1111DDDD AMAZON.COM*AB12CD34 SAMPLETOWN ZZ $20.00
01/03 01/03 F000000AA00CHGDDA AUTOMATIC PAYMENT - THANK YOU $500.00-
Fees Charged
TOTAL FEES FOR THIS PERIOD $0.00
Interest Charged
01/04 01/04 Interest Charge on Purchases $0.00
TOTAL INTEREST FOR THIS PERIOD $0.00
2030 Totals Year-to-Date
BiltProtect Summary
01/03 01/03 IGNORED ROW AFTER TOTALS $99.00
"""

CURRENT = """WELLS FARGO AUTOGRAPH VISA SIGNATURE CARD
Account ending in 2222
Statement Period 01/05/2030 to 02/04/2030
Previous Balance $1,020.00 Total Credit Limit $10,000
= New Balance -$5.00
Transactions
Card Trans Post Reference Number Description Credits Charges
01/20 01/20 F000000AA00CHGDDA AUTOMATIC PAYMENT - THANK YOU 1,020.00 CR
1111 01/21 01/21 22222AAAA0000EEEE SAMPLE RENT SAMPLETOWN ZZ 10.00
2222 01/22 01/22 33333BBBB1111FFFF EXAMPLE REFUND SAMPLETOWN ZZ 20.00 CR
Interest Charged
INTEREST CHARGE ON PURCHASES 5.00
INTEREST CHARGE ON CASH ADVANCES 0.00
2030 Totals Year-to-Date
"""


def test_classic_layout():
    data = parse_text(CLASSIC).data
    [account] = data.accounts
    assert account.id == "wellsfargo-cc-1111"
    assert account.name == "Bilt Mastercard"
    assert (data.balances[0].date, data.balances[0].balance) == (date(2030, 1, 4), 1020.00)

    rent, amazon, payment = data.transactions
    assert [t.amount for t in data.transactions] == [-1000.00, -20.00, 500.00]
    assert rent.date == date(2029, 12, 20)
    # Reference numbers are stripped; merchant ids with '.' or '*' are kept.
    assert rent.description == "SAMPLE RENT SAMPLETOWN ZZ"
    assert amazon.description == "AMAZON.COM*AB12CD34 SAMPLETOWN ZZ"
    assert payment.description == "AUTOMATIC PAYMENT - THANK YOU"


def test_current_layout_uses_credit_marks_and_undated_interest():
    data = parse_text(CURRENT).data
    [account] = data.accounts
    assert account.id == "wellsfargo-cc-2222"
    assert account.name == "Autograph"
    assert (data.balances[0].date, data.balances[0].balance) == (date(2030, 2, 4), -5.00)

    assert [t.amount for t in data.transactions] == [1020.00, -10.00, 20.00, -5.00]
    assert data.transactions[1].description == "SAMPLE RENT SAMPLETOWN ZZ"
    interest = data.transactions[-1]
    assert (interest.date, interest.description) == (date(2030, 2, 4), "Interest charge on purchases")


def test_rejects_rows_that_do_not_match_balance_change():
    broken = CURRENT.replace("1,020.00 CR", "1,020.00")
    with pytest.raises(StatementParseError, match="balance moved"):
        parse_text(broken)


def test_rejects_non_wells_fargo_text():
    with pytest.raises(StatementParseError):
        parse_text("Statement of Account\nEveryDay Checking - 123456789")
