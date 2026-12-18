"""Capital One credit card statements (Savor, SavorOne, ...).

    Savor Credit Card | World Elite Mastercard ending in 0000
    Jan 05, 2030 - Feb 04, 2030 | 31 days in Billing Cycle
    Previous Balance $500.00
    New Balance = $20.00
    ...
    Transactions
    JANE SAMPLE #0000: Payments, Credits and Adjustments
    Trans Date Post Date Description Amount
    Jan 20 Jan 21 CAPITAL ONE AUTOPAY PYMT - $500.00
    JANE SAMPLE #0000: Transactions
    Trans Date Post Date Description Amount
    Jan 10 Jan 11 SAMPLE GROCERY SAMPLETOWN $20.00
    ...
    Interest Charge on Purchases $0.00
    Totals Year-to-Date

Rows are from the bank's view (charges +, payments "- $"); we flip them to
the holder's view. Interest has no date row, so non-zero interest becomes a
transaction on the closing date. Rows plus interest must add up to
New Balance - Previous Balance.
"""

import re
from datetime import date, datetime
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id
from app.parsing.pdf import pdf_text

INSTITUTION = "Capital One"

_MON = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
_CARD = re.compile(r"^(?P<product>.+?) Credit Card \| .*ending in (?P<last4>\d{4})$", re.M)
_PERIOD = re.compile(rf"^{_MON} \d\d?, \d{{4}} - (?P<closing>{_MON} \d\d?, \d{{4}})", re.M)
_PREVIOUS = re.compile(r"Previous Balance (-?\$[\d,]+\.\d\d)")
_NEW = re.compile(r"New Balance = (-?\$[\d,]+\.\d\d)")
_ROW = re.compile(rf"^(?P<trans>{_MON} \d\d?) {_MON} \d\d? (?P<desc>.+?) (?P<sign>- )?\$(?P<amount>[\d,]+\.\d\d)$")
_INTEREST = re.compile(r"^(?P<desc>Interest Charge on .+?) \$(?P<amount>[\d,]+\.\d\d)$")
_ACTIVITY_START = "Transactions"
_ACTIVITY_END = "Totals Year-to-Date"


def _money(token: str) -> float:
    return parse_money(token.replace("$", ""))


def parse_text(text: str) -> ParseResult:
    card, period = _CARD.search(text), _PERIOD.search(text)
    previous, new = _PREVIOUS.search(text), _NEW.search(text)
    if not (card and period and previous and new):
        raise StatementParseError("missing card, period or balances; not a Capital One statement?")

    closing = datetime.strptime(period["closing"], "%b %d, %Y").date()
    account = Account(
        id=f"capitalone-cc-{card['last4']}",
        name=card["product"].strip(),
        institution=INSTITUTION,
        type=AccountType.CREDIT_CARD,
    )

    def resolve(month_day: str) -> date:
        # Rows print "Mon DD"; anything after the closing date is from last year.
        candidate = datetime.strptime(f"{month_day} {closing.year}", "%b %d %Y").date()
        return candidate if candidate <= closing else candidate.replace(year=closing.year - 1)

    lines = [" ".join(line.split()) for line in text.splitlines()]
    try:
        start = lines.index(_ACTIVITY_START)
    except ValueError:
        raise StatementParseError("no Transactions section") from None

    rows: list[tuple[date, str, float]] = []  # bank view: charges +, credits -
    for line in lines[start:]:
        if line.startswith(_ACTIVITY_END):
            break
        if m := _ROW.match(line):
            amount = parse_money(m["amount"])
            rows.append((resolve(m["trans"]), m["desc"], -amount if m["sign"] else amount))
        elif (m := _INTEREST.match(line)) and parse_money(m["amount"]) != 0:
            rows.append((closing, m["desc"], parse_money(m["amount"])))

    previous_balance, new_balance = _money(previous[1]), _money(new[1])
    charged = round(sum(amount for _, _, amount in rows), 2)
    moved = round(new_balance - previous_balance, 2)
    if abs(charged - moved) > 0.005:
        raise StatementParseError(f"rows total {charged:.2f}, but balance moved {moved:.2f}")

    transactions = [
        Transaction(
            id=transaction_id(account.id, day, description, -amount, seq),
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


class CapitalOneParser:
    name = "capital_one"
    folder = "CreditCardStatements/Capital One Savor"
    patterns = ("*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_text(pdf_text(path))
