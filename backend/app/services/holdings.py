"""What each investment account holds: shares, value, cost and gain, as of its newest statement.

Cost is what was paid for the shares still held, with reinvested dividends
counted as paid. So the gain here can be smaller than on the Investments panel,
which compares the account's value with the money you moved in. Some statements
give no costs; those accounts are compared with the money put in instead.
"""

from collections import defaultdict
from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.models import AccountType, Holding, HoldingKind
from app.services.investments import DatedAmount, compute_investments
from app.sources import DataSource


class HeldNow(BaseModel):
    symbol: str
    name: str
    kind: HoldingKind
    quantity: float
    price: float
    value: float
    # Part of the account's value, 0 to 1.
    share: float
    # None when the statement gives no cost, as for cash.
    cost: float | None
    gain: float | None
    yearly_income: float
    # From every statement that lists it; empty for cash.
    values: list[DatedAmount]
    costs: list[DatedAmount]


class AccountHoldings(BaseModel):
    id: str
    name: str
    institution: str
    type: AccountType
    as_of: date
    # Cash included.
    value: float
    # What cost, gain and costs are about: the holdings with a known cost, or, when no
    # holding has one, the money put into the account.
    basis: Literal["cost", "put_in"]
    cost: float | None
    gain: float | None
    yearly_income: float
    holdings: list[HeldNow]
    values: list[DatedAmount]
    costs: list[DatedAmount]


class Holdings(BaseModel):
    accounts: list[AccountHoldings]


def _by_date(pairs: list[tuple[date, float]]) -> list[DatedAmount]:
    totals: dict[date, float] = defaultdict(float)
    for day, amount in pairs:
        totals[day] += amount
    return [DatedAmount(date=d, amount=round(totals[d], 2)) for d in sorted(totals)]


def _held(now: Holding, rows: list[Holding], total: float) -> HeldNow:
    history = [] if now.kind is HoldingKind.CASH else [h for h in rows if h.symbol == now.symbol]
    return HeldNow(
        **now.model_dump(exclude={"account_id", "date"}),
        share=now.value / total if total else 0,
        gain=None if now.cost is None else round(now.value - now.cost, 2),
        values=_by_date([(h.date, h.value) for h in history]),
        costs=_by_date([(h.date, h.cost) for h in history if h.cost is not None]),
    )


def compute_holdings(source: DataSource) -> Holdings:
    rows: dict[str, list[Holding]] = defaultdict(list)
    for h in source.holdings():
        rows[h.account_id].append(h)

    out = []
    types = {a.id: a.type for a in source.accounts()}
    for a in compute_investments(source).accounts:
        if not rows[a.id]:
            continue
        as_of = max(h.date for h in rows[a.id])
        now = sorted((h for h in rows[a.id] if h.date == as_of), key=lambda h: -h.value)
        total = sum(h.value for h in now)
        held = [_held(h, rows[a.id], total) for h in now]
        account = AccountHoldings(
            id=a.id, name=a.name, institution=a.institution, type=types[a.id], as_of=as_of, value=round(total, 2),
            basis="put_in", cost=a.put_in, gain=a.gain, yearly_income=round(sum(h.yearly_income for h in now), 2),
            holdings=held, values=a.values, costs=a.put_in_history,
        )
        if any(h.cost is not None for h in now):
            known = [h for h in rows[a.id] if h.cost is not None]
            account.basis = "cost"
            account.cost = round(sum(h.cost or 0 for h in now), 2)
            account.gain = round(sum(h.gain or 0 for h in held), 2)
            account.values = _by_date([(h.date, h.value) for h in known])
            account.costs = _by_date([(h.date, h.cost) for h in known])
        out.append(account)
    # Brokerage accounts first, since you pick what is in them; then the largest.
    return Holdings(accounts=sorted(out, key=lambda a: (a.type is not AccountType.BROKERAGE, -a.value)))
