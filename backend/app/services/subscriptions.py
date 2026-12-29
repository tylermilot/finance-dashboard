"""Subscriptions: what is running now, what it costs, and what has ended.

A subscription has ended when its next charge never came, judged by the
statements of the account that paid last. If those statements stop before the
charge was due, it still counts as current.
"""

import re
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel

from app.categorize import taxonomy
from app.models import Transaction
from app.sources import DataSource
from app.subscriptions import Subscription

# Days a charge may run late before it counts as missed.
_GRACE = {"month": 15, "year": 45}
# A longer silence than this splits the history into separate periods.
_NEW_PERIOD = {"month": 125, "year": 550}
# The account of payments typed in by hand; no real account has this id.
_BY_HAND = ""
# Regular payments that are not subscriptions.
_NOT_SUBSCRIPTIONS = (
    "Take Home > Loans", "Take Home > Investments", "Take Home > Savings", "Take Home > Home > Rent",
    "Take Home > Health > Medical",
)


class Span(BaseModel):
    first: date
    last: date


class SubscriptionStatus(BaseModel):
    name: str
    every: Literal["month", "year"]
    # The latest charge, or your part of it when shared.
    price: float
    shared: bool
    per_month: float
    paid: float
    charges: int
    # When it was running; more than one if it was dropped and picked up again.
    periods: list[Span]
    current: bool
    next_due: date | None = None
    # Due by now, but the statement that would show it isn't loaded.
    awaiting_statement: bool = False


class PossibleSubscription(BaseModel):
    description: str
    price: float
    last: date


class Subscriptions(BaseModel):
    per_month: float
    per_year: float
    current: list[SubscriptionStatus]
    previous: list[SubscriptionStatus]
    # On your list, but no charge was found.
    not_found: list[str]
    # Same amount three months running, and not on your list.
    possible: list[PossibleSubscription]


def _next_due(day: date, every: str) -> date:
    months = day.year * 12 + day.month - 1 + (12 if every == "year" else 1)
    year, month = months // 12, months % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def _periods(days: list[date], every: str) -> list[Span]:
    spans = [Span(first=days[0], last=days[0])]
    for day in days[1:]:
        if (day - spans[-1].last).days > _NEW_PERIOD[every]:
            spans.append(Span(first=day, last=day))
        spans[-1].last = day
    return spans


def _yours(sub: Subscription, charges: list[Transaction]) -> list[Transaction]:
    """Each charge cut to your share, plus the payments typed in by hand, oldest first."""
    if sub.share is not None:
        charges = [t.model_copy(update={"amount": max(t.amount, -sub.share)}) for t in charges]
    by_hand = [
        Transaction(id=f"by-hand-{i}", account_id=_BY_HAND, date=p.date, description=sub.name, amount=-p.amount)
        for i, p in enumerate(sub.payments)
    ]
    return sorted([*charges, *by_hand], key=lambda t: t.date)


def _status(sub: Subscription, charges: list[Transaction], known_until: dict[str, date], today: date) -> SubscriptionStatus:
    last_day = charges[-1].date
    latest = [t for t in charges if t.date == last_day]
    due = _next_due(last_day, sub.every)
    missed = all(known_until[t.account_id] > due + timedelta(days=_GRACE[sub.every]) for t in latest)
    current = not (sub.ended or missed)
    # A yearly fee can land on the same day as the monthly charge.
    price = min(-t.amount for t in latest)
    return SubscriptionStatus(
        name=sub.name,
        every=sub.every,
        price=round(price, 2),
        shared=sub.share is not None,
        per_month=round(price / 12 if sub.every == "year" else price, 2),
        paid=round(-sum(t.amount for t in charges), 2),
        charges=len(charges),
        periods=_periods([t.date for t in charges], sub.every),
        current=current,
        next_due=due if current else None,
        awaiting_statement=current and due < today,
    )


def _merchant(description: str) -> str:
    return " ".join(re.sub(r"[^a-z ]", " ", description.lower()).split()[:3])


def _possible(transactions: list[Transaction], known_until: dict[str, date]) -> list[PossibleSubscription]:
    groups: dict[tuple[str, float], list[Transaction]] = defaultdict(list)
    for t in transactions:
        category = t.category or ""
        if t.amount < 0 and category != taxonomy.TRANSFER and not category.startswith(_NOT_SUBSCRIPTIONS):
            groups[_merchant(t.description), t.amount].append(t)
    out = []
    for group in groups.values():
        last = sorted(group, key=lambda t: t.date)[-3:]
        gaps = [(b.date - a.date).days for a, b in zip(last, last[1:])]
        if len(last) < 3 or not all(26 <= g <= 35 for g in gaps):
            continue
        t = last[-1]
        if known_until[t.account_id] <= _next_due(t.date, "month") + timedelta(days=_GRACE["month"]):
            out.append(PossibleSubscription(description=t.description, price=round(-t.amount, 2), last=t.date))
    return sorted(out, key=lambda p: -p.price)


def compute_subscriptions(source: DataSource, today: date | None = None) -> Subscriptions:
    today = today or date.today()
    transactions = source.transactions()
    known_until: dict[str, date] = {}
    for item in [*transactions, *source.balances()]:
        known_until[item.account_id] = max(item.date, known_until.get(item.account_id, item.date))

    known_until[_BY_HAND] = max(known_until.values(), default=today)

    # The first subscription on the list that matches a charge gets it.
    subs = source.subscriptions()
    charges: dict[int, list[Transaction]] = defaultdict(list)
    rest = []
    for t in transactions:
        i = next((i for i, s in enumerate(subs) if s.is_charge(t)), None)
        (rest if i is None else charges[i]).append(t)

    yours = [_yours(s, charges[i]) for i, s in enumerate(subs)]
    found = [_status(s, paid, known_until, today) for s, paid in zip(subs, yours) if paid]
    current = sorted((s for s in found if s.current), key=lambda s: -s.per_month)
    per_year = sum(s.price * (1 if s.every == "year" else 12) for s in current)
    return Subscriptions(
        per_month=round(per_year / 12, 2),
        per_year=round(per_year, 2),
        current=current,
        previous=sorted((s for s in found if not s.current), key=lambda s: s.periods[-1].last, reverse=True),
        not_found=[s.name for s, paid in zip(subs, yours) if not paid],
        possible=_possible(rest, known_until),
    )
