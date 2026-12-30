from datetime import date

from app.models import (
    Account, AccountType, BalanceSnapshot, ContributionBy, FinanceData, RetirementContribution, Transaction,
)
from app.services.investments import compute_investments
from app.sources.real import RealDataSource


def account(i: str, kind: AccountType) -> Account:
    return Account(id=i, name=i, institution="X", type=kind)


def balance(i: str, month: int, amount: float) -> BalanceSnapshot:
    return BalanceSnapshot(account_id=i, date=date(2030, month, 28), balance=amount)


def move(n: int, i: str, month: int, amount: float) -> Transaction:
    return Transaction(id=str(n), account_id=i, date=date(2030, month, 10), description="deposit", amount=amount)


def contribution(n: int, by: ContributionBy, amount: float) -> RetirementContribution:
    return RetirementContribution(id=str(n), account_id="plan", date=date(2030, 2, 14), by=by, source="X", amount=amount)


DATA = FinanceData(
    accounts=[account("bank", AccountType.CHECKING), account("stocks", AccountType.BROKERAGE),
              account("plan", AccountType.RETIREMENT), account("unknown", AccountType.CRYPTO)],
    balances=[balance("bank", 3, 9999.0), balance("stocks", 1, 100.0), balance("stocks", 3, 330.0), balance("stocks", 2, 90.0),
              balance("plan", 3, 1000.0), balance("unknown", 3, 5.0)],
    transactions=[move(1, "stocks", 1, 100.0), move(2, "stocks", 3, 250.0), move(3, "stocks", 3, -50.0),
                  move(4, "stocks", 4, 700.0), move(5, "bank", 1, 5000.0)],
    retirement_contributions=[contribution(1, ContributionBy.YOU, 600.0), contribution(2, ContributionBy.EMPLOYER, 200.0)],
)


def test_gain_is_value_less_money_put_in_as_of_the_same_day():
    got = compute_investments(RealDataSource(DATA))
    by = {a.id: a for a in got.accounts}
    assert [a.id for a in got.accounts] == ["plan", "stocks", "unknown"]  # largest first, no bank account
    assert (by["stocks"].put_in, by["stocks"].gain) == (300.0, 30.0)  # April's deposit is after the last balance
    assert (by["plan"].from_you, by["plan"].from_employer, by["plan"].gain) == (600.0, 200.0, 200.0)
    assert by["unknown"].put_in is None and by["unknown"].gain is None
    assert (got.value, got.put_in, got.gain) == (1335.0, 1100.0, 230.0)


def test_series_for_each_account_and_for_all_together():
    got = compute_investments(RealDataSource(DATA))
    by = {a.id: a for a in got.accounts}
    pairs = lambda series: [(p.date.month, p.amount) for p in series]
    assert pairs(by["stocks"].values) == [(1, 100.0), (2, 90.0), (3, 330.0)]
    assert pairs(by["stocks"].put_in_history) == [(1, 100.0), (3, 300.0)]
    assert pairs(by["plan"].put_in_history) == [(2, 800.0)]  # both contributions landed on one day
    assert by["unknown"].values == [] == by["unknown"].put_in_history
    assert pairs(got.put_in_history) == [(1, 100.0), (2, 900.0), (3, 1100.0)]
    # Month ends, then the latest day. January: 90 is due Feb 28, so 3 of 31 days down from 100.
    # February: the plan has no balance yet, so the 800 put in stands in.
    assert [(p.date, p.amount) for p in got.values] == [
        (date(2030, 1, 31), 99.03), (date(2030, 2, 28), 890.0), (date(2030, 3, 28), 1330.0),
    ]


def test_mock_data_has_a_known_gain_for_every_account():
    from app.sources.mock import MockDataSource
    got = compute_investments(MockDataSource())
    assert len(got.accounts) == 4 and all(a.gain is not None for a in got.accounts)
    assert sum(len(a.values) > 12 for a in got.accounts) == 2


def test_a_deposit_between_two_balances_counts_from_its_own_day():
    data = FinanceData(
        accounts=[account("plan", AccountType.RETIREMENT)],
        balances=[balance("plan", 1, 0.0), balance("plan", 4, 1000.0)],
        retirement_contributions=[contribution(1, ContributionBy.EMPLOYER, 1000.0)],  # Feb 14
    )
    got = compute_investments(RealDataSource(data))
    assert [p.amount for p in got.values] == [0.0, 1000.0, 1000.0, 1000.0]
