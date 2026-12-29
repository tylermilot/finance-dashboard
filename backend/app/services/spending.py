"""Take-home spending by category and subcategory, for a year, a month or all time."""

from collections import defaultdict

from pydantic import BaseModel

from app.categorize import taxonomy
from app.models import ContributionBy, Paycheck, Transaction
from app.services.cashflow import Flow, build_flow
from app.sources import DataSource

TAKE_HOME = "Take Home"
# Categories that get a fixed chart color: the largest all-time ones, plus any
# in ALWAYS_OWN_COLOR. Fixed by entity, so switching periods never repaints a
# category. The rest fold into "Other". 8 slots: the validated palette's size.
COLOR_SLOTS = 8
ALWAYS_OWN_COLOR = ("Health",)


class Amount(BaseModel):
    name: str
    amount: float


class CategorySpend(BaseModel):
    name: str
    amount: float
    # Empty when the category has no subcategories (or none were used).
    subcategories: list[Amount] = []


class Period(BaseModel):
    year: int | None = None
    month: int | None = None


class Spending(BaseModel):
    period: Period
    years: list[int]
    months: dict[int, list[int]]
    total: float
    # Money out with no category yet; not included in total.
    uncategorized: float
    categories: list[CategorySpend]
    color_order: list[str]
    # Pay -> deductions and take home -> spending, for the Sankey chart.
    flow: Flow


def _take_home_path(t: Transaction) -> list[str] | None:
    if not t.category or taxonomy.top(t.category) != TAKE_HOME:
        return None
    parts = t.category.split(taxonomy.SEP)[1:]
    return parts or None


def _totals(transactions: list[Transaction]) -> list[CategorySpend]:
    by_cat: dict[str, float] = defaultdict(float)
    by_sub: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for t in transactions:
        path = _take_home_path(t)
        if path is None:
            continue
        spent = -t.amount  # money out is negative; refunds bring a category down
        by_cat[path[0]] += spent
        if len(path) > 1:
            by_sub[path[0]][path[1]] += spent
    out = []
    for name, amount in by_cat.items():
        if amount <= 0.005:
            continue  # more refunded than spent in this period
        subs = sorted(
            (Amount(name=s, amount=round(a, 2)) for s, a in by_sub[name].items() if a > 0.005),
            key=lambda a: -a.amount,
        )
        out.append(CategorySpend(name=name, amount=round(amount, 2), subcategories=subs))
    return sorted(out, key=lambda c: -c.amount)


def _other_income(transactions: list[Transaction]) -> dict[str, float]:
    """Income besides pay, by subcategory. Plain Income is a pay deposit: paychecks already count it."""
    out: dict[str, float] = defaultdict(float)
    for t in transactions:
        parts = (t.category or "").split(taxonomy.SEP)
        if parts[0] == taxonomy.INCOME and len(parts) > 1:
            out[parts[1]] += t.amount
    return dict(out)


def _color_order(ranked: list[str]) -> list[str]:
    """Largest first, keeping room for the ALWAYS_OWN_COLOR categories that have any spending."""
    pinned = [n for n in ALWAYS_OWN_COLOR if n in ranked]
    picked = set(pinned)
    for name in ranked:
        if len(picked) >= COLOR_SLOTS:
            break
        picked.add(name)
    return [n for n in ranked if n in picked]


def compute_spending(source: DataSource, year: int | None = None, month: int | None = None) -> Spending:
    transactions = source.transactions()
    months: dict[int, set[int]] = defaultdict(set)
    for t in transactions:
        if _take_home_path(t):
            months[t.date.year].add(t.date.month)

    def in_period(t: Transaction) -> bool:
        return (year is None or t.date.year == year) and (month is None or t.date.month == month)

    def paid_in_period(p: Paycheck) -> bool:
        return (year is None or p.pay_date.year == year) and (month is None or p.pay_date.month == month)

    selected = [t for t in transactions if in_period(t)]
    categories = _totals(selected)
    color_order = _color_order([c.name for c in _totals(transactions)])
    uncategorized = -sum(t.amount for t in selected if t.category is None and t.amount < 0)
    return Spending(
        period=Period(year=year, month=month if year is not None else None),
        years=sorted(months),
        months={y: sorted(m) for y, m in sorted(months.items())},
        total=round(sum(c.amount for c in categories), 2),
        uncategorized=round(uncategorized, 2),
        categories=categories,
        color_order=color_order,
        flow=build_flow(
            categories,
            [p for p in source.paychecks() if paid_in_period(p)],
            color_order,
            employer_match=sum(
                c.amount for c in source.retirement_contributions()
                if c.by is ContributionBy.EMPLOYER and in_period(c)
            ),
            other_income=_other_income(selected),
        ),
    )
