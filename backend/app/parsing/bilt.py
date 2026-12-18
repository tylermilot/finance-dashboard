"""Bilt card statements serviced by Cardless (Bilt Card 2.0: Blue, Obsidian, ...).

    Jane Sample Bilt Blue Card
    Jan 5 - Feb 4, 2030
    New balance as of Feb 4, 2030 Balance breakdown
    $20.00 Previous balance $500.00
    ...
    Payments and credits
    Date Description Amount
    Jan 20, 2030 AUTOPAY PAYMENT -$500.00
    Transactions
    Date Description Amount
    Jan 10, 2030 SAMPLE GROCERY 1 MAIN ST $20.00
    SAMPLETOWN 00000 ZZ USA                     <- address, ends in a country code
    Total new charges in this period $20.00

There is no card number on the statement, so the account id comes from the
product name. Amounts are flipped to the holder's view; rows must add up to
New balance - Previous balance.
"""

import re
from datetime import datetime
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id
from app.parsing.pdf import pdf_text

INSTITUTION = "Bilt"

_MON = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
_DATE = rf"{_MON} \d\d?, \d{{4}}"
_PRODUCT = re.compile(r"\b(Bilt \w+ Card)\b")
_NEW_AS_OF = re.compile(rf"New balance as of ({_DATE})")
_NEW_AMOUNT = re.compile(r"New balance as of .*\n(-?\$[\d,]+\.\d\d)")
_PREVIOUS = re.compile(r"Previous balance (-?\$[\d,]+\.\d\d)")
_TABLE_HEADER = "Date Description Amount"
_ROW = re.compile(rf"^({_DATE}) (.+?) (-?\$[\d,]+\.\d\d)$")
# An address continuation line ends with a 3-letter country code (USA, SGP, GBR...).
_ADDRESS_LINE = re.compile(r"^[^$]*\b[A-Z]{3}$")


def _money(token: str) -> float:
    return parse_money(token.replace("$", ""))


def _date(token: str):
    return datetime.strptime(token, "%b %d, %Y").date()


def parse_text(text: str) -> ParseResult:
    product, as_of = _PRODUCT.search(text), _NEW_AS_OF.search(text)
    new, previous = _NEW_AMOUNT.search(text), _PREVIOUS.search(text)
    if not (product and as_of and new and previous):
        raise StatementParseError("missing product, closing date or balances; not a Bilt statement?")

    closing = _date(as_of[1])
    name = product[1].removeprefix("Bilt ").strip()  # "Blue Card"
    account = Account(
        id="bilt-cc-" + name.lower().replace(" ", "-"),
        name=product[1],
        institution=INSTITUTION,
        type=AccountType.CREDIT_CARD,
    )

    rows: list[list] = []  # [date, description, bank-view amount]
    can_continue = False
    # The summary has date-led lines too ("<due date> Credit limit $X"); rows only
    # start at the first transaction table.
    in_tables = False
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if line == _TABLE_HEADER:
            in_tables = True
            continue
        if not in_tables:
            continue
        if m := _ROW.match(line):
            rows.append([_date(m[1]), m[2], _money(m[3])])
            can_continue = True
            continue
        if can_continue and _ADDRESS_LINE.match(line):
            rows[-1][1] += f" {line}"
        can_continue = False

    previous_balance, new_balance = _money(previous[1]), _money(new[1])
    charged = round(sum(r[2] for r in rows), 2)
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


class BiltParser:
    name = "bilt"
    folder = "CreditCardStatements/Bilt Blue Card"
    patterns = ("*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_text(pdf_text(path))
