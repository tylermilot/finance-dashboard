"""Chase credit card statements (*-statements-NNNN-.pdf): Sapphire, Southwest, etc.

    ACCOUNT SUMMARY
    Account Number: XXXX XXXX XXXX 0000
    Previous Balance $500.00
    New Balance $20.00
    Opening/Closing Date 01/05/30 - 02/04/30
    ...
    PAYMENTS AND OTHER CREDITS
    01/20 AUTOMATIC PAYMENT - THANK YOU -500.00
    PURCHASE
    01/10 SOME CAFE TOKYO 20.00
    01/12 JAPANESE YEN                           <- foreign currency detail, no amount
    3,000 X 0.006666667 (EXCHG RATE)
    ...
    2026 Totals Year-to-Date

Statement amounts are from the bank's view (purchases +, payments -). We
flip them to the holder's view: a purchase is money out (negative).
The rows must add up to New Balance - Previous Balance.
"""

import re
from datetime import date
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id
from app.parsing.pdf import pdf_text

INSTITUTION = "Chase"

# Older statements print the full card number; only the last 4 digits are kept.
_ACCOUNT = re.compile(r"Account Number: (?:XXXX|\d{4}) (?:XXXX|\d{4}) (?:XXXX|\d{4}) (\d{4})")
_PERIOD = re.compile(r"Opening/Closing Date (\d\d)/(\d\d)/(\d\d) - (\d\d)/(\d\d)/(\d\d)")
_PREVIOUS = re.compile(r"^Previous Balance (-?\$-?[\d,]+\.\d\d)", re.M)
_NEW = re.compile(r"^New Balance (-?\$-?[\d,]+\.\d\d)", re.M)
_SECTIONS = (
    "PAYMENTS AND OTHER CREDITS",
    "PURCHASE",
    "PURCHASES",
    "FEES CHARGED",
    "INTEREST CHARGED",
    "CASH ADVANCES",
    "BALANCE TRANSFERS",
    "ACCOUNT ACTIVITY",
)
_ACTIVITY_END = "Totals Year-to-Date"
_ROW = re.compile(r"^(\d\d)/(\d\d) (.+?) (-?[\d,]*\.\d\d)$")

_CARD_NAMES = (("Southwest", "Southwest Rapid Rewards"), ("Sapphire", "Sapphire Preferred"))


def _money(token: str) -> float:
    return parse_money(token.replace("$", ""))


def _card_name(text: str) -> str:
    for marker, name in _CARD_NAMES:
        if marker in text:
            return name
    return "Credit Card"


def parse_text(text: str) -> ParseResult:
    account_match = _ACCOUNT.search(text)
    period = _PERIOD.search(text)
    previous = _PREVIOUS.search(text)
    new = _NEW.search(text)
    if not (account_match and period and previous and new):
        raise StatementParseError("missing account number, period or balances; not a Chase card statement?")

    closing = date(2000 + int(period[6]), int(period[4]), int(period[5]))
    account = Account(
        id=f"chase-cc-{account_match[1]}",
        name=_card_name(text),
        institution=INSTITUTION,
        type=AccountType.CREDIT_CARD,
    )

    def resolve(month: int, day: int) -> date:
        # Rows print MM/DD; anything after the closing date is from last year.
        candidate = date(closing.year, month, day)
        return candidate if candidate <= closing else date(closing.year - 1, month, day)

    lines = [" ".join(line.split()) for line in text.splitlines()]
    start = next((i for i, line in enumerate(lines) if line.startswith(_SECTIONS)), None)
    if start is None:
        raise StatementParseError("no account activity section")

    rows: list[tuple[date, str, float]] = []
    for line in lines[start:]:
        if _ACTIVITY_END in line:
            break
        m = _ROW.match(line)
        if m:
            rows.append((resolve(int(m[1]), int(m[2])), m[3], parse_money(m[4])))

    previous_balance, new_balance = _money(previous[1]), _money(new[1])
    charged = round(sum(amount for _, _, amount in rows), 2)
    if abs(charged - round(new_balance - previous_balance, 2)) > 0.005:
        raise StatementParseError(
            f"rows total {charged:.2f}, but balance moved {new_balance - previous_balance:.2f}"
        )

    transactions = []
    for seq, (day, description, statement_amount) in enumerate(rows):
        amount = round(-statement_amount, 2)
        transactions.append(
            Transaction(
                id=transaction_id(account.id, day, description, amount, seq),
                account_id=account.id,
                date=day,
                description=description,
                amount=amount,
            )
        )

    return ParseResult(
        data=FinanceData(
            accounts=[account],
            balances=[BalanceSnapshot(account_id=account.id, date=closing, balance=new_balance)],
            transactions=transactions,
        )
    )


class ChaseParser:
    name = "chase"
    folder = "CreditCardStatements"
    patterns = ("*-statements-*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_text(pdf_text(path))
