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
rest in the same shares as your real paystubs. Estimated paychecks are marked
estimated=True and rebuilt every time this runs.
"""

import calendar
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from app.models import FinanceData, Paycheck, PayItem, PayItemKind

FILENAME = "income.json"
_SKIP = (PayItemKind.EARNING, PayItemKind.TAXABLE_BENEFIT)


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


def apply(data: FinanceData, settings: IncomeSettings, today: date | None = None) -> FinanceData:
    """Replace any earlier estimates with fresh ones. Run after categorizing (shares use paystub categories)."""
    today = today or date.today()
    real = [p for p in data.paychecks if not p.estimated]
    covered = {_half(p.pay_date) for p in real}
    shares = _shares(real)
    deducted = sum(share for _, _, share in shares)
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
            scale = (gross - net) / (gross * deducted) if deducted else 0.0  # deductions fill the gap exactly
            items = [PayItem(kind=PayItemKind.EARNING, label="Estimated salary", amount=gross, category="Income")]
            items += [
                PayItem(kind=kind, label=f"Estimated {category or 'deduction'}", amount=round(gross * share * scale, 2), category=category)
                for kind, category, share in shares
            ]
            first = date(d.year, d.month, 1 if d.day <= 15 else 16)
            estimates.append(Paycheck(id=f"estimate-{d.isoformat()}", pay_date=d, period_start=first, period_end=d,
                                      gross=gross, net=net, items=items, estimated=True))
    paychecks = sorted(real + estimates, key=lambda p: p.pay_date)
    return data.model_copy(update={"paychecks": paychecks})
