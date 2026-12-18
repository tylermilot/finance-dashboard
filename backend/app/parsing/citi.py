"""Citi credit card statements (e.g. Costco Anywhere Visa).

    Costco Anywhere Visa Card by Citi
    Account number ending in: 0000
    New balance as of 02/04/30: $20.00
    Previous balance $500.00
    New balance $20.00
    ...
    Sale Post
    Date Date Description Amount
    Payments, Credits and Adjustments
    01/20 AUTOPAY 0000000000AUTOPAY AUTO-PMT -$500.00     <- one date only
    Standard Purchases
    01/10 01/10 SAMPLE GROCERY SAMPLETOWN ZZ $15.00
    01/12 Sample Museum Tokyo JP                      <- foreign: amount on next line
    1,000 JAPANESE YEN $5.00
    2030 totals year-to-date

Lines can run into the rewards box printed beside the table, so text after
a row's amount is ignored. Amounts are flipped to the holder's view; rows
must add up to New balance - Previous balance.
"""

import re
from datetime import date, datetime
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id
from app.parsing.pdf import pdf_text

INSTITUTION = "Citi"

_MONEY = r"-?\$[\d,]+\.\d\d"
_LAST4 = re.compile(r"ending in:? (\d{4})\b")
_CLOSING = re.compile(r"New balance as of (\d\d/\d\d/\d\d):")
_PREVIOUS = re.compile(rf"^Previous balance ({_MONEY})", re.M)
_NEW = re.compile(rf"^New balance ({_MONEY})", re.M)
# "Costco Anywhere Visa® Card by Citi" (the ® may extract as any odd character)
_PRODUCT = re.compile(r"([A-Z][A-Za-z ]+?)[^\w\s]? Card by Citi")
_TABLE_HEADER = "Date Date Description Amount"
_ACTIVITY_END = re.compile(r"totals year-to-date", re.I)
_DATED = re.compile(r"^(\d\d)/(\d\d) (?:\d\d/\d\d )?(.*)$")
# Description, then the amount; anything after it is the rewards box beside the table.
_WITH_AMOUNT = re.compile(rf"^(.*?) ?({_MONEY})(?: .*)?$")


def _money(token: str) -> float:
    return parse_money(token.replace("$", ""))


def parse_text(text: str) -> ParseResult:
    last4, closing_match = _LAST4.search(text), _CLOSING.search(text)
    previous, new = _PREVIOUS.search(text), _NEW.search(text)
    if not (last4 and closing_match and previous and new):
        raise StatementParseError("missing account, closing date or balances; not a Citi card statement?")

    closing = datetime.strptime(closing_match[1], "%m/%d/%y").date()
    product = _PRODUCT.search(text)
    account = Account(
        id=f"citi-cc-{last4[1]}",
        name=product[1].strip() if product else "Citi Card",
        institution=INSTITUTION,
        type=AccountType.CREDIT_CARD,
    )

    def resolve(month: int, day: int) -> date:
        candidate = date(closing.year, month, day)
        return candidate if candidate <= closing else date(closing.year - 1, month, day)

    lines = [" ".join(line.split()) for line in text.splitlines()]
    try:
        start = lines.index(_TABLE_HEADER)
    except ValueError:
        raise StatementParseError("no transactions table") from None

    rows: list[tuple[date, str, float]] = []  # bank view: charges +, credits -
    pending: tuple[date, str] | None = None  # dated line whose amount is on the next line
    for line in lines[start + 1 :]:
        if _ACTIVITY_END.search(line):
            break
        dated = _DATED.match(line)
        if dated:
            day, rest = resolve(int(dated[1]), int(dated[2])), dated[3]
            pending = None
            if m := _WITH_AMOUNT.match(rest):
                rows.append((day, m[1], _money(m[2])))
            else:
                pending = (day, rest)
        elif pending and (m := _WITH_AMOUNT.match(line)):
            rows.append((pending[0], pending[1], _money(m[2])))
            pending = None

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


class CitiParser:
    name = "citi"
    folder = "CreditCardStatements/Citi Bank Costco"
    patterns = ("*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_text(pdf_text(path))
