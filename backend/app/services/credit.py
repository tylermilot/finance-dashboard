"""Credit: when each card was last used, and what makes up the credit score.

Card companies may close a card that sits unused; many wait about a year, though
no rule sets the time. Only purchases count as use here, not payments, yearly
fees or interest.

The five factors and their weights are FICO's. The statements show most of what
goes into them; the rest comes from data/credit.json (see app.credit_file).
"""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.categorize import taxonomy
from app.credit_file import CreditFile, CreditScore
from app.models import Account, AccountType, BalanceSnapshot, Transaction
from app.sources import DataSource

# Days left before a year without use.
_SOON = 120
_URGENT = 30
_FEES = "Take Home > Fees and interest"
_LATE = re.compile(r"\blate (payment )?(fee|charge)", re.I)

# not_yours: you are an authorized user, so keeping it in use is up to its owner.
Level = Literal["ok", "soon", "urgent", "overdue", "unknown", "not_yours"]
Rating = Literal["good", "okay", "improve", "unknown"]


class CardStatus(BaseModel):
    id: str
    name: str
    institution: str
    last_used: date | None
    last_purchase: str | None
    last_amount: float | None
    days_since: int | None
    # A year after the last purchase.
    use_by: date | None
    days_left: int | None
    level: Level
    # The newest statement or transaction loaded; later purchases can't be seen.
    known_until: date | None
    balance: float | None
    limit: float | None
    # When it was opened, or its first statement when that isn't known.
    since: date | None
    since_known: bool


class Factor(BaseModel):
    name: str
    # Percent of a FICO score.
    weight: int
    rating: Rating
    finding: str
    action: str


class ScoreNow(BaseModel):
    date: date
    score: int
    model: str
    source: str | None
    # The scale this kind of score is on.
    low: int
    high: int
    # None on the bankcard scale, which the usual names don't fit.
    band: str | None
    # From the score before it, if it is the same kind.
    change: int | None


class Credit(BaseModel):
    score: ScoreNow | None
    # Every score, newest first; score is the first one.
    history: list[ScoreNow]
    # Over the cards whose statements print a limit.
    used: float
    limit: float
    cards: list[CardStatus]
    factors: list[Factor]


def _is_purchase(t: Transaction) -> bool:
    return t.amount < 0 and t.category != taxonomy.TRANSFER and not (t.category or "").startswith(_FEES)


def _a_year_after(day: date) -> date:
    return date(day.year + 1, day.month, 28 if (day.month, day.day) == (2, 29) else day.day)


def _level(use_by: date | None, today: date) -> Level:
    if use_by is None:
        return "unknown"
    left = (use_by - today).days
    return "overdue" if left <= 0 else "urgent" if left <= _URGENT else "soon" if left <= _SOON else "ok"


def _card(a: Account, transactions: list[Transaction], balances: list[BalanceSnapshot], file: CreditFile, today: date) -> CardStatus:
    last = max((t for t in transactions if _is_purchase(t)), key=lambda t: t.date, default=None)
    dates = [x.date for x in [*transactions, *balances]]
    newest = max(balances, key=lambda b: b.date, default=None)
    limits = [b for b in balances if b.credit_limit]
    yours = a.id not in file.authorized_user
    use_by = _a_year_after(last.date) if last and yours else None
    return CardStatus(
        id=a.id, name=a.name, institution=a.institution,
        last_used=last.date if last else None,
        last_purchase=last.description if last else None,
        last_amount=-last.amount if last else None,
        days_since=(today - last.date).days if last else None,
        use_by=use_by, days_left=(use_by - today).days if use_by else None, level=_level(use_by, today) if yours else "not_yours",
        known_until=max(dates, default=None),
        balance=newest.balance if newest else None,
        limit=max(limits, key=lambda b: b.date).credit_limit if limits else None,
        since=file.opened.get(a.id) or min(dates, default=None), since_known=a.id in file.opened,
    )


def score_range(model: str) -> tuple[int, int]:
    return (250, 900) if "bankcard" in model.lower() else (300, 850)


def _band(score: int, model: str) -> str | None:
    if "bankcard" in model.lower():
        return None
    if "vantage" in model.lower():
        steps = ((781, "Excellent"), (661, "Good"), (601, "Fair"), (500, "Poor"))
    else:
        steps = ((800, "Exceptional"), (740, "Very good"), (670, "Good"), (580, "Fair"))
    return next((name for low, name in steps if score >= low), "Very poor" if "vantage" in model.lower() else "Poor")


def _history(scores: list[CreditScore]) -> list[ScoreNow]:
    out: list[ScoreNow] = []
    last: dict[str, int] = {}
    for s in sorted(scores, key=lambda s: s.date):
        low, high = score_range(s.model)
        out.append(ScoreNow(date=s.date, score=s.score, model=s.model, source=s.source, low=low, high=high, band=_band(s.score, s.model),
                            change=s.score - last[s.model] if s.model in last else None))
        last[s.model] = s.score
    return out[::-1]


def _last_known(scores: list[CreditScore], field: str, today: date) -> float | None:
    """The newest answer from the past year, so a score typed in without it doesn't lose it."""
    known = [s for s in scores if getattr(s, field) is not None and (today - s.date).days <= 365]
    return getattr(max(known, key=lambda s: s.date), field) if known else None


def _count(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def _payment_history(transactions: list[Transaction], on_time: float | None, today: date) -> Factor:
    late = [t for t in transactions if t.amount < 0 and _LATE.search(t.description) and (today - t.date).days <= 730]
    finding = f"{_count(len(late), 'late fee')} on your card statements in the last 2 years." if late else (
        "No late fees on your card statements in the last 2 years.")
    if on_time is not None:
        finding = f"{on_time:g}% of payments on time, by your credit report. {finding}"
    missed = bool(late) or (on_time is not None and on_time < 100)
    return Factor(
        name="Payment history", weight=35, rating="improve" if missed else "good", finding=finding,
        action="Set every card to pay at least the minimum automatically. A missed payment matters less as it gets older."
        if missed else "Keep paying on time. One payment 30 days late can cost more points than anything else here.",
    )


def _amounts_owed(cards: list[CardStatus]) -> Factor:
    known = [c for c in cards if c.limit and c.balance is not None]
    name, weight = "Amounts owed", 30
    if not known:
        return Factor(name=name, weight=weight, rating="unknown", finding="No statement with a credit limit is loaded.",
                      action="Try to use under 30% of your total limit; under 10% is best.")
    used, limit = sum(max(c.balance, 0) for c in known), sum(c.limit for c in known)
    share = used / limit
    high = [c for c in known if c.balance / c.limit >= 0.3]
    finding = f"Using {share:.0%} of your total limit: ${used:,.0f} of ${limit:,.0f}."
    if high:
        finding += f" Above 30% on its own: {', '.join(c.name for c in high)}."
    if share >= 0.3:
        action = f"Pay down ${used - 0.3 * limit:,.0f} to get under 30%, or ${used - 0.1 * limit:,.0f} to get under 10%."
    elif high:
        action = f"Pay {high[0].name} down before its statement closes; each card's own share counts too."
    elif share >= 0.1:
        action = f"Pay down ${used - 0.1 * limit:,.0f} before the statements close to get under 10%, the best range."
    else:
        action = "Already in the best range, under 10%. Keeping unused cards open keeps your total limit high."
    return Factor(name=name, weight=weight, rating="improve" if share >= 0.3 else "okay" if high or share >= 0.1 else "good",
                  finding=finding, action=action)


def _length(cards: list[CardStatus], today: date) -> Factor:
    name, weight = "Length of history", 15
    dated = [c for c in cards if c.since]
    if not dated:
        return Factor(name=name, weight=weight, rating="unknown", finding="No cards loaded.", action="Add when each card was opened.")
    exact = all(c.since_known for c in dated)
    years = sum((today - c.since).days for c in dated) / len(dated) / 365.25
    oldest = min(dated, key=lambda c: c.since)
    rating: Rating = "good" if years >= 7 else "okay" if years >= 3 else "improve"
    if not exact and rating != "good":
        rating = "unknown"  # the cards may be older than their first statement
    return Factor(
        name=name, weight=weight, rating=rating,
        finding=f"Cards average {'' if exact else 'at least '}{years:.1f} years old. The oldest {'is' if exact else 'on your statements is'} "
                f"{oldest.name}, since {oldest.since:%b %Y}.",
        action=("" if exact else "Add when each card was opened to see the real average. ")
        + "Only time raises this. Keep your oldest cards open and in use.",
    )


def _new_credit(cards: list[CardStatus], inquiries: int | None, today: date) -> Factor:
    recent = [c for c in cards if c.since and (today - c.since).days <= 365]
    new, maybe = [c for c in recent if c.since_known], [c for c in recent if not c.since_known]
    parts = []
    if inquiries is not None:
        parts.append(f"{_count(inquiries, 'application')} for credit in the last 12 months.")
    if new:
        parts.append(f"Opened in the last 12 months: {', '.join(c.name for c in new)}.")
    if maybe:
        parts.append(f"First statement in the last 12 months, so maybe new: {', '.join(c.name for c in maybe)}.")
    count = max(inquiries or 0, len(new))
    rating: Rating = "improve" if count >= 3 else "unknown" if maybe or inquiries is None else "okay" if count else "good"
    return Factor(
        name="New credit", weight=10, rating=rating,
        finding=" ".join(parts) or "No new cards in the last 12 months.",
        action="Hold off on new cards for a while; each application can cost a few points for up to a year."
        if count or maybe else "Only apply for credit you need; each application can cost a few points for up to a year.",
    )


def _mix(cards: list[CardStatus], open_loans: int) -> Factor:
    both = bool(cards) and open_loans > 0
    return Factor(
        name="Credit mix", weight=10, rating="good" if both else "okay",
        finding=f"{_count(len(cards), 'card')} and {_count(open_loans, 'open loan') if open_loans else 'no open loan on file'}.",
        action="Nothing to do; you have both cards and a loan." if both
        else "Nothing to do. A loan would add variety, but it isn't worth borrowing just for this.",
    )


def compute_credit(source: DataSource, today: date | None = None) -> Credit:
    today = today or date.today()
    file = source.credit()
    accounts, transactions, balances = source.accounts(), source.transactions(), source.balances()
    mine = [a for a in accounts if a.type is AccountType.CREDIT_CARD and a.id not in file.closed]
    ids = {a.id for a in mine}
    on_cards = [t for t in transactions if t.account_id in ids]
    cards = [
        _card(a, [t for t in on_cards if t.account_id == a.id], [b for b in balances if b.account_id == a.id], file, today)
        for a in mine
    ]
    # The longest unused first; a card with no purchase on file leads the list, and other people's end it.
    cards.sort(key=lambda c: (c.level == "not_yours", c.last_used or date.min))

    loan_ids = {a.id for a in accounts if a.type is AccountType.LOAN}
    owed = {b.account_id: b.balance for b in sorted(balances, key=lambda b: b.date) if b.account_id in loan_ids}
    history = _history(file.scores)
    with_limit = [c for c in cards if c.limit and c.balance is not None]
    return Credit(
        score=history[0] if history else None, history=history,
        used=round(sum(max(c.balance, 0) for c in with_limit), 2), limit=round(sum(c.limit for c in with_limit), 2),
        cards=cards,
        factors=[
            _payment_history(on_cards, _last_known(file.scores, "on_time_percent", today), today),
            _amounts_owed(cards),
            _length([c for c in cards if c.level != "not_yours"], today),
            _new_credit(cards, _last_known(file.scores, "inquiries", today), today),
            _mix(cards, sum(1 for v in owed.values() if v > 0)),
        ],
    )
