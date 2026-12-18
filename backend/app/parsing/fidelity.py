"""Fidelity investment reports (monthly brokerage / IRA statements).

One report covers one or more accounts. Each account has a summary page:

    INVESTMENT REPORT
    January 1, 2030 - January 31, 2030
    ...
    Your Portfolio Value: $3,000.00        <- "Your Account Value:" when only one account
    ...
    Account # X00-000000
    Account Summary
    JANE SAMPLE - INDIVIDUAL - TOD
    Account Value: $1,000.00 Account Holdings

The account values must add up to the portfolio value. Only balances are read
for now; holdings and activity (contributions, dividends, trades) are not.
"""

import re
from datetime import datetime
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData
from app.parsing.base import ParseResult, StatementParseError, parse_money
from app.parsing.pdf import pdf_text

INSTITUTION = "Fidelity"

_PERIOD = re.compile(r"^\w+ \d{1,2}, \d{4} - (\w+ \d{1,2}, \d{4})$", re.M)
_TOTAL = re.compile(r"^Your (?:Portfolio|Account) Value: \$([\d,]+\.\d\d)$", re.M)
_ACCOUNT = re.compile(r"^Account # ([A-Z0-9]{3}-\d{6})$")
_VALUE = re.compile(r"^Account Value: \$([\d,]+\.\d\d)\b")
_RETIREMENT = re.compile(r"\b(IRA|ROTH|401\(?K\)?|403\(?B\)?|RETIREMENT|SEP|SIMPLE)\b")
_KEEP_UPPER = {"IRA", "TOD", "SEP", "HSA", "JTWROS", "UTMA", "UGMA"}


def _name(kind: str) -> str:
    words = kind.replace(" - ", " ").split()
    return " ".join(w if w in _KEEP_UPPER else w.capitalize() for w in words)


def parse_text(text: str) -> ParseResult:
    period, total = _PERIOD.search(text), _TOTAL.search(text)
    if not (period and total):
        raise StatementParseError("missing period or portfolio value; not a Fidelity investment report?")
    closing = datetime.strptime(period[1], "%B %d, %Y").date()

    lines = [" ".join(line.split()) for line in text.splitlines()]
    accounts: list[Account] = []
    balances: list[BalanceSnapshot] = []
    seen: set[str] = set()
    for i, line in enumerate(lines):
        number = _ACCOUNT.match(line)
        if not number or number[1] in seen or lines[i + 1 : i + 2] != ["Account Summary"]:
            continue
        seen.add(number[1])
        holder, value = lines[i + 2], _VALUE.match(lines[i + 3]) if i + 3 < len(lines) else None
        if " - " not in holder or not value:
            raise StatementParseError(f"unexpected account summary layout for account ending {number[1][-4:]}")
        kind = holder.split(" - ", 1)[1]  # text before " - " is the owner's name
        account_type = AccountType.RETIREMENT if _RETIREMENT.search(kind) else AccountType.BROKERAGE
        account = Account(
            id=f"fidelity-{account_type.value}-{number[1][-4:]}",
            name=_name(kind),
            institution=INSTITUTION,
            type=account_type,
        )
        accounts.append(account)
        balances.append(BalanceSnapshot(account_id=account.id, date=closing, balance=parse_money(value[1])))

    if not accounts:
        raise StatementParseError("no account summaries found")
    summed, expected = round(sum(b.balance for b in balances), 2), parse_money(total[1])
    if abs(summed - expected) > 0.005:
        raise StatementParseError(f"accounts total {summed:.2f}, but portfolio value is {expected:.2f}")
    return ParseResult(data=FinanceData(accounts=accounts, balances=balances))


class FidelityParser:
    name = "fidelity"
    patterns = ("Statement*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_text(pdf_text(path))
