"""Real data: what `python -m app.ingest` parsed from your statements."""

from app import store, subscriptions
from app.config import load_settings
from app.models import Account, BalanceSnapshot, FinanceData, Holding, Paycheck, RetirementContribution, Transaction
from app.subscriptions import Subscription


class RealDataSource:
    def __init__(self, data: FinanceData | None = None, subscriptions: list[Subscription] | None = None):
        self._data = data if data is not None else store.load(load_settings().data_dir)
        self._subscriptions = subscriptions

    def accounts(self) -> list[Account]:
        return self._data.accounts

    def balances(self) -> list[BalanceSnapshot]:
        return self._data.balances

    def transactions(self) -> list[Transaction]:
        return self._data.transactions

    def paychecks(self) -> list[Paycheck]:
        return self._data.paychecks

    def retirement_contributions(self) -> list[RetirementContribution]:
        return self._data.retirement_contributions

    def holdings(self) -> list[Holding]:
        return self._data.holdings

    def subscriptions(self) -> list[Subscription]:
        if self._subscriptions is not None:
            return self._subscriptions
        return subscriptions.load(load_settings().data_dir)
