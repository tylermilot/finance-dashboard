"""Money earned per year, or per month of one year.

Earned = gross pay (regular plus bonus) and the employer's retirement match.
Take-home pay is what was left of gross pay; the match never reaches it.
"""

from pydantic import BaseModel

from app.models import ContributionBy, PayItemKind
from app.sources import DataSource


class EarningsPeriod(BaseModel):
    year: int
    month: int | None = None
    regular: float = 0.0
    bonus: float = 0.0
    employer_match: float = 0.0
    gross: float = 0.0  # regular + bonus
    take_home: float = 0.0
    # Part of gross that comes from salary estimates rather than paystubs.
    estimated: float = 0.0
    # Part of gross that comes from a W-2: exact for the year, worked out for each month.
    from_w2: float = 0.0


class Earnings(BaseModel):
    year: int | None = None
    years: list[int]
    # One per year, or the twelve months when a year is chosen.
    periods: list[EarningsPeriod]
    total: EarningsPeriod | None = None


_AMOUNTS = ("regular", "bonus", "employer_match", "gross", "take_home", "estimated", "from_w2")


def _rounded(p: EarningsPeriod) -> EarningsPeriod:
    return p.model_copy(update={name: round(getattr(p, name), 2) for name in _AMOUNTS})


def compute_earnings(source: DataSource, year: int | None = None) -> Earnings:
    paychecks = source.paychecks()
    matches = [c for c in source.retirement_contributions() if c.by is ContributionBy.EMPLOYER]
    found = {p.pay_date.year for p in paychecks} | {c.date.year for c in matches}
    # No gaps, so a year without pay shows as an empty bar instead of vanishing.
    years = list(range(min(found), max(found) + 1)) if found else []

    if year is None:
        periods = {y: EarningsPeriod(year=y) for y in years}
    else:
        periods = {m: EarningsPeriod(year=year, month=m) for m in range(1, 13)}

    def period(day) -> EarningsPeriod | None:
        if year is None:
            return periods[day.year]
        return periods[day.month] if day.year == year else None

    for p in paychecks:
        target = period(p.pay_date)
        if target is None:
            continue
        bonus = sum(i.amount for i in p.items if i.kind is PayItemKind.EARNING and i.category == "Bonus")
        target.bonus += bonus
        target.regular += p.gross - bonus
        target.gross += p.gross
        target.take_home += p.net
        if p.from_w2:
            target.from_w2 += p.gross
        elif p.estimated:
            target.estimated += p.gross
    for c in matches:
        target = period(c.date)
        if target is not None:
            target.employer_match += c.amount

    out = list(periods.values())
    total = None
    if any(p.gross or p.employer_match for p in out):
        total = EarningsPeriod(year=year or years[-1], **{n: sum(getattr(p, n) for p in out) for n in _AMOUNTS})
    return Earnings(year=year, years=years, periods=[_rounded(p) for p in out], total=_rounded(total) if total else None)
