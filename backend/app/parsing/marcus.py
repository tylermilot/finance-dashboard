"""Marcus by Goldman Sachs online savings statements (STMTCMB100_*.PDF).

    ACCOUNT ACTIVITY
    Date Description Credits Debits Balance
    01/01/2030 Beginning Balance $1,000.00
    01/02/2030 ACH Withdrawal Internet transfer to SOME BANK $100.00 $900.00
    UNION DDA account ****0000                     <- wrapped description
    01/31/2030 Interest Paid $3.00 $903.00
    01/31/2030 Ending Balance $903.00

Credits and debits share one amount column, so the sign comes from the
change in running balance, like the Navy Federal parser.
"""

import re
from datetime import date, datetime
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id
from app.parsing.pdf import pdf_text

INSTITUTION = "Marcus"

_ACCOUNT_NUMBER = re.compile(r"Account Number\s+(\d{4,})")
_ACCOUNT_NAME = re.compile(r"Account Name\s+(.+)")
_DATE = r"\d\d/\d\d/\d{4}"
_MONEY = r"-?\$-?[\d,]+\.\d\d"
_BALANCE_ROW = re.compile(rf"^({_DATE}) (Beginning|Ending) Balance ({_MONEY})$")
_TXN_ROW = re.compile(rf"^({_DATE}) (.+?) ({_MONEY}) ({_MONEY})$")
# Lines that are page furniture, never part of a description.
_FURNITURE = re.compile(
    r"^(Statement Period|\d\d/\d\d/\d{4} to \d\d/\d\d/\d{4}|Page \d+ of \d+|ACCOUNT ACTIVITY|"
    r"Date Description|STMTCMB|\d{6}[-/])"
)
# Wrapped descriptions are short reference lines ("UNION DDA account ****1234",
# "REF*...*TAX REFUND"). Marketing blurbs ("Download the Marcus app") also fall
# between rows, so a continuation must carry a digit or '*'.
_MAX_CONTINUATION_LEN = 60
_CONTINUATION_MARK = re.compile(r"[\d*]")


def _money(token: str) -> float:
    return parse_money(token.replace("$", ""))


def _date(token: str) -> date:
    return datetime.strptime(token, "%m/%d/%Y").date()


def parse_text(text: str) -> ParseResult:
    number = _ACCOUNT_NUMBER.search(text)
    if not number:
        raise StatementParseError("no 'Account Number' found; not a Marcus statement?")
    name_match = _ACCOUNT_NAME.search(text)
    account = Account(
        id=f"marcus-savings-{number[1][-4:]}",
        name=name_match[1].strip() if name_match else "Online Savings",
        institution=INSTITUTION,
        type=AccountType.SAVINGS,
    )

    beginning: float | None = None
    ending: tuple[date, float] | None = None
    running: float | None = None
    rows: list[dict] = []
    can_continue = False

    for raw in text.splitlines():
        line = " ".join(raw.split())
        balance_row = _BALANCE_ROW.match(line)
        if balance_row:
            value = _money(balance_row[3])
            if balance_row[2] == "Beginning":
                beginning = running = value
            else:
                ending = (_date(balance_row[1]), value)
                break
            can_continue = False
            continue
        if running is None:
            continue  # still in the header/summary

        txn = _TXN_ROW.match(line)
        if txn:
            balance = _money(txn[4])
            rows.append(
                {
                    "date": _date(txn[1]),
                    "description": txn[2],
                    "amount": round(balance - running, 2),
                    "printed": _money(txn[3]),
                }
            )
            running = balance
            can_continue = True
            continue

        is_continuation = (
            can_continue
            and len(line) <= _MAX_CONTINUATION_LEN
            and not _FURNITURE.match(line)
            and _CONTINUATION_MARK.search(line)
            and not re.search(r"[.:©�]", line)
        )
        if is_continuation:
            rows[-1]["description"] += f" {line}"
        can_continue = False

    if beginning is None or ending is None:
        raise StatementParseError("missing beginning or ending balance")
    total = round(beginning + sum(r["amount"] for r in rows), 2)
    if abs(total - ending[1]) > 0.005:
        raise StatementParseError(f"transactions sum to {total:.2f}, statement says {ending[1]:.2f}")

    warnings = [
        f"{r['date']}: amount {r['printed']:.2f} does not match balance change {r['amount']:+.2f}"
        for r in rows
        if abs(abs(r["amount"]) - r["printed"]) > 0.005
    ]
    transactions = [
        Transaction(
            id=transaction_id(account.id, r["date"], r["description"], r["amount"], seq),
            account_id=account.id,
            date=r["date"],
            description=r["description"],
            amount=r["amount"],
        )
        for seq, r in enumerate(rows)
    ]
    return ParseResult(
        data=FinanceData(
            accounts=[account],
            balances=[BalanceSnapshot(account_id=account.id, date=ending[0], balance=ending[1])],
            transactions=transactions,
        ),
        warnings=warnings,
    )


class MarcusParser:
    name = "marcus"
    folder = "BankAccountStatements/Marcus High Yield Savings"
    patterns = ("STMTCMB*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        # Marcus PDFs glue words together at the default tolerance.
        return parse_text(pdf_text(path, x_tolerance=1.5))
