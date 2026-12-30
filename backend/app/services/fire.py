"""Where you stand on the way to FIRE (financial independence, retire early).

Gives the facts the FIRE panel starts from: what your investments are worth, how
that total grew, and what you spent and added over the last 12 full months. The
panel does the projecting (frontend/src/lib/fire.ts), so changing an assumption
there needs no request.
"""

from datetime import date

from pydantic import BaseModel

from app.categorize import taxonomy
from app.models import ContributionBy
from app.services.investments import DatedAmount, combined_history, compute_investments, month_end
from app.sources import DataSource

_TAKE_HOME = "Take Home"
# Money kept, not spent.
_KEPT = ("Investments", "Savings")


class Fire(BaseModel):
    as_of: date | None = None
    invested: float = 0.0
    # The last 12 full months, which the yearly amounts below cover.
    year_from: date | None = None
    year_to: date | None = None
    # From take-home pay, without what went to savings or investments. Taxes are not in it.
    yearly_spending: float = 0.0
    added_by_you: float = 0.0
    added_by_employer: float = 0.0
    # What all investments were worth at each month's end, then on as_of.
    history: list[DatedAmount] = []


def _last_full_year(latest: date) -> tuple[date, date]:
    """12 calendar months. The newest month counts only once data reaches its last day."""
    end = latest
    if latest != month_end(latest.year, latest.month):
        y, m = (latest.year, latest.month - 1) if latest.month > 1 else (latest.year - 1, 12)
        end = month_end(y, m)
    start = date(end.year, 1, 1) if end.month == 12 else date(end.year - 1, end.month + 1, 1)
    return start, end


def compute_fire(source: DataSource) -> Fire:
    accounts = compute_investments(source).accounts
    out = Fire()
    if accounts:
        out.as_of = max(a.as_of for a in accounts)
        out.history = combined_history(accounts)
        out.invested = out.history[-1].amount

    transactions = source.transactions()
    if not transactions:
        return out
    start, end = _last_full_year(max(t.date for t in transactions))
    ids = {a.id for a in accounts}
    spent = you = employer = 0.0
    for t in transactions:
        if not start <= t.date <= end:
            continue
        if t.account_id in ids:
            you += t.amount
        path = (t.category or "").split(taxonomy.SEP)
        if path[0] == _TAKE_HOME and len(path) > 1 and path[1] not in _KEPT:
            spent -= t.amount
    for c in source.retirement_contributions():
        if start <= c.date <= end:
            if c.by is ContributionBy.YOU:
                you += c.amount
            else:
                employer += c.amount
    out.year_from, out.year_to = start, end
    out.yearly_spending = round(max(spent, 0.0), 2)
    out.added_by_you, out.added_by_employer = round(you, 2), round(employer, 2)
    return out
