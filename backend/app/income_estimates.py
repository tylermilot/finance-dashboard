"""Estimated paychecks for months with no paystub, from a yearly salary you type in.

Local file <DATA_DIR>/income.json (gitignored):

    {"salaries": [
      {"start": "2030-01-01", "end": "2030-06-30", "annual_gross": 50000},
      {"start": "2030-07-01", "end": "2030-12-31", "annual_gross": 60000, "deposits": "PaidFromSampleEmployer"}
    ]}

Each salary becomes two paychecks a month (paid on the 15th and the last day),
skipping any half-month that already has a real paystub. Gross pay is
annual_gross / 24 (more if the deposit says so, e.g. a bonus).

Take-home pay: with "deposits" (a case-insensitive regex, also tried on the
description with spaces removed), the matching paycheck deposits in that
half-month are the take-home pay. Otherwise, or when the deposit is far from
what the salary would leave (a deposit split across accounts), take-home pay
is gross pay times your real paystubs' take-home share.

Deductions (gross minus take-home) are split into taxes, retirement and the
rest in the same shares as your real paystubs. When the data has your own
workplace retirement contributions (e.g. a NetBenefits history), Retirement is
what you actually contributed in that half-month instead, and the rest of the
deductions split the remainder. Estimated paychecks are marked
estimated=True and rebuilt every time this runs.
"""

import calendar
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from app.models import ContributionBy, FinanceData, Paycheck, PayItem, PayItemKind

FILENAME = "income.json"
_SKIP = (PayItemKind.EARNING, PayItemKind.TAXABLE_BENEFIT)
RETIREMENT = "Retirement"


class Salary(BaseModel):
    start: date
    end: date
    annual_gross: float
    deposits: str | None = None


class IncomeSettings(BaseModel):
    salaries: list[Salary] = []


def load(data_dir: Path) -> IncomeSettings:
    path = data_dir / FILENAME
    if not path.exists():
        return IncomeSettings()
    return IncomeSettings.model_validate(json.loads(path.read_text(encoding="utf-8")))


def _shares(paychecks: list[Paycheck]) -> list[tuple[PayItemKind, str | None, float]]:
    """Each deduction's share of gross pay across the real paystubs."""
    gross = sum(p.gross for p in paychecks)
    if gross <= 0:
        return []
    totals: dict[tuple[PayItemKind, str | None], float] = defaultdict(float)
    for p in paychecks:
        for i in p.items:
            if i.kind not in _SKIP:
                totals[(i.kind, i.category)] += i.amount
    return [(kind, category, amount / gross) for (kind, category), amount in totals.items() if amount > 0]


def _pay_dates(start: date, end: date):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        for day in (15, calendar.monthrange(y, m)[1]):
            d = date(y, m, day)
            if start <= d <= end:
                yield d
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _half(d: date) -> tuple[int, int, int]:
    return d.year, d.month, 0 if d.day <= 15 else 1


# A deposit counts as the whole paycheck only within this range of the expected take-home pay.
_DEPOSIT_RANGE = (0.5, 2.0)


def _deposits(data: FinanceData, pattern: str) -> dict[tuple[int, int, int], float]:
    rx = re.compile(pattern, re.I)
    out: dict[tuple[int, int, int], float] = defaultdict(float)
    for t in data.transactions:
        if t.amount > 0 and (rx.search(t.description) or rx.search("".join(t.description.split()))):
            out[_half(t.date)] += t.amount
    return out


def _deduction_items(gross: float, net: float, shares, contributed: float | None) -> list[PayItem]:
    """Deductions that take gross to net. contributed: actual retirement contributions, if known."""
    total = gross - net
    if contributed is not None:
        retirement = min(contributed, max(total, 0.0))
        others = [(k, c, sh) for k, c, sh in shares if c != RETIREMENT]
        kind = next((k for k, c, _ in shares if c == RETIREMENT), PayItemKind.PRE_TAX)
        parts = [(kind, RETIREMENT, retirement)] if retirement > 0.005 else []
        weight = sum(sh for _, _, sh in others)
        parts += [(k, c, (total - retirement) * sh / weight) for k, c, sh in others] if weight else []
    else:
        weight = sum(sh for _, _, sh in shares)
        parts = [(k, c, total * sh / weight) for k, c, sh in shares] if weight else []
    return [PayItem(kind=k, label=f"Estimated {c or 'deduction'}", amount=round(a, 2), category=c) for k, c, a in parts]


def apply(data: FinanceData, settings: IncomeSettings, today: date | None = None) -> FinanceData:
    """Replace any earlier estimates with fresh ones. Run after categorizing (shares use paystub categories)."""
    today = today or date.today()
    real = [p for p in data.paychecks if not p.estimated]
    covered = {_half(p.pay_date) for p in real}
    shares = _shares(real)
    deducted = sum(share for _, _, share in shares)
    yours: dict[tuple[int, int, int], float] = defaultdict(float)
    for c in data.retirement_contributions:
        if c.by is ContributionBy.YOU:
            yours[_half(c.date)] += c.amount
    estimates = []
    for s in settings.salaries:
        deposits = _deposits(data, s.deposits) if s.deposits else {}
        for d in _pay_dates(s.start, min(s.end, today)):
            if _half(d) in covered:
                continue
            gross = s.annual_gross / 24
            net = gross * (1 - deducted)
            deposit = deposits.get(_half(d), 0.0)
            if net > 0 and _DEPOSIT_RANGE[0] <= deposit / net <= _DEPOSIT_RANGE[1]:
                net = deposit
                gross = max(gross, net / (1 - deducted)) if deducted < 1 else max(gross, net)
            gross, net = round(gross, 2), round(net, 2)
            items = [PayItem(kind=PayItemKind.EARNING, label="Estimated salary", amount=gross, category="Income")]
            items += _deduction_items(gross, net, shares, yours.get(_half(d), 0.0) if yours else None)
            first = date(d.year, d.month, 1 if d.day <= 15 else 16)
            estimates.append(Paycheck(id=f"estimate-{d.isoformat()}", pay_date=d, period_start=first, period_end=d,
                                      gross=gross, net=net, items=items, estimated=True))
    paychecks = sorted(real + estimates, key=lambda p: p.pay_date)
    return data.model_copy(update={"paychecks": paychecks})
