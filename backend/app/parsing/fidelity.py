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

The account values must add up to the portfolio value. Money you moved in is
read from each account's activity pages:

    Account # X00-000000
    Contributions                          <- "Deposits" in a brokerage account
    Date Reference Description Amount
    01/14 Cash Contrb Curr Yr Er00000000 $100.00
    Sample Bank ******0000
    Total Contributions $100.00

The section can continue on the next page. Its rows must add up to its total.
Other activity (dividends, trades) is not read. Money taken out is not read
either, but gives a warning, since the account's gain would be off.

Holdings come from each account's holdings pages, grouped under headings such as
"Mutual Funds" or "Stocks". A long name wraps, with its symbol on a later line:

    SAMPLE TOTAL MARKET INDEX FUND $90.00 2.000 $50.0000 $100.00 $80.00 $20.00 $1.50
    (SMPLX) 1.500%
    ...
    Total Holdings $1,000.00 $900.00 $100.00 $12.00

The columns are beginning value, quantity, price, ending value, cost, gain and
estimated yearly income; retirement accounts have a percentage first. Values and
costs must add up to Total Holdings, or that account's holdings are left out with
a warning.
"""

import re
from datetime import date, datetime
from pathlib import Path

from app.models import (
    Account, AccountType, BalanceSnapshot, FinanceData, Holding, HoldingKind, Transaction,
)
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id
from app.parsing.pdf import pdf_text

INSTITUTION = "Fidelity"

_PERIOD = re.compile(r"^\w+ \d{1,2}, \d{4} - (\w+ \d{1,2}, \d{4})$", re.M)
_TOTAL = re.compile(r"^Your (?:Portfolio|Account) Value: \$([\d,]+\.\d\d)$", re.M)
_ACCOUNT = re.compile(r"^Account # ([A-Z0-9]{3}-\d{6})$")
_VALUE = re.compile(r"^Account Value: \$([\d,]+\.\d\d)\b")
_MONEY_IN = re.compile(r"^(Deposits|Contributions)(?: \(continued\))?$")
_MONEY_IN_ROW = re.compile(r"^(\d\d)/(\d\d) .+ \$?([\d,]+\.\d\d)$")
_MONEY_IN_TOTAL = re.compile(r"^Total (?:Deposits|Contributions) \$?([\d,]+\.\d\d)$")
_MONEY_OUT = re.compile(r"^(?:Subtractions|Withdrawals|Distributions) -\$?([\d,]+\.\d\d)\b", re.M)
_RETIREMENT = re.compile(r"\b(IRA|ROTH|401\(?K\)?|403\(?B\)?|RETIREMENT|SEP|SIMPLE)\b")
_KIND = {
    "Core Account": HoldingKind.CASH, "Short-term Funds": HoldingKind.CASH,
    "Mutual Funds": HoldingKind.FUND, "Stock Funds": HoldingKind.FUND, "Bond Funds": HoldingKind.FUND,
    "Exchange Traded Products": HoldingKind.ETF, "Stocks": HoldingKind.STOCK,
}
_MONEY = r"-?\$?[\d,]+\.\d\d"
_HOLDING = re.compile(
    rf"^(?P<name>\D.*?) (?:\d+\.\d\d%? )?(?:{_MONEY}|unavailable|-) (?P<quantity>[\d,]+\.\d{{3}}) \$?(?P<price>[\d,]+\.\d{{4}})"
    rf" (?P<value>{_MONEY}) (?P<cost>{_MONEY}|not applicable) (?:{_MONEY}|not applicable) (?P<income>{_MONEY}|-)$"
)
_SYMBOL = re.compile(r"\(([A-Z][A-Z0-9.]*)\)")
_YIELD = re.compile(r" ?(?:-?\d+\.\d{3}%?|-)$")
_HOLDINGS_TOTAL = re.compile(rf"^Total Holdings (?:100%\S* )?({_MONEY}) ({_MONEY})\b")
_NAME_UPPER = {"ETF", "TR", "US", "U.S.", "USD", "REIT", "ADR", "S&P", "II", "III"}
_KEEP_UPPER = {"IRA", "TOD", "SEP", "HSA", "JTWROS", "UTMA", "UGMA"}


def _name(kind: str) -> str:
    words = kind.replace(" - ", " ").split()
    return " ".join(w if w in _KEEP_UPPER else w.capitalize() for w in words)


def _dollars(token: str) -> float:
    return parse_money(token.replace("$", ""))


def _holding_name(raw: str) -> str:
    words = [w if w in _NAME_UPPER else w.capitalize() for w in raw.split()]
    return " ".join(words[:-1] if words[-1] == "Com" else words)  # "Com" is common stock


def _holdings(lines: list[str], closing: date, accounts: dict[str, str]) -> tuple[list[Holding], list[str]]:
    """Every account's holdings, and warnings. accounts: account number -> account id."""
    out: list[Holding] = []
    warnings: list[str] = []
    account = kind = None
    rows: list[Holding] = []
    for i, line in enumerate(lines):
        if number := _ACCOUNT.match(line):
            if accounts.get(number[1]) != account:
                kind, rows = None, []
            account = accounts.get(number[1])
        elif line in _KIND:
            kind = _KIND[line]
        elif account and kind and (row := _HOLDING.match(line)):
            name = row["name"]
            for more in lines[i + 1 : i + 4]:
                if _SYMBOL.search(name) or more.startswith("Total ") or _HOLDING.match(more):
                    break
                name += " " + _YIELD.sub("", more)
            symbol = _SYMBOL.search(name)
            name = _holding_name(_SYMBOL.split(name)[0])
            rows.append(Holding(
                account_id=account, date=closing, symbol=symbol[1] if symbol else name, name=name, kind=kind,
                quantity=parse_money(row["quantity"]), price=parse_money(row["price"]), value=_dollars(row["value"]),
                cost=None if row["cost"] == "not applicable" else _dollars(row["cost"]),
                yearly_income=0.0 if row["income"] == "-" else _dollars(row["income"]),
            ))
        elif account and (total := _HOLDINGS_TOTAL.match(line)):
            value, cost = sum(h.value for h in rows), sum(h.cost or 0 for h in rows)
            if abs(value - _dollars(total[1])) > 0.005 or abs(cost - _dollars(total[2])) > 0.005:
                warnings.append(f"holdings of {account} do not add up to their total, left out")
            else:
                out += rows
            kind, rows = None, []
    return out, warnings


def _money_in(lines: list[str], year: int, accounts: dict[str, str]) -> list[Transaction]:
    """Deposits and contributions. accounts: account number -> account id."""
    out: list[Transaction] = []
    account = section = None
    rows: list[tuple[date, float]] = []
    for line in lines:
        if number := _ACCOUNT.match(line):
            if accounts.get(number[1]) != account:
                section, rows = None, []
            account = accounts.get(number[1])
        elif heading := _MONEY_IN.match(line):
            section = heading[1]
        elif section and account and (total := _MONEY_IN_TOTAL.match(line)):
            if abs(sum(amount for _, amount in rows) - parse_money(total[1])) > 0.005:
                raise StatementParseError(f"{section.lower()} do not add up to their total")
            description = f"{INSTITUTION} {section.lower().removesuffix('s')}"
            out += [
                Transaction(id=transaction_id(account, day, description, amount, n), account_id=account,
                            date=day, description=description, amount=amount)
                for n, (day, amount) in enumerate(rows)
            ]
            section, rows = None, []
        elif section and (row := _MONEY_IN_ROW.match(line)):
            rows.append((date(year, int(row[1]), int(row[2])), parse_money(row[3])))
    return out


def parse_text(text: str) -> ParseResult:
    period, total = _PERIOD.search(text), _TOTAL.search(text)
    if not (period and total):
        raise StatementParseError("missing period or portfolio value; not a Fidelity investment report?")
    closing = datetime.strptime(period[1], "%B %d, %Y").date()

    lines = [" ".join(line.split()) for line in text.splitlines()]
    accounts: list[Account] = []
    balances: list[BalanceSnapshot] = []
    seen: dict[str, str] = {}  # account number -> account id
    for i, line in enumerate(lines):
        number = _ACCOUNT.match(line)
        if not number or number[1] in seen or lines[i + 1 : i + 2] != ["Account Summary"]:
            continue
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
        seen[number[1]] = account.id
        accounts.append(account)
        balances.append(BalanceSnapshot(account_id=account.id, date=closing, balance=parse_money(value[1])))

    if not accounts:
        raise StatementParseError("no account summaries found")
    summed, expected = round(sum(b.balance for b in balances), 2), parse_money(total[1])
    if abs(summed - expected) > 0.005:
        raise StatementParseError(f"accounts total {summed:.2f}, but portfolio value is {expected:.2f}")
    transactions = _money_in(lines, closing.year, seen)
    holdings, warnings = _holdings(lines, closing, seen)
    if any(parse_money(m) > 0 for m in _MONEY_OUT.findall("\n".join(lines))):
        warnings.append("money was taken out of an account; withdrawals are not read, so its gain will be off")
    data = FinanceData(accounts=accounts, balances=balances, transactions=transactions, holdings=holdings)
    return ParseResult(data, warnings)


class FidelityParser:
    name = "fidelity"
    patterns = ("Statement*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_text(pdf_text(path))
