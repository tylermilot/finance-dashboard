"""How investments are doing: money put in, what it is worth now, and the gain.

Put in = deposits less withdrawals on the account's own statements, plus
workplace plan contributions (yours and your employer's). Money that moved after
the account's latest balance is left out, so both sides are as of the same day.
Gain = value - put in: a total, not a yearly rate. It assumes the statements go
back to when the account was opened.
"""

from collections import defaultdict
from datetime import date

from pydantic import BaseModel

from app.models import AccountType, ContributionBy
from app.sources import DataSource

_TYPES = (AccountType.RETIREMENT, AccountType.BROKERAGE, AccountType.CRYPTO)
# Fewer balances than this say too little about the path between them.
_MIN_HISTORY = 3


class InvestmentPoint(BaseModel):
    date: date
    value: float
    put_in: float


class InvestmentAccount(BaseModel):
    id: str
    name: str
    institution: str
    as_of: date
    value: float
    # None when no money going in is on record, so a gain can't be worked out.
    put_in: float | None = None
    from_you: float = 0.0
    from_employer: float = 0.0
    gain: float | None = None
    history: list[InvestmentPoint] = []


class Investments(BaseModel):
    value: float
    # Totals over the accounts with a known put_in.
    put_in: float
    gain: float
    accounts: list[InvestmentAccount]


def compute_investments(source: DataSource) -> Investments:
    accounts = [a for a in source.accounts() if a.type in _TYPES]
    balances = defaultdict(list)
    for b in source.balances():
        balances[b.account_id].append(b)
    you: dict[str, list[tuple[date, float]]] = defaultdict(list)
    employer: dict[str, list[tuple[date, float]]] = defaultdict(list)
    for t in source.transactions():
        you[t.account_id].append((t.date, t.amount))
    for c in source.retirement_contributions():
        (you if c.by is ContributionBy.YOU else employer)[c.account_id].append((c.date, c.amount))

    def until(moves: list[tuple[date, float]], day: date) -> float:
        return sum(amount for d, amount in moves if d <= day)

    out = []
    for a in accounts:
        snaps = sorted(balances[a.id], key=lambda b: b.date)
        if not snaps:
            continue
        last = snaps[-1]
        mine, theirs = you[a.id], employer[a.id]
        account = InvestmentAccount(id=a.id, name=a.name, institution=a.institution, as_of=last.date, value=round(last.balance, 2))
        if any(d <= last.date for d, _ in mine + theirs):
            from_you, from_employer = until(mine, last.date), until(theirs, last.date)
            account.from_you, account.from_employer = round(from_you, 2), round(from_employer, 2)
            account.put_in = round(from_you + from_employer, 2)
            account.gain = round(last.balance - from_you - from_employer, 2)
            if len(snaps) >= _MIN_HISTORY:
                account.history = [
                    InvestmentPoint(date=s.date, value=round(s.balance, 2), put_in=round(until(mine, s.date) + until(theirs, s.date), 2))
                    for s in snaps
                ]
        out.append(account)
    out.sort(key=lambda a: -a.value)
    known = [a for a in out if a.put_in is not None]
    return Investments(
        value=round(sum(a.value for a in out), 2),
        put_in=round(sum(a.put_in for a in known), 2),
        gain=round(sum(a.gain for a in known), 2),
        accounts=out,
    )
