"""Navy Federal credit card transaction export (transactions.pdf from digital banking).

Not a statement: a table with no balances.

    Posting  Transaction  Type      Description          Category        Amount    Card
    Date     Date                                                                  Ending
    4/3/30   4/2/30       Purchase  Sample Store         Clothing/Shoes  -$25.00   0000
    2/5/30   2/4/30       Purchase  Sample Marketplace   General         -$10.00   0000
                                                         Merchandise                     <- wrapped cell

Description and Category are both free text, so words are split into columns
by their x position under the header. Amounts are already from the holder's
view (purchases negative). The bank's category is kept as a hint for
categorization. With no balance, the card does not count toward net worth.
"""

import re
from datetime import date, datetime
from pathlib import Path

from app.models import Account, AccountType, FinanceData, Transaction
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id
from app.parsing.pdf import pdf_words

INSTITUTION = "Navy Federal"

_DATE = re.compile(r"^\d\d?/\d\d?/\d\d$")
_MONEY = re.compile(r"^[+-]?\$[\d,]+\.\d\d$")
_LAST4 = re.compile(r"^\d{4}$")
_COLUMNS = ("Type", "Description", "Category", "Amount")
_LINE_TOLERANCE = 3  # points; words this close vertically are on one line
_COLUMN_SLACK = 4  # points; cells may start slightly left of their header


def _lines(words: list[dict]) -> list[list[dict]]:
    lines: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if lines and abs(lines[-1][0]["top"] - word["top"]) <= _LINE_TOLERANCE:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def _clean_description(text: str) -> str:
    text = text.replace(" __", " ").replace("__", "")
    text = re.sub(r"\s*-\s*\d{4}$", "", text)  # the export repeats "- <card ending>" at the end
    return " ".join(text.split())


def _clean_category(words: list[str]) -> str | None:
    text = " ".join(w for w in words if w != "__").replace(" /", "/")
    return text or None


def parse_words(pages: list[list[dict]]) -> ParseResult:
    """pages: per page, words as {'text', 'x0', 'top'} (pdfplumber extract_words)."""
    rows: list[dict] = []
    seen_header = False
    for words in pages:
        header = {w["text"]: w["x0"] for w in words if w["text"] in _COLUMNS}
        if not all(c in header for c in _COLUMNS):
            continue
        seen_header = True
        bounds = [(name, header[name] - _COLUMN_SLACK) for name in _COLUMNS]

        def column(x0: float) -> str:
            name = "Dates"
            for col, start in bounds:
                if x0 >= start:
                    name = col
            return name

        for line in _lines(words):
            first = line[0]["text"]
            if len(line) >= 2 and _DATE.match(first) and _DATE.match(line[1]["text"]):
                rows.append({"posted": first, "date": line[1]["text"], "Description": [], "Category": [], "amount": None, "card": None})
                cells = line[2:]
            elif rows and not any(w["text"] in _COLUMNS for w in line):
                cells = line  # wrapped Description/Category text
            else:
                continue
            for w in cells:
                col = column(w["x0"])
                if col == "Amount" and _MONEY.match(w["text"]) and rows[-1]["amount"] is None:
                    rows[-1]["amount"] = w["text"]
                elif col == "Amount" and _LAST4.match(w["text"]):
                    rows[-1]["card"] = w["text"]
                elif col in ("Description", "Category"):
                    rows[-1][col].append(w["text"])

    if not seen_header:
        raise StatementParseError("no transaction table header; not a Navy Federal card export?")
    if not rows:
        raise StatementParseError("no transactions found")
    missing = [r["date"] for r in rows if r["amount"] is None or r["card"] is None]
    if missing:
        raise StatementParseError(f"{len(missing)} rows without an amount or card ending (first: {missing[0]})")

    cards = {r["card"] for r in rows}
    accounts = {
        card: Account(id=f"nfcu-cc-{card}", name="Navy Federal Card", institution=INSTITUTION, type=AccountType.CREDIT_CARD)
        for card in sorted(cards)
    }
    transactions = []
    for seq, r in enumerate(rows):
        account_id = accounts[r["card"]].id
        day: date = datetime.strptime(r["date"], "%m/%d/%y").date()
        description = _clean_description(" ".join(r["Description"]))
        amount = round(parse_money(r["amount"].replace("$", "")), 2)
        transactions.append(
            Transaction(
                id=transaction_id(account_id, day, description, amount, seq),
                account_id=account_id,
                date=day,
                description=description,
                amount=amount,
                bank_category=_clean_category(r["Category"]),
            )
        )
    return ParseResult(data=FinanceData(accounts=list(accounts.values()), transactions=transactions))


class NavyFederalCardParser:
    name = "navy_federal_card"
    folder = "CreditCardStatements/Navy Federal Cash Rewards"
    patterns = ("*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_words(pdf_words(path))
