"""Navy Federal Credit Union combined checking + savings statements (*_STMSSCM.pdf).

Each statement has one section per account:

    EveryDay Checking - 1234567890
    Date Transaction Detail Amount($) Balance($)
    01-05 Beginning Balance 1,000.00
    01-07 Paid To - Some Payee 250.00- 750.00
    ...
    02-04 Ending Balance 750.00

The extracted text has stray spaces inside words ("End ing B alance"), so the
sign of each amount comes from the change in running balance, and the
section's transactions must add up from beginning to ending balance.
"""

import re
from datetime import date
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.parsing.base import (
    ParseResult,
    StatementParseError,
    parse_money,
    transaction_id,
)
from app.parsing.pdf import pdf_text

INSTITUTION = "Navy Federal"

_MONEY = r"-?[\d,]+\.\d\d-?"
_PERIOD = re.compile(r"Statement Period\s+(\d\d)/(\d\d)/(\d\d) - (\d\d)/(\d\d)/(\d\d)")
_SECTION = re.compile(r"^(?P<name>[A-Za-z ]+?) - (?P<number>\d{6,})(?: \(Continued from previous page\))?$")
_TABLE_HEADER = "Date Transaction Detail"
_DATE_PREFIX = re.compile(r"^(\d\d)-(\d\d) (.*)$")
# Description, then the amount (maybe with a detached '-'), then the running balance.
_AMOUNTS_AT_END = re.compile(rf"^(?P<desc>.*?)\s*(?P<amount>[\d,]+\.\d\d)\s*-?\s+(?P<balance>{_MONEY})$")


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text).lower()


def _account_type(section_name: str) -> AccountType:
    return AccountType.SAVINGS if "saving" in section_name.lower() else AccountType.CHECKING


def _account_id(kind: AccountType, number: str) -> str:
    return f"nfcu-{kind.value}-{number[-4:]}"


class _Section:
    def __init__(self, name: str, number: str):
        self.kind = _account_type(name)
        self.account = Account(
            id=_account_id(self.kind, number),
            name=name.strip(),
            institution=INSTITUTION,
            type=self.kind,
        )
        self.beginning: float | None = None
        self.ending: float | None = None
        self.ending_date: date | None = None
        self.running: float | None = None
        self.transactions: list[Transaction] = []


class _Period:
    def __init__(self, text: str):
        m = _PERIOD.search(text)
        if not m:
            raise StatementParseError("no 'Statement Period' found; not a Navy Federal statement?")
        sm, sd, sy, em, ed, ey = (int(g) for g in m.groups())
        self.start = date(2000 + sy, sm, sd)
        self.end = date(2000 + ey, em, ed)

    def resolve(self, month: int, day: int) -> date:
        """Statements only print MM-DD; a period can span New Year."""
        year = self.start.year if month >= self.start.month and self.start.year != self.end.year else self.end.year
        return date(year, month, day)


def parse_text(text: str) -> ParseResult:
    period = _Period(text)
    sections: dict[str, _Section] = {}
    current: _Section | None = None
    in_table = False
    pending: str | None = None  # a dated line whose amounts wrapped onto the next line
    warnings: list[str] = []

    for raw_line in text.splitlines():
        line = " ".join(raw_line.split())
        if not line:
            continue

        header = _SECTION.match(line)
        if header:
            account_id = _account_id(_account_type(header["name"]), header["number"])
            current = sections.setdefault(account_id, _Section(header["name"], header["number"]))
            in_table = False
            pending = None
            continue
        if current is None:
            continue
        if line.startswith(_TABLE_HEADER):
            in_table = True
            continue
        if not in_table:
            continue

        squashed = _squash(line)
        dated = _DATE_PREFIX.match(line)

        if dated and ("beginningbalance" in squashed or "endingbalance" in squashed):
            balance = parse_money(line.split()[-1])
            if "beginningbalance" in squashed:
                current.beginning = current.running = balance
            else:
                current.ending = balance
                current.ending_date = period.resolve(int(dated[1]), int(dated[2]))
                in_table = False
            pending = None
            continue

        if pending is not None:
            candidate = f"{pending} {line}"
            pending = None
        elif dated:
            candidate = line
        else:
            continue  # page furniture, "No Transactions This Period", etc.

        m = _AMOUNTS_AT_END.match(_DATE_PREFIX.match(candidate)[3])
        if not m:
            pending = candidate  # amounts are on the next line
            continue

        if current.running is None:
            raise StatementParseError(f"{current.account.name}: transaction before beginning balance")
        dm = _DATE_PREFIX.match(candidate)
        day = period.resolve(int(dm[1]), int(dm[2]))
        balance = parse_money(m["balance"])
        amount = round(balance - current.running, 2)
        if abs(abs(amount) - parse_money(m["amount"])) > 0.005:
            warnings.append(
                f"{current.account.name} {day}: amount {m['amount']} does not match balance change {amount:+.2f}"
            )
        current.running = balance
        description = m["desc"].strip()
        current.transactions.append(
            Transaction(
                id=transaction_id(current.account.id, day, description, amount, len(current.transactions)),
                account_id=current.account.id,
                date=day,
                description=description,
                amount=amount,
            )
        )

    if not sections:
        raise StatementParseError("no account sections found")

    data = FinanceData()
    for section in sections.values():
        if section.ending is None or section.beginning is None:
            raise StatementParseError(f"{section.account.name}: missing beginning or ending balance")
        total = round(section.beginning + sum(t.amount for t in section.transactions), 2)
        if abs(total - section.ending) > 0.005:
            raise StatementParseError(
                f"{section.account.name}: transactions sum to {total:.2f}, statement says {section.ending:.2f}"
            )
        data.accounts.append(section.account)
        data.balances.append(
            BalanceSnapshot(account_id=section.account.id, date=section.ending_date, balance=section.ending)
        )
        data.transactions.extend(section.transactions)
    return ParseResult(data=data, warnings=warnings)


class NavyFederalParser:
    name = "navy_federal"
    folder = "BankAccountStatements/Navy Federal Checking and Saving"
    patterns = ("*_STMSSCM.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_text(pdf_text(path))
