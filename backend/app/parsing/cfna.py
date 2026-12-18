"""CFNA / Credit First N.A. card statements (store-brand cards).

    ACCOUNT ENDING 0000
    Statement Closing Date 02/04/2030 NEW BALANCE $20.00
    Previous Balance $500.00 PAYMENT DUE DATE 03/01/2030
    TRANSACTIONS
    PAYMENTS & CREDITS
    Date Reference# Description Amount
    01/20/2030 0000000AA00AAAAA0 WEB ACH PMT - THANK YOU -$500.00
    03/01/2030 $20.00 0000 $20.00 $_______.___       <- payment coupon, not a row
    PURCHASES & DEBITS
    01/10/2030 0000000BB00BBBBB0 SAMPLE TIRE SHOP SAMPLETOWN ZZ $20.00
    INTEREST CHARGE CALCULATION

Words come out glued together at the default extraction tolerance, so text
is read at x_tolerance=1.5. Amounts are flipped to the holder's view; rows
must add up to New Balance - Previous Balance.
"""

import re
from datetime import datetime
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id
from app.parsing.pdf import pdf_text

INSTITUTION = "CFNA"

_MONEY = r"-?\$[\d,]+\.\d\d"
_LAST4 = re.compile(r"ACCOUNT ENDING (\d{4})\b")
_CLOSING = re.compile(r"Statement Closing Date (\d\d/\d\d/\d{4})")
_NEW = re.compile(rf"NEW BALANCE ({_MONEY})")
_PREVIOUS = re.compile(rf"Previous Balance ({_MONEY})")
_ACTIVITY_START = "TRANSACTIONS"
_ACTIVITY_END = re.compile(r"^(INTEREST CHARGE CALCULATION|Total Fees Charged in)")
# Date, reference number, description, amount. The coupon line ends in "$____" and never matches.
_ROW = re.compile(rf"^(\d\d/\d\d/\d{{4}}) (\S+) (.+?) ({_MONEY})$")


def _money(token: str) -> float:
    return parse_money(token.replace("$", ""))


def parse_text(text: str) -> ParseResult:
    last4, closing_match = _LAST4.search(text), _CLOSING.search(text)
    new, previous = _NEW.search(text), _PREVIOUS.search(text)
    if not (last4 and closing_match and new and previous):
        raise StatementParseError("missing account, closing date or balances; not a CFNA statement?")

    closing = datetime.strptime(closing_match[1], "%m/%d/%Y").date()
    account = Account(
        id=f"cfna-cc-{last4[1]}",
        name="CFNA Card",  # statements print no product name; rename it in data/accounts.json
        institution=INSTITUTION,
        type=AccountType.CREDIT_CARD,
    )

    lines = [" ".join(line.split()) for line in text.splitlines()]
    try:
        start = lines.index(_ACTIVITY_START)
    except ValueError:
        raise StatementParseError("no TRANSACTIONS section") from None

    rows = []  # bank view: charges +, credits -
    for line in lines[start + 1 :]:
        if _ACTIVITY_END.match(line):
            break
        if m := _ROW.match(line):
            rows.append((datetime.strptime(m[1], "%m/%d/%Y").date(), m[3], _money(m[4])))

    previous_balance, new_balance = _money(previous[1]), _money(new[1])
    charged = round(sum(amount for _, _, amount in rows), 2)
    moved = round(new_balance - previous_balance, 2)
    if abs(charged - moved) > 0.005:
        raise StatementParseError(f"rows total {charged:.2f}, but balance moved {moved:.2f}")

    transactions = [
        Transaction(
            id=transaction_id(account.id, day, description, round(-amount, 2), seq),
            account_id=account.id,
            date=day,
            description=description,
            amount=round(-amount, 2),
        )
        for seq, (day, description, amount) in enumerate(rows)
    ]
    return ParseResult(
        data=FinanceData(
            accounts=[account],
            balances=[BalanceSnapshot(account_id=account.id, date=closing, balance=new_balance)],
            transactions=transactions,
        )
    )


class CfnaParser:
    name = "cfna"
    folder = "CreditCardStatements/CFNA Firestone"
    patterns = ("*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_text(pdf_text(path, x_tolerance=1.5))
