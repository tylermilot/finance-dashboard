"""Navy Federal card export tests. All data is made up; this repo is public."""

from datetime import date

import pytest

from app.models import AccountType
from app.parsing.base import StatementParseError
from app.parsing.navy_federal_card import parse_words

# Column x positions like the real export's header.
X = {"posted": 76, "date": 120, "Type": 180, "Description": 245, "Category": 376, "Amount": 448, "card": 500}


def word(text: str, x: float, top: float) -> dict:
    return {"text": text, "x0": x, "top": top}


def header(top: float) -> list[dict]:
    return [
        word("Posting", 79, top), word("Transaction", 122, top), word("Card", 497, top),
        word("Type", 180, top + 7), word("Description", 245, top + 7), word("Category", 376, top + 7),
        word("Amount", 448, top + 7), word("Date", 79, top + 14), word("Date", 122, top + 14), word("Ending", 489, top + 14),
    ]


def row(top: float, posted: str, day: str, desc: list[str], cat: list[str], amount: str) -> list[dict]:
    words = [word(posted, X["posted"], top), word(day, X["date"], top), word("Purchase", X["Type"], top)]
    words += [word(t, X["Description"] + 30 * i, top) for i, t in enumerate(desc)]
    words += [word(t, X["Category"] + 40 * i, top) for i, t in enumerate(cat)]
    words += [word(amount, X["Amount"] + 2, top), word("0000", X["card"], top)]
    return words


PAGE_1 = header(100) + [
    *row(130, "4/3/30", "4/2/30", ["SAMPLE", "STORE"], ["Clothing/Shoes"], "-$25.00"),
    *row(150, "2/5/30", "2/4/30", ["SAMPLE", "MARKET", "__"], ["General"], "-$10.00"),
    word("Merchandise", X["Category"], 157),  # wrapped category cell
    word("SAMPLETOWN", X["Description"], 158), word("ZZ", X["Description"] + 70, 158),
    word("-", X["Description"] + 90, 158), word("0000", X["Description"] + 100, 158),
]
PAGE_2 = header(100) + [
    *row(130, "1/2/30", "12/30/29", ["SAMPLE", "FEE"], ["Service", "Charges"], "-$5.00"),
    word("/Fees", X["Category"], 137),
    *row(150, "1/1/30", "12/29/29", ["SAMPLE", "SHOP"], ["__"], "-$1.00"),
]


def test_parses_rows_across_pages_without_balances():
    data = parse_words([PAGE_1, PAGE_2]).data
    [account] = data.accounts
    assert account.id == "nfcu-cc-0000"
    assert account.type is AccountType.CREDIT_CARD
    assert data.balances == []
    assert [t.amount for t in data.transactions] == [-25.00, -10.00, -5.00, -1.00]
    assert data.transactions[2].date == date(2029, 12, 30)


def test_splits_description_and_category_by_column_and_joins_wrapped_cells():
    store, market, fee, shop = parse_words([PAGE_1, PAGE_2]).data.transactions
    assert (store.description, store.bank_category) == ("SAMPLE STORE", "Clothing/Shoes")
    assert (market.description, market.bank_category) == ("SAMPLE MARKET SAMPLETOWN ZZ", "General Merchandise")
    assert fee.bank_category == "Service Charges/Fees"
    assert shop.bank_category is None


def test_rejects_pages_without_the_table_header():
    with pytest.raises(StatementParseError):
        parse_words([[word("Statement", 10, 10)]])
