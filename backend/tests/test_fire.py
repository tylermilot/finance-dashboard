from datetime import date

import pytest

from app.models import (
    Account, AccountType, BalanceSnapshot, ContributionBy, FinanceData, RetirementContribution, Transaction,
)
from app.services.fire import _last_full_year, compute_fire
from app.sources.mock import MockDataSource
from app.sources.real import RealDataSource


def txn(n: int, account: str, day: date, amount: float, category: str | None = None) -> Transaction:
    return Transaction(id=str(n), account_id=account, date=day, description="x", amount=amount, category=category)


DATA = FinanceData(
    accounts=[
        Account(id="bank", name="bank", institution="X", type=AccountType.CHECKING),
        Account(id="stocks", name="stocks", institution="X", type=AccountType.BROKERAGE),
        Account(id="plan", name="plan", institution="X", type=AccountType.RETIREMENT),
    ],
    balances=[
        BalanceSnapshot(account_id="bank", date=date(2031, 3, 31), balance=9999.0),
        BalanceSnapshot(account_id="stocks", date=date(2031, 1, 31), balance=110.0),
        BalanceSnapshot(account_id="stocks", date=date(2031, 3, 31), balance=228.0),
        BalanceSnapshot(account_id="plan", date=date(2031, 3, 15), balance=1000.0),
    ],
    transactions=[
        txn(1, "stocks", date(2031, 1, 10), 100.0),
        txn(2, "stocks", date(2031, 2, 10), 50.0),
        txn(3, "bank", date(2030, 3, 31), -7000.0, "Take Home > Home > Rent"),  # before the 12 months
        txn(4, "bank", date(2030, 4, 1), -900.0, "Take Home > Home > Rent"),
        txn(5, "bank", date(2031, 2, 1), 200.0, "Take Home > Home > Rent"),  # paid back
        txn(6, "bank", date(2031, 2, 2), -50.0, "Take Home > Investments > Stock investments"),
        txn(7, "bank", date(2031, 2, 3), -60.0, "Take Home > Savings"),
        txn(8, "bank", date(2031, 2, 4), -70.0, "Transfer"),
        txn(9, "bank", date(2031, 4, 9), -5000.0, "Take Home > Vacations"),  # month not over yet
    ],
    retirement_contributions=[
        RetirementContribution(id="a", account_id="plan", date=date(2030, 12, 14), by=ContributionBy.YOU, source="X", amount=600.0),
        RetirementContribution(id="b", account_id="plan", date=date(2031, 2, 14), by=ContributionBy.EMPLOYER, source="X", amount=300.0),
    ],
)


@pytest.mark.parametrize("latest, start, end", [
    (date(2031, 4, 9), date(2030, 4, 1), date(2031, 3, 31)),
    (date(2031, 1, 5), date(2030, 1, 1), date(2030, 12, 31)),
    (date(2031, 2, 28), date(2030, 3, 1), date(2031, 2, 28)),  # the month is complete
])
def test_last_full_year(latest, start, end):
    assert _last_full_year(latest) == (start, end)


def test_yearly_amounts_cover_the_last_12_full_months():
    got = compute_fire(RealDataSource(DATA))
    assert (got.year_from, got.year_to) == (date(2030, 4, 1), date(2031, 3, 31))
    assert got.yearly_spending == 700.0  # savings, investments and transfers are not spending
    assert (got.added_by_you, got.added_by_employer) == (750.0, 300.0)


def test_history_adds_up_every_account_at_each_month_end():
    got = compute_fire(RealDataSource(DATA))
    assert [(p.date, p.amount) for p in got.history] == [
        (date(2030, 12, 31), 600.0),  # no plan balance yet: the money put in stands in
        (date(2031, 1, 31), 710.0),
        (date(2031, 2, 28), 1092.27),  # plan 900 put in; stocks 150 put in, gain 28 of 59 days from 10 to 78
        (date(2031, 3, 31), 1228.0),
    ]
    assert (got.as_of, got.invested) == (date(2031, 3, 31), 1228.0)


def test_no_data_is_empty_not_an_error():
    got = compute_fire(RealDataSource(FinanceData()))
    assert got.history == [] and got.year_from is None and got.invested == 0


def test_mock_data():
    got = compute_fire(MockDataSource())
    assert got.invested == got.history[-1].amount == 103_831.48
    assert len(got.history) > 20 and got.yearly_spending > 30_000 and got.added_by_employer == 3_620.0
