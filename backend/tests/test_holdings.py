from datetime import date

import pytest

from app.models import Account, AccountType, FinanceData, Holding, HoldingKind
from app.services.holdings import compute_holdings
from app.sources.mock import MockDataSource
from app.sources.real import RealDataSource


def held(account: str, month: int, symbol: str, value: float, cost: float | None, kind=HoldingKind.STOCK) -> Holding:
    return Holding(account_id=account, date=date(2030, month, 28), symbol=symbol, name=symbol, kind=kind,
                   quantity=1, price=value, value=value, cost=cost, yearly_income=1.0)


DATA = FinanceData(
    accounts=[Account(id="stocks", name="Stocks", institution="X", type=AccountType.BROKERAGE),
              Account(id="ira", name="IRA", institution="X", type=AccountType.RETIREMENT)],
    holdings=[
        held("stocks", 1, "SOLD", 70.0, 60.0), held("stocks", 1, "KEPT", 100.0, 90.0),
        held("stocks", 2, "KEPT", 120.0, 95.0), held("stocks", 2, "LOSS", 60.0, 80.0),
        held("stocks", 2, "CASH", 20.0, None, HoldingKind.CASH), held("ira", 2, "FUND", 500.0, 400.0),
    ],
)


def test_lists_what_is_held_on_the_newest_statement_largest_first():
    [account] = compute_holdings(RealDataSource(DATA)).accounts  # the IRA is not a brokerage account
    assert [(h.symbol, h.gain, h.share) for h in account.holdings] == [("KEPT", 25.0, 0.6), ("LOSS", -20.0, 0.3), ("CASH", None, 0.1)]
    assert (account.as_of, account.value, account.cost, account.gain) == (date(2030, 2, 28), 200.0, 175.0, 5.0)
    assert account.yearly_income == 3.0


def test_history_for_each_holding_and_for_the_account_without_cash():
    [account] = compute_holdings(RealDataSource(DATA)).accounts
    amounts = lambda series: [p.amount for p in series]
    kept, _, cash = account.holdings
    assert (amounts(kept.values), amounts(kept.costs)) == ([100.0, 120.0], [90.0, 95.0])
    assert cash.values == cash.costs == []
    assert (amounts(account.values), amounts(account.costs)) == ([170.0, 180.0], [150.0, 175.0])


def test_mock_holdings_add_up_to_the_account_balance():
    [account] = compute_holdings(MockDataSource()).accounts
    balance = next(b.balance for b in MockDataSource().balances() if b.account_id == account.id and b.date == account.as_of)
    assert account.value == pytest.approx(balance)
    assert len(account.holdings) == 5 and all(h.value > 0 for h in account.holdings) and len(account.values) > 12
