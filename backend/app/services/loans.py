"""Loans: what is still owed, what has been paid, and when each one ends."""

import math
from calendar import monthrange
from collections import defaultdict
from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.loans import Loan
from app.models import Transaction
from app.sources import DataSource

_LOAN_CATEGORY = "Take Home > Loans"


class LoanStatus(BaseModel):
    id: str
    name: str
    lender: str
    # unknown: payments were found, but no balance has been typed in.
    state: Literal["open", "paid_off", "unknown"]
    balance: float | None
    as_of: date | None
    original: float | None
    rate: float | None
    # A month: as typed in, or the latest one on a statement.
    payment: float | None
    paid: float
    payments: int
    last_payment: date | None
    # If you keep paying the same amount; None when the rate or payment is missing or too low.
    payoff: date | None
    interest_left: float | None


class FoundPayments(BaseModel):
    """Payments categorized as loans that no loan on the list matches."""

    description: str
    paid: float
    payments: int
    last: date


class Loans(BaseModel):
    total: float
    monthly: float
    loans: list[LoanStatus]
    found: list[FoundPayments]


def _payoff(balance: float, rate: float, payment: float, start: date) -> tuple[date, float] | None:
    """When the last payment falls, and the interest until then."""
    monthly = rate / 1200
    if payment <= balance * monthly:
        return None  # it never shrinks
    months = balance / payment if monthly == 0 else -math.log(1 - balance * monthly / payment) / math.log(1 + monthly)
    whole = math.ceil(round(months, 6))
    year, month = divmod(start.month - 1 + whole, 12)
    year, month = start.year + year, month + 1
    left = balance
    interest = 0.0
    for _ in range(whole):
        charge = left * monthly
        interest += charge
        left = max(0.0, left + charge - payment)
    return date(year, month, min(start.day, monthrange(year, month)[1])), round(interest, 2)


def _status(loan: Loan, payments: list[Transaction], balance: tuple[date, float] | None) -> LoanStatus:
    as_of, owed = balance or (None, None)
    monthly = loan.payment or (round(-payments[-1].amount, 2) if payments else None)
    end = _payoff(owed, loan.rate, monthly, as_of) if as_of and owed and monthly and loan.rate is not None else None
    return LoanStatus(
        id=loan.id, name=loan.name, lender=loan.lender,
        state="unknown" if owed is None else "open" if owed > 0 else "paid_off",
        balance=owed, as_of=as_of, original=loan.original, rate=loan.rate, payment=monthly,
        paid=round(-sum(t.amount for t in payments), 2), payments=len(payments),
        last_payment=payments[-1].date if payments else None,
        payoff=end[0] if end else None, interest_left=end[1] if end else None,
    )


def compute_loans(source: DataSource) -> Loans:
    transactions = sorted(source.transactions(), key=lambda t: t.date)
    newest = {b.account_id: (b.date, b.balance) for b in sorted(source.balances(), key=lambda b: b.date)}
    loans = source.loans()
    statuses = [_status(loan, [t for t in transactions if loan.is_payment(t)], newest.get(loan.id)) for loan in loans]

    found: dict[str, list[Transaction]] = defaultdict(list)
    for t in transactions:
        if t.amount < 0 and (t.category or "").startswith(_LOAN_CATEGORY) and not any(loan.is_payment(t) for loan in loans):
            found[t.description].append(t)

    order = {"open": 0, "unknown": 1, "paid_off": 2}
    still_open = [s for s in statuses if s.state == "open"]
    return Loans(
        total=round(sum(s.balance or 0 for s in still_open), 2),
        monthly=round(sum(s.payment or 0 for s in still_open), 2),
        loans=sorted(statuses, key=lambda s: (order[s.state], -(s.balance or 0))),
        found=[
            FoundPayments(description=d, paid=round(-sum(t.amount for t in ts), 2), payments=len(ts), last=ts[-1].date)
            for d, ts in found.items()
        ],
    )
