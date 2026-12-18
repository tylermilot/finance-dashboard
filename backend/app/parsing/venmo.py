"""Venmo monthly statements (VenmoStatement_<Mon>_<YYYY>.csv).

    Account Statement - (@handle)
    Account Activity
    ,ID,Datetime,Type,Status,Note,From,To,Amount (total),...,Funding Source,Destination,Beginning Balance,Ending Balance,...
    ,,,,,,,,,...,,,$10.00,,...
    ,1,2030-01-05T12:00:00,Payment,Complete,Dinner,Jane Sample,Sam Example,- $5.00,...,,,,,...
    ,2,2030-01-06T12:00:00,Payment,Complete,Rent,Sam Example,Jane Sample,+ $20.00,...,,Venmo balance,,,...
    ,3,2030-01-07T12:00:00,Payment,Complete,Gift,Jane Sample,Sam Example,- $9.00,...,Visa *0000,,,,...
    ,,,,,,,,,...,,,,$25.00,...

Only payments that move the Venmo balance are transactions here. One paid
with an outside funding source (a card or bank) never touches the balance;
that money shows up on the card or bank statement instead. Balance-moving
rows must take Beginning Balance to Ending Balance.
"""

import calendar
import csv
import re
from datetime import date, datetime
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id

INSTITUTION = "Venmo"
ACCOUNT_ID = "venmo"
_BALANCE = ("", "Venmo balance")
_FILE_MONTH = re.compile(r"VenmoStatement_([A-Za-z]{3})_(\d{4})", re.I)


def _money(text: str) -> float:
    return parse_money(text.replace("$", "").replace(" ", "").replace("+", ""))


def parse_rows(rows: list[list[str]], closing: date) -> ParseResult:
    header_at = next((i for i, row in enumerate(rows) if "ID" in row and "Amount (total)" in row), None)
    if header_at is None:
        raise StatementParseError("no transaction header; not a Venmo statement?")
    header = rows[header_at]
    records = [dict(zip(header, row)) for row in rows[header_at + 1 :]]
    begin = next((r["Beginning Balance"] for r in records if r.get("Beginning Balance")), None)
    end = next((r["Ending Balance"] for r in records if r.get("Ending Balance")), None)
    if begin is None or end is None:
        raise StatementParseError("missing beginning or ending balance")

    rows_out = []
    for r in records:
        if not r.get("ID") or r.get("Status") != "Complete" or r.get("Funding Source", "") not in _BALANCE:
            continue
        amount = _money(r["Amount (total)"])
        counterparty = r["To"] if amount < 0 else r["From"]  # the other side of the payment
        note = r.get("Note", "").strip()
        description = f"Venmo {counterparty}: {note}" if note else f"Venmo {counterparty}"
        rows_out.append((datetime.fromisoformat(r["Datetime"]).date(), description, amount))

    begin_balance, end_balance = _money(begin), _money(end)
    moved = round(sum(amount for _, _, amount in rows_out), 2)
    if abs(begin_balance + moved - end_balance) > 0.005:
        raise StatementParseError(f"balance moved {moved:.2f}, but went {begin_balance:.2f} -> {end_balance:.2f}")

    account = Account(id=ACCOUNT_ID, name="Venmo", institution=INSTITUTION, type=AccountType.CHECKING)
    return ParseResult(
        data=FinanceData(
            accounts=[account],
            balances=[BalanceSnapshot(account_id=ACCOUNT_ID, date=closing, balance=end_balance)],
            transactions=[
                Transaction(
                    id=transaction_id(ACCOUNT_ID, day, description, amount, seq),
                    account_id=ACCOUNT_ID,
                    date=day,
                    description=description,
                    amount=amount,
                )
                for seq, (day, description, amount) in enumerate(rows_out)
            ],
        )
    )


def closing_date(path: Path, today: date | None = None) -> date:
    """Last day of the statement's month (from the file name), or today for the current month."""
    m = _FILE_MONTH.search(path.name)
    if not m:
        raise StatementParseError("file name does not say the statement month (VenmoStatement_Mon_YYYY.csv)")
    month = datetime.strptime(m[1].title(), "%b").month
    year = int(m[2])
    month_end = date(year, month, calendar.monthrange(year, month)[1])
    return min(month_end, today or date.today())


class VenmoParser:
    name = "venmo"
    patterns = ("VenmoStatement_*.csv",)

    def parse(self, path: Path) -> ParseResult:
        with path.open(encoding="utf-8-sig", newline="") as f:
            return parse_rows(list(csv.reader(f)), closing_date(path))
