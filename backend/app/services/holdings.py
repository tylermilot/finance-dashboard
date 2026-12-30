"""What each brokerage account holds: shares, value, cost and gain, as of its newest statement.

Cost is what was paid for the shares still held, with reinvested dividends
counted as paid. So the gain here can be smaller than on the Investments panel,
which compares the account's value with the money you moved in.
"""

from collections import defaultdict
from datetime import date

from pydantic import BaseModel

from app.models import AccountType, Holding, HoldingKind
from app.services.investments import DatedAmount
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
    # None for cash, which has no cost on the statement.
    cost: float | None
    gain: float | None
    yearly_income: float
    # From every statement that lists it.
    values: list[DatedAmount]
    costs: list[DatedAmount]


class AccountHoldings(BaseModel):
    id: str
    name: str
    institution: str
    as_of: date
    # Cash included. Cost and gain cover the holdings with a known cost.
    value: float
    cost: float
    gain: float
    yearly_income: float
    holdings: list[HeldNow]
    # Everything with a known cost, added up for each statement.
    values: list[DatedAmount]
    costs: list[DatedAmount]


class Holdings(BaseModel):
    accounts: list[AccountHoldings]


def _series(rows: list[Holding]) -> tuple[list[DatedAmount], list[DatedAmount]]:
    """Value and cost by statement date, over rows with a known cost."""
    value: dict[date, float] = defaultdict(float)
    cost: dict[date, float] = defaultdict(float)
    for h in rows:
        if h.cost is not None:
            value[h.date] += h.value
            cost[h.date] += h.cost
    return tuple([DatedAmount(date=d, amount=round(by[d], 2)) for d in sorted(by)] for by in (value, cost))


def compute_holdings(source: DataSource) -> Holdings:
    rows: dict[str, list[Holding]] = defaultdict(list)
    for h in source.holdings():
        rows[h.account_id].append(h)

    out = []
    for a in source.accounts():
        if a.type is not AccountType.BROKERAGE or not rows[a.id]:
            continue
        as_of = max(h.date for h in rows[a.id])
        now = sorted((h for h in rows[a.id] if h.date == as_of), key=lambda h: -h.value)
        total = sum(h.value for h in now)
        held = []
        for h in now:
            values, costs = _series([r for r in rows[a.id] if r.symbol == h.symbol])
            held.append(HeldNow(
                **h.model_dump(exclude={"account_id", "date"}), share=h.value / total if total else 0,
                gain=None if h.cost is None else round(h.value - h.cost, 2), values=values, costs=costs,
            ))
        values, costs = _series(rows[a.id])
        out.append(AccountHoldings(
            id=a.id, name=a.name, institution=a.institution, as_of=as_of, value=round(total, 2),
            cost=round(sum(h.cost or 0 for h in now), 2), gain=round(sum(h.gain or 0 for h in held), 2),
            yearly_income=round(sum(h.yearly_income for h in now), 2), holdings=held, values=values, costs=costs,
        ))
    return Holdings(accounts=sorted(out, key=lambda a: -a.value))
