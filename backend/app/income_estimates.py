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

A year with a W-2 and no paystubs uses the W-2 instead: gross pay, each tax,
health insurance and retirement add up to it exactly. The salary then only
says which months you worked, and "deposits" how the year splits between
paydays, so it should match every paycheck deposit, in any account. Those
paychecks are also marked from_w2=True.

A bonus with no paystub goes in "bonuses", before tax and as deposited:

    {"salaries": [...], "bonuses": [{"date": "2030-03-15", "gross": 1000, "net": 700}]}

It becomes its own paycheck, with the difference split between taxes. In a
W-2 year it is part of the W-2's totals, not added to them.

Otherwise, deductions (gross minus take-home) are split into taxes, retirement and the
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
from datetime import date as date_type  # for models with a field named date
from pathlib import Path

from pydantic import BaseModel

from app.models import W2, ContributionBy, FinanceData, Paycheck, PayItem, PayItemKind

FILENAME = "income.json"
_SKIP = (PayItemKind.EARNING, PayItemKind.TAXABLE_BENEFIT)
RETIREMENT = "Retirement"


class Salary(BaseModel):
    start: date
    end: date
    annual_gross: float
    deposits: str | None = None


class Bonus(BaseModel):
    date: date_type
    gross: float
    net: float


class IncomeSettings(BaseModel):
    salaries: list[Salary] = []
    bonuses: list[Bonus] = []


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


def _split(total: float, weights: list[float]) -> list[float]:
    """total shared out by weight, in whole cents that add up to it exactly."""
    whole, out, seen, given = sum(weights), [], 0.0, 0.0
    for w in weights:
        seen += w
        upto = round(total * seen / whole, 2)
        out.append(round(upto - given, 2))
        given = upto
    return out


def _bonus_paycheck(bonus: Bonus, tax_shares: dict[str, float], from_w2: bool) -> Paycheck:
    items = [PayItem(kind=PayItemKind.EARNING, label="Bonus", amount=bonus.gross, category="Bonus")]
    if tax_shares:
        amounts = _split(bonus.gross - bonus.net, list(tax_shares.values()))
        items += [PayItem(kind=PayItemKind.TAX, label=f"Bonus {category}", amount=amount, category=category)
                  for category, amount in zip(tax_shares, amounts) if amount > 0]
    return Paycheck(id=f"bonus-{bonus.date.isoformat()}", pay_date=bonus.date, period_start=bonus.date,
                    period_end=bonus.date, gross=bonus.gross, net=bonus.net, items=items, estimated=True, from_w2=from_w2)


_W2_TAXES = {"Taxes > Federal": "federal", "Taxes > State": "state",
             "Taxes > Social Security": "social_security", "Taxes > Medicare": "medicare"}


def _w2_paychecks(w2s: list[W2], days: list[date], deposits, yours, bonuses: list[Bonus]) -> list[Paycheck]:
    """One year's paychecks, adding up to its W-2s. deposits: without the bonuses."""
    tax_shares = {c: total for c, name in _W2_TAXES.items() if (total := sum(getattr(w, name) for w in w2s)) > 0}
    extra = [_bonus_paycheck(b, tax_shares, from_w2=True) for b in bonuses]
    on_bonuses: dict[str, float] = defaultdict(float)
    for i in (i for p in extra for i in p.items):
        on_bonuses[i.category] += i.amount
    if any(deposits.get(_half(d), 0.0) > 0 for d in days):
        days = [d for d in days if deposits.get(_half(d), 0.0) > 0]
        weights = [deposits[_half(d)] for d in days]
    else:
        weights = [1.0] * len(days)
    contributed = [yours.get(_half(d), 0.0) for d in days]
    if sum(contributed) <= 0:
        contributed = weights

    lines = [
        ("Federal", PayItemKind.TAX, "Taxes > Federal", "federal", weights),
        ("State", PayItemKind.TAX, "Taxes > State", "state", weights),
        ("Social Security", PayItemKind.TAX, "Taxes > Social Security", "social_security", weights),
        ("Medicare", PayItemKind.TAX, "Taxes > Medicare", "medicare", weights),
        ("Health insurance", PayItemKind.PRE_TAX, "Health Insurance", "health_insurance", weights),
        ("Retirement (pre-tax)", PayItemKind.PRE_TAX, RETIREMENT, "retirement_pre_tax", contributed),
        ("Retirement (Roth)", PayItemKind.POST_TAX, RETIREMENT, "retirement_roth", contributed),
    ]
    items: list[list[PayItem]] = [[] for _ in days]
    deducted = 0.0
    for label, kind, category, name, by in lines:
        total = sum(getattr(w, name) for w in w2s) - on_bonuses[category]
        deducted += total
        for out, amount in zip(items, _split(total, by)):
            if amount > 0:
                out.append(PayItem(kind=kind, label=f"W-2 {label}", amount=amount, category=category))
    paychecks = extra
    regular = sum(w.gross for w in w2s) - on_bonuses["Bonus"]
    for d, net, taken in zip(days, _split(regular - deducted, weights), items):
        gross = round(net + sum(i.amount for i in taken), 2)
        earning = PayItem(kind=PayItemKind.EARNING, label="W-2 gross pay", amount=gross, category="Income")
        paychecks.append(Paycheck(id=f"estimate-{d.isoformat()}", pay_date=d,
                                  period_start=date(d.year, d.month, 1 if d.day <= 15 else 16), period_end=d,
                                  gross=gross, net=net, items=[earning, *taken], estimated=True, from_w2=True))
    return paychecks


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
    bonuses = [b for b in settings.bonuses if _half(b.date) not in covered and b.date <= today]
    bonus_net: dict[tuple[int, int, int], float] = defaultdict(float)
    for b in bonuses:
        bonus_net[_half(b.date)] += b.net
    # Paystubs win over a W-2: they already say what happened on each payday.
    stub_years = {p.pay_date.year for p in real}
    w2_years = {w.year for w in data.w2s} - stub_years
    for year in sorted(w2_years):
        first, last = date(year, 1, 1), date(year, 12, 31)
        days = sorted({d for s in settings.salaries for d in _pay_dates(max(s.start, first), min(s.end, last))})
        paid: dict[tuple[int, int, int], float] = {}
        for pattern in {s.deposits for s in settings.salaries if s.deposits and s.start <= last and s.end >= first}:
            for half, amount in _deposits(data, pattern).items():
                paid[half] = paid.get(half, 0.0) + amount
        paid = {half: round(amount - bonus_net.get(half, 0.0), 2) for half, amount in paid.items()}
        estimates += _w2_paychecks([w for w in data.w2s if w.year == year], days or list(_pay_dates(first, last)),
                                   paid, yours, [b for b in bonuses if b.date.year == year])
    tax_shares = {category: share for _, category, share in shares if category and category.startswith("Taxes")}
    estimates += [_bonus_paycheck(b, tax_shares, from_w2=False) for b in bonuses if b.date.year not in w2_years]
    for s in settings.salaries:
        deposits = _deposits(data, s.deposits) if s.deposits else {}
        for d in _pay_dates(s.start, min(s.end, today)):
            if _half(d) in covered or d.year in w2_years:
                continue
            gross = s.annual_gross / 24
            net = gross * (1 - deducted)
            deposit = deposits.get(_half(d), 0.0) - bonus_net.get(_half(d), 0.0)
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
