"""Venmo parser tests. All data is made up; this repo is public."""

import csv
import io
from datetime import date
from pathlib import Path

import pytest

from app.models import AccountType
from app.parsing.base import StatementParseError
from app.parsing.venmo import closing_date, parse_rows

HEADER = ["", "ID", "Datetime", "Type", "Status", "Note", "From", "To", "Amount (total)", "Amount (fee)",
          "Funding Source", "Destination", "Beginning Balance", "Ending Balance"]


def row(**cells: str) -> list[str]:
    return [cells.get(col.replace(" ", "_").replace("(", "").replace(")", ""), "") for col in HEADER]


def statement(end_balance: str = "$25.00", extra: tuple[list[str], ...] = ()) -> list[list[str]]:
    lines = [
        ["Account Statement - (@jane-sample)"],
        ["Account Activity"],
        HEADER,
        row(Beginning_Balance="$10.00"),
        row(ID="1", Datetime="2030-01-05T12:00:00", Status="Complete", Note="Dinner",
            From="Jane Sample", To="Sam Example", Amount_total="- $5.00"),
        row(ID="2", Datetime="2030-01-06T12:00:00", Status="Complete", Note="Rent share",
            From="Sam Example", To="Jane Sample", Amount_total="+ $20.00", Destination="Venmo balance"),
        row(ID="3", Datetime="2030-01-07T12:00:00", Status="Complete", Note="Gift",
            From="Jane Sample", To="Sam Example", Amount_total="- $9.00", Funding_Source="Visa *0000"),
        *extra,
        row(Ending_Balance=end_balance),
    ]
    # Round-trip through CSV like the real file.
    buf = io.StringIO()
    csv.writer(buf).writerows(lines)
    return list(csv.reader(io.StringIO(buf.getvalue())))


def test_balance_payments_become_transactions_from_the_holders_view():
    data = parse_rows(statement(), closing=date(2030, 1, 31)).data
    [account] = data.accounts
    assert (account.id, account.type) == ("venmo", AccountType.CHECKING)
    assert [(b.date, b.balance) for b in data.balances] == [(date(2030, 1, 31), 25.00)]
    assert [(t.date, t.description, t.amount) for t in data.transactions] == [
        (date(2030, 1, 5), "Venmo Sam Example: Dinner", -5.00),
        (date(2030, 1, 6), "Venmo Sam Example: Rent share", 20.00),
    ]


def test_card_funded_payment_is_left_to_the_card_statement():
    descriptions = [t.description for t in parse_rows(statement(), closing=date(2030, 1, 31)).data.transactions]
    assert not any("Gift" in d for d in descriptions)


def test_charges_name_the_other_person():
    extra = (
        row(ID="4", Datetime="2030-01-08T12:00:00", Type="Charge", Status="Complete", Note="Tickets",
            From="Sam Example", To="Jane Sample", Amount_total="- $6.00", Funding_Source="Venmo balance"),
        row(ID="5", Datetime="2030-01-09T12:00:00", Type="Charge", Status="Complete", Note="Snacks",
            From="Jane Sample", To="Sam Example", Amount_total="+ $4.00", Destination="Venmo balance"),
    )
    transactions = parse_rows(statement("$23.00", extra), closing=date(2030, 1, 31)).data.transactions
    assert [(t.description, t.amount) for t in transactions[2:]] == [
        ("Venmo Sam Example: Tickets", -6.00),
        ("Venmo Sam Example: Snacks", 4.00),
    ]


def test_moving_money_to_and_from_the_bank_changes_the_balance():
    extra = (
        row(ID="4", Datetime="2030-01-08T12:00:00", Type="Standard Transfer", Status="Issued",
            Amount_total="- $8.00", Destination="SAMPLE BANK *0000"),
        row(ID="5", Datetime="2030-01-09T12:00:00", Type="Add Funds", Status="Complete",
            Amount_total="+ $3.00", Funding_Source="SAMPLE BANK *0000"),
    )
    transactions = parse_rows(statement("$20.00", extra), closing=date(2030, 1, 31)).data.transactions
    assert [(t.description, t.amount) for t in transactions[2:]] == [
        ("Venmo transfer to bank", -8.00),
        ("Venmo transfer from bank", 3.00),
    ]


def test_instant_transfer_fee_is_its_own_transaction():
    extra = (
        row(ID="4", Datetime="2030-01-08T12:00:00", Type="Instant Add Funds", Status="Complete",
            Amount_total="+ $30.00", Funding_Source="Visa *0000"),
        row(ID="5", Datetime="2030-01-09T12:00:00", Type="Instant Transfer", Status="Complete",
            Amount_total="- $40.00", Amount_fee="- $0.70", Destination="SAMPLE BANK *0000"),
    )
    transactions = parse_rows(statement("$15.00", extra), closing=date(2030, 1, 31)).data.transactions
    assert [(t.description, t.amount) for t in transactions[2:]] == [
        ("Venmo transfer from bank", 30.00),
        ("Venmo transfer to bank", -39.30),
        ("Venmo transfer fee", -0.70),
    ]


def test_payout_from_a_card_into_the_balance_counts():
    payout = row(ID="4", Datetime="2030-01-08T12:00:00", Type="Card Payment", Status="Complete", Note="Payout",
                 From="Card Payment", To="Jane Sample", Amount_total="+ $7.00",
                 Funding_Source="Card Payment", Destination="Venmo balance")
    transactions = parse_rows(statement("$32.00", (payout,)), closing=date(2030, 1, 31)).data.transactions
    assert (transactions[-1].description, transactions[-1].amount) == ("Venmo Card Payment: Payout", 7.00)


def test_rejects_rows_that_do_not_match_the_balance():
    with pytest.raises(StatementParseError, match="balance moved"):
        parse_rows(statement(end_balance="$99.00"), closing=date(2030, 1, 31))


def test_closing_date_is_month_end_or_the_day_it_was_downloaded():
    assert closing_date(Path("VenmoStatement_Feb_2030.csv"), downloaded=date(2030, 6, 1)) == date(2030, 2, 28)
    assert closing_date(Path("VenmoStatement_February_2030.csv"), downloaded=date(2030, 6, 1)) == date(2030, 2, 28)
    assert closing_date(Path("VenmoStatement_Jun_2030.csv"), downloaded=date(2030, 6, 10)) == date(2030, 6, 10)


def test_rejects_other_files():
    with pytest.raises(StatementParseError):
        parse_rows([["Date", "Description", "Amount"]], closing=date(2030, 1, 31))
