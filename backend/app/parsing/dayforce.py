"""Dayforce payroll earning statement reports (PayrollEarningStatementReport_*.pdf).

One report holds many paystubs, each starting with "Employee Name:":

    Employee Name: Jane Sample Pay Date: 01/15/2030
    Employee #: 0000000 Pay Period: 1/1/2030 - 1/15/2030
    ...
    Hours/Units Rate Amount Hours/Units Amount
    Earnings 80.00 $2,000.00 80.00 $2,000.00           <- section: current, YTD
    Regular 80.00 25.0000 $2,000.00 80.00 $2,000.00
    Bonus $500.00                                     <- one amount: YTD only, nothing this period
    Pre-Tax Deductions $100.00 $100.00
    Medical Pretax $100.00 $100.00
    Taxes $400.00 $400.00
    Fed W/H $400.00 $400.00
    Post-Tax Deductions $100.00 $100.00
    Roth Basic $100.00 $100.00
    Routing # Account # Amount Amount
    Net Pay $1,400.00 $1,400.00

Only this period's amounts are kept. Each section's lines must add up to its
total, and Earnings - Pre-Tax - Taxes - Post-Tax must equal Net Pay.
Personal fields (name, address, employee and account numbers) are not read.
"""

import hashlib
import re
from datetime import date, datetime
from pathlib import Path

from app.models import FinanceData, Paycheck, PayItem, PayItemKind
from app.parsing.base import ParseResult, StatementParseError, parse_money
from app.parsing.pdf import pdf_text

_STUB_START = "Employee Name:"
_PAY_DATE = re.compile(r"Pay Date: (\d{1,2}/\d{1,2}/\d{4})")
_PERIOD = re.compile(r"Pay Period: (\d{1,2}/\d{1,2}/\d{4}) - (\d{1,2}/\d{1,2}/\d{4})")
_TABLE_START = "Hours/Units Rate Amount Hours/Units Amount"
_TABLE_END = "Routing #"
_NET = re.compile(r"^Net Pay \$([\d,]+\.\d\d)\b")
_MONEY = re.compile(r"\$([\d,]+\.\d\d)")
_LABEL = re.compile(r"^(.*?)(?: [\d.,]+)* \$")
_SECTIONS = {
    "Earnings": PayItemKind.EARNING,
    "Taxable Benefits": PayItemKind.TAXABLE_BENEFIT,
    "Pre-Tax Deductions": PayItemKind.PRE_TAX,
    "Taxes": PayItemKind.TAX,
    "Post-Tax Deductions": PayItemKind.POST_TAX,
}


def _date(text: str) -> date:
    return datetime.strptime(text, "%m/%d/%Y").date()


def _current(line: str) -> tuple[str, float]:
    """Label and this period's amount. A line with one amount only has YTD."""
    label = _LABEL.match(line)
    amounts = _MONEY.findall(line)
    if not label or not amounts:
        raise StatementParseError(f"unreadable paystub line: {line[:40]!r}")
    return label[1], parse_money(amounts[0]) if len(amounts) >= 2 else 0.0


def _parse_stub(lines: list[str]) -> Paycheck:
    head = " ".join(lines[:4])
    pay_date, period = _PAY_DATE.search(head), _PERIOD.search(head)
    if not (pay_date and period):
        raise StatementParseError("paystub without pay date or pay period")
    try:
        start = lines.index(_TABLE_START)
        end = next(i for i, line in enumerate(lines) if line.startswith(_TABLE_END))
    except (ValueError, StopIteration):
        raise StatementParseError(f"paystub {pay_date[1]}: no earnings table") from None
    net = next((m for line in lines[end:] if (m := _NET.match(line))), None)
    if not net:
        raise StatementParseError(f"paystub {pay_date[1]}: no Net Pay")

    totals: dict[PayItemKind, float] = {}
    items: list[PayItem] = []
    kind: PayItemKind | None = None
    for line in lines[start + 1 : end]:
        label, amount = _current(line)
        if label in _SECTIONS:
            kind = _SECTIONS[label]
            totals[kind] = amount
        elif kind is None:
            raise StatementParseError(f"paystub {pay_date[1]}: line before any section")
        elif amount:
            items.append(PayItem(kind=kind, label=label, amount=amount))

    for section_kind, total in totals.items():
        summed = round(sum(i.amount for i in items if i.kind is section_kind), 2)
        if abs(summed - total) > 0.005:
            raise StatementParseError(f"paystub {pay_date[1]}: {section_kind.value} lines total {summed:.2f}, not {total:.2f}")
    gross = totals.get(PayItemKind.EARNING, 0.0)
    take_home = round(gross - sum(totals.get(k, 0.0) for k in (PayItemKind.PRE_TAX, PayItemKind.TAX, PayItemKind.POST_TAX)), 2)
    net_pay = parse_money(net[1])
    if abs(take_home - net_pay) > 0.005:
        raise StatementParseError(f"paystub {pay_date[1]}: earnings less deductions is {take_home:.2f}, but Net Pay is {net_pay:.2f}")

    day = _date(pay_date[1])
    key = f"{day.isoformat()}|{gross:.2f}|{net_pay:.2f}"
    return Paycheck(
        id=hashlib.sha1(key.encode()).hexdigest()[:16],
        pay_date=day,
        period_start=_date(period[1]),
        period_end=_date(period[2]),
        gross=gross,
        net=net_pay,
        items=items,
    )


def parse_text(text: str) -> ParseResult:
    lines = [" ".join(line.split()) for line in text.splitlines()]
    starts = [i for i, line in enumerate(lines) if line.startswith(_STUB_START)]
    if not starts:
        raise StatementParseError("no paystubs found; not a Dayforce earning statement report?")
    stubs = [lines[a:b] for a, b in zip(starts, starts[1:] + [len(lines)])]
    return ParseResult(data=FinanceData(paychecks=[_parse_stub(stub) for stub in stubs]))


class DayforceParser:
    name = "dayforce"
    patterns = ("PayrollEarningStatementReport*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_text(pdf_text(path))
